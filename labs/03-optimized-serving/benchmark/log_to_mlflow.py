#!/usr/bin/env python3
"""Parse a guidellm (v0.8.x) benchmarks.json, enrich it with server-side vLLM timings from
Thanos, and log everything to MLflow.

Why both sources?
  * guidellm measures what the CLIENT sees: TTFT, ITL, TPOT, request latency, throughput.
  * vLLM histograms (scraped by user-workload Prometheus) tell us where the time goes INSIDE
    the server, per pod role (llm_isvc_role = prefill | decode | both):
      vllm:request_prefill_time_seconds   time a request spent in prefill
      vllm:request_decode_time_seconds    time a request spent in decode
      vllm:request_queue_time_seconds     time waiting in the scheduler queue
      vllm:request_time_per_output_token_seconds (vLLM 0.24 on this cluster; older: time_per_output_token_seconds, else inter_token_latency_seconds)
      vllm:e2e_request_latency_seconds
  Lab 3 on A100s is about PREFILL time and above all DECODE time. TTFT on the P/D split is
  expected to be worse (the KV cache crosses nodes over TCP, there is no RDMA), and we accept that.

One MLflow run per benchmark, in experiment ``serving-benchmarks`` of the team's workspace. Each
concurrency level is a metric step (step = concurrency). ``peak_*`` metrics (no step) come from
the highest concurrency level, for the compare-runs table.

Headline metrics (both per step and peak_*):
  prefill_time_s_p50/p95  role prefill (P/D) or both (aggregated)
  decode_time_s_p50/p95   role decode  (P/D) or both (aggregated)
  queue_time_s_p50/p95, server_tpot_ms_p50/p95, server_e2e_s_p50/p95
  role.<role>.<metric>    the same, per role, for the detail view
plus guidellm's ttft_ms_*, itl_ms_*, tpot_ms_*, request_latency_s_*, output_tokens_per_s, ...

Usage:  python log_to_mlflow.py /results/benchmarks.json
Env:    MLFLOW_TRACKING_URI, MLFLOW_WORKSPACE, MLFLOW_EXPERIMENT_NAME,
        BENCH_CONFIG (aggregated|pd-split|plain-vllm), BENCH_TEAM, BENCH_STATION, BENCH_TARGET,
        BENCH_MODEL, BENCH_PROMPT_TOKENS, BENCH_OUTPUT_TOKENS,
        THANOS_URL (default https://thanos-querier.openshift-monitoring.svc:9092, the tenancy port),
        METRICS_NAMESPACE (namespace of the model, default BENCH_TEAM),
        LLMISVC_NAME (gemma-agg | gemma-pd; empty = no server-side metrics),
        BENCH_START_FILE (default /results/start_ts, written before guidellm starts)
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SA_TOKEN = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")

# MLflow metric name -> (guidellm metric key, statistic)
METRICS = {
    "ttft_ms_p50": ("time_to_first_token_ms", "p50"),
    "ttft_ms_p95": ("time_to_first_token_ms", "p95"),
    "itl_ms_p50": ("inter_token_latency_ms", "p50"),
    "itl_ms_p95": ("inter_token_latency_ms", "p95"),
    "tpot_ms_p50": ("time_per_output_token_ms", "p50"),
    "tpot_ms_p95": ("time_per_output_token_ms", "p95"),
    "request_latency_s_p50": ("request_latency", "p50"),
    "request_latency_s_p95": ("request_latency", "p95"),
    "output_tokens_per_s": ("output_tokens_per_second", "mean"),
    "total_tokens_per_s": ("tokens_per_second", "mean"),
    "requests_per_s": ("requests_per_second", "mean"),
}

# server-side metric -> (candidate vLLM histogram names, unit scale)
SERVER_METRICS = {
    "prefill_time_s": (["vllm:request_prefill_time_seconds"], 1.0),
    "decode_time_s": (["vllm:request_decode_time_seconds"], 1.0),
    "queue_time_s": (["vllm:request_queue_time_seconds"], 1.0),
    "server_tpot_ms": (["vllm:request_time_per_output_token_seconds", "vllm:time_per_output_token_seconds", "vllm:inter_token_latency_seconds"], 1000.0),
    "server_e2e_s": (["vllm:e2e_request_latency_seconds"], 1.0),
}
# which pod role "owns" a headline metric: P/D -> the dedicated role, aggregated -> "both"
HEADLINE_ROLE = {
    "prefill_time_s": ["prefill", "both"],
    "decode_time_s": ["decode", "both"],
    "queue_time_s": ["decode", "both"],
    "server_tpot_ms": ["decode", "both"],
    "server_e2e_s": ["decode", "both"],
}
QUANTILES = {"p50": 0.5, "p95": 0.95}
MIN_WINDOW_S = 60          # Prometheus scrapes every 30 s; shorter windows give empty increase()


# ----------------------------------------------------------------------------- guidellm
def _status_summary(metrics: dict, key: str) -> dict | None:
    """guidellm StatusDistributionSummary -> the 'successful' DistributionSummary."""
    node = metrics.get(key)
    if not isinstance(node, dict):
        return None
    for status in ("successful", "total"):
        if isinstance(node.get(status), dict):
            return node[status]
    return node if "mean" in node else None


def _stat(summary: dict | None, stat: str) -> float | None:
    if not summary:
        return None
    if stat in ("mean", "median", "max", "min"):
        val = summary.get(stat)
    else:
        val = (summary.get("percentiles") or {}).get(stat)
    return float(val) if isinstance(val, (int, float)) else None


def _concurrency(bench: dict, index: int) -> int:
    strategy = (bench.get("config") or {}).get("strategy") or {}
    for key in ("streams", "max_concurrency", "concurrency"):
        if isinstance(strategy.get(key), (int, float)):
            return int(strategy[key])
    return index + 1


def _request_counts(bench: dict) -> dict[str, int]:
    totals = (bench.get("metrics") or {}).get("request_totals") or {}
    return {k: int(v) for k, v in totals.items() if isinstance(v, (int, float))}


def _window(bench: dict) -> tuple[float, float] | None:
    """Best effort: per-benchmark start/end epoch seconds from the guidellm report."""
    for node in (bench, bench.get("run_stats") or {}, bench.get("scheduler_state") or {},
                 (bench.get("metrics") or {}).get("run_stats") or {}):
        start, end = node.get("start_time"), node.get("end_time")
        if isinstance(start, (int, float)) and isinstance(end, (int, float)) and end > start:
            return float(start), float(end)
    return None


def parse(path: str) -> list[dict[str, Any]]:
    report = json.loads(Path(path).read_text())
    rows = []
    for i, bench in enumerate(report.get("benchmarks", [])):
        metrics = bench.get("metrics") or {}
        row: dict[str, Any] = {"concurrency": _concurrency(bench, i), "_window": _window(bench)}
        for name, (key, stat) in METRICS.items():
            row[name] = _stat(_status_summary(metrics, key), stat)
        counts = _request_counts(bench)
        row["requests_successful"] = counts.get("successful")
        row["requests_errored"] = counts.get("errored")
        rows.append(row)
    rows.sort(key=lambda r: r["concurrency"])
    return rows


# ----------------------------------------------------------------------------- Thanos
class Thanos:
    """Minimal client for the thanos-querier TENANCY port (9092): every query needs
    ?namespace=<ns> and the caller only needs `view` on that namespace."""

    def __init__(self, url: str, namespace: str, token: str):
        self.url, self.namespace, self.token = url.rstrip("/"), namespace, token
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE        # service-serving cert; in-cluster only

    def query(self, promql: str, at: float) -> list[dict]:
        qs = urllib.parse.urlencode({"query": promql, "time": f"{at:.3f}", "namespace": self.namespace})
        req = urllib.request.Request(f"{self.url}/api/v1/query?{qs}",
                                     headers={"Authorization": f"Bearer {self.token}"})
        with urllib.request.urlopen(req, context=self.ctx, timeout=30) as resp:
            body = json.loads(resp.read())
        if body.get("status") != "success":
            raise RuntimeError(body.get("error", "query failed"))
        return body["data"]["result"]


def server_metrics(thanos: Thanos, llmisvc: str, start: float, end: float) -> dict[str, float]:
    """Quantiles of the vLLM histograms over [start, end], per llm_isvc_role, plus headline values."""
    dur = max(int(end - start), MIN_WINDOW_S)
    out: dict[str, float] = {}
    for name, (candidates, scale) in SERVER_METRICS.items():
        for metric in candidates:
            got_any = False
            for qname, q in QUANTILES.items():
                promql = (f'histogram_quantile({q}, sum by (le, llm_isvc_role) '
                          f'(increase({metric}_bucket{{namespace="{thanos.namespace}",'
                          f'llm_isvc_name="{llmisvc}"}}[{dur}s])))')
                try:
                    result = thanos.query(promql, at=end)
                except Exception as exc:  # no access, metric missing, ...
                    print(f"  thanos: {metric} {qname}: {exc}", file=sys.stderr)
                    result = []
                for series in result:
                    role = series["metric"].get("llm_isvc_role", "both") or "both"
                    try:
                        val = float(series["value"][1]) * scale
                    except (KeyError, ValueError, IndexError):
                        continue
                    if val != val:          # NaN: no samples for this role in the window
                        continue
                    out[f"role.{role}.{name}_{qname}"] = val
                    got_any = True
            if got_any:
                break                       # first histogram name that exists wins
        for qname in QUANTILES:             # headline = the role that owns this phase
            for role in HEADLINE_ROLE[name]:
                key = f"role.{role}.{name}_{qname}"
                if key in out:
                    out[f"{name}_{qname}"] = out[key]
                    break
    return out


def enrich_with_server_metrics(rows: list[dict[str, Any]]) -> None:
    llmisvc = os.environ.get("LLMISVC_NAME", "")
    if not llmisvc:
        print("LLMISVC_NAME not set: skipping server-side (Thanos) metrics")
        return
    if not SA_TOKEN.exists():
        print("no service-account token: skipping server-side (Thanos) metrics")
        return
    namespace = os.environ.get("METRICS_NAMESPACE") or os.environ.get("BENCH_TEAM", "")
    thanos = Thanos(os.environ.get("THANOS_URL", "https://thanos-querier.openshift-monitoring.svc:9092"),
                    namespace, SA_TOKEN.read_text().strip())

    # Fallback window when guidellm doesn't record per-level timestamps: whole run, from the
    # start marker the Job writes before guidellm starts until now (guidellm just finished).
    end_all = time.time()
    start_file = Path(os.environ.get("BENCH_START_FILE", "/results/start_ts"))
    try:
        start_all = float(start_file.read_text().strip())
    except (OSError, ValueError):
        start_all = end_all - 900
    per_level = all(r["_window"] for r in rows)
    print(f"server metrics from Thanos ({namespace}/{llmisvc}), "
          f"{'per concurrency level' if per_level else 'whole-run window'}")
    if per_level:
        for r in rows:
            start, end = r["_window"]
            r.update(server_metrics(thanos, llmisvc, start, end))
    else:  # same values for every step; still useful for the peak_* comparison
        values = server_metrics(thanos, llmisvc, start_all, end_all)
        rows[-1].update(values)
        rows[-1]["_server_window"] = "whole-run"


# ----------------------------------------------------------------------------- MLflow
def _setup_auth() -> None:
    """Prefer MLflow's kubernetes-namespaced auth (needs the `kubernetes` package from
    mlflow[kubernetes]); fall back to sending the pod's SA token as a bearer token."""
    auth = os.environ.get("MLFLOW_TRACKING_AUTH")
    if auth:
        # Only keep it if MLflow actually has a request-auth plugin of that name (MLflow 3.10, pinned
        # to the RHOAI 3.4 server, has none - having the `kubernetes` package is not enough).
        try:
            import importlib.metadata as md
            if any(e.name == auth for e in md.entry_points(group="mlflow.request_auth_provider")):
                return
        except Exception:
            pass
        os.environ.pop("MLFLOW_TRACKING_AUTH", None)
    if not os.environ.get("MLFLOW_TRACKING_TOKEN") and SA_TOKEN.exists():
        os.environ["MLFLOW_TRACKING_TOKEN"] = SA_TOKEN.read_text().strip()


def _numeric(row: dict[str, Any]) -> dict[str, float]:
    return {k: v for k, v in row.items()
            if not k.startswith("_") and k != "concurrency" and isinstance(v, (int, float))}


def log(rows: list[dict[str, Any]], raw_path: str) -> str:
    import mlflow

    _setup_auth()
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    workspace = os.environ.get("MLFLOW_WORKSPACE")
    if workspace and hasattr(mlflow, "set_workspace"):
        mlflow.set_workspace(workspace)
    mlflow.set_experiment(os.environ.get("MLFLOW_EXPERIMENT_NAME", "serving-benchmarks"))

    config = os.environ.get("BENCH_CONFIG", "unknown")
    team = os.environ.get("BENCH_TEAM", workspace or "unknown")
    with mlflow.start_run(run_name=config) as run:
        mlflow.set_tags({
            "lab": "3",
            "team": team,
            "config": config,
            "station": os.environ.get("BENCH_STATION", ""),
            "profile": "a100",
            "server_metrics_window": rows[-1].get("_server_window", "per-level") if rows else "",
        })
        mlflow.log_params({
            "config": config,
            "station": os.environ.get("BENCH_STATION", ""),
            "gpu": "A100-80GB-PCIe (1/node, no RDMA)",
            "model": os.environ.get("BENCH_MODEL", ""),
            "llmisvc": os.environ.get("LLMISVC_NAME", ""),
            "target": os.environ.get("BENCH_TARGET", ""),
            "prompt_tokens": os.environ.get("BENCH_PROMPT_TOKENS", "1500"),
            "output_tokens": os.environ.get("BENCH_OUTPUT_TOKENS", "1500"),
            "concurrency_levels": ",".join(str(r["concurrency"]) for r in rows),
        })
        per_level_server = rows and rows[-1].get("_server_window") != "whole-run"
        for row in rows:
            step = row["concurrency"]
            for name, value in _numeric(row).items():
                if per_level_server or not (name.startswith("role.") or name in SERVER_METRICS_KEYS):
                    mlflow.log_metric(name, value, step=step)
        if rows:  # summary at peak load, for the compare-runs table
            peak = rows[-1]
            mlflow.log_metrics({f"peak_{k}": v for k, v in _numeric(peak).items()})
            mlflow.log_metric("peak_concurrency", peak["concurrency"])
        mlflow.log_artifact(raw_path, artifact_path="guidellm")
        return run.info.run_id


SERVER_METRICS_KEYS = {f"{m}_{q}" for m in SERVER_METRICS for q in QUANTILES}


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "/results/benchmarks.json"
    rows = parse(path)
    if not rows:
        print(f"No benchmarks found in {path}", file=sys.stderr)
        return 1
    try:
        enrich_with_server_metrics(rows)
    except Exception as exc:  # never lose the client-side results because of Thanos
        print(f"server-side metrics skipped: {exc}", file=sys.stderr)

    fmt = lambda v, w: f"{v:>{w}.1f}" if isinstance(v, (int, float)) else f"{'-':>{w}}"  # noqa: E731
    print(f"{'conc':>5} {'ttft_p50':>9} {'tpot_p50':>9} {'itl_p50':>8} {'prefill_s':>10} "
          f"{'decode_s':>9} {'out_tok/s':>10}")
    for r in rows:
        print(f"{r['concurrency']:>5} {fmt(r.get('ttft_ms_p50'), 9)} {fmt(r.get('tpot_ms_p50'), 9)} "
              f"{fmt(r.get('itl_ms_p50'), 8)} {fmt(r.get('prefill_time_s_p50'), 10)} "
              f"{fmt(r.get('decode_time_s_p50'), 9)} {fmt(r.get('output_tokens_per_s'), 10)}")
    run_id = log(rows, path)
    print(f"Logged MLflow run {run_id} (config={os.environ.get('BENCH_CONFIG')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
