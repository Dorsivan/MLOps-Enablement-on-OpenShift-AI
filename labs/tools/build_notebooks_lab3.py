#!/usr/bin/env python3
"""Generates labs/03-optimized-serving/analysis.ipynb (exercise) and solution/analysis_solution.ipynb.

Usage: python3 labs/tools/build_notebooks_lab3.py [path/to/labs]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def code(text: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.strip("\n").splitlines(keepends=True)}


INTRO = """
# Lab 3 – Analysis: where does the time go? Prefill vs. decode, aggregated vs. P/D split

Both teams on your station have run their round, so experiment **`serving-benchmarks`** holds:

| run name | config | what ran |
|---|---|---|
| `aggregated` | 2 replicas, every pod does prefill **and** decode (`llm_isvc_role=both`) | `gemma-agg` |
| `pd-split` | 1 **prefill** pod + 1 **decode** pod, KV cache moved via NIXL over TCP | `gemma-pd` |

(Facilitators may also have logged `plain-vllm`, the single-GPU standard vLLM baseline. It has client-side metrics only.)

**Headline metrics** (logged per concurrency level, `step = concurrency`):
- **Server side** (vLLM histograms from Thanos, per pod role):
  - `decode_time_s_p50/p95`: time a request spends decoding, on the decode pod (P/D) or the shared pod (aggregated)
  - `prefill_time_s_p50/p95`: time spent in prefill, on the prefill pod (P/D) or the shared pod
  - `server_tpot_ms_*`, `queue_time_s_*`, plus per role `role.<prefill|decode|both>.*`
- **Client side** (guidellm): `tpot_ms_*`, `itl_ms_*`, `output_tokens_per_s` and **`ttft_ms_*`**

On our A100 stations, TTFT for `pd-split` is **expected to be worse**: the KV cache crosses nodes over TCP, with no RDMA. We show it as the accepted trade-off. **The question is whether decode gets faster and steadier.**
"""

SETUP = """
import os
import math
import mlflow
import pandas as pd
import matplotlib.pyplot as plt
from mlflow.tracking import MlflowClient

TEAM = os.environ.get("LAB3_TEAM", "team-1")          # <- your team namespace
PARTNER = {"team-1": "team-2", "team-2": "team-1", "team-3": "team-4", "team-4": "team-3"}[TEAM]
mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "https://rh-ai.apps.ocp.paladinaura.com/mlflow"))
client = MlflowClient()

def runs_in(workspace: str) -> pd.DataFrame:
    \"\"\"FINISHED runs of experiment serving-benchmarks in one workspace (empty if none / no access).\"\"\"
    try:
        mlflow.set_workspace(workspace)
        exp = client.get_experiment_by_name("serving-benchmarks")
        if exp is None:
            return pd.DataFrame()
        df = mlflow.search_runs(experiment_ids=[exp.experiment_id], filter_string="attributes.status = 'FINISHED'",
                                order_by=["attributes.start_time DESC"])
        return df.assign(workspace=workspace, experiment_id=exp.experiment_id)
    except Exception as exc:
        print(f"cannot read {workspace}: {exc}")
        return pd.DataFrame()
"""

RUNS = """
# The two teams of a station split the rounds, so read both workspaces.
runs = pd.concat([runs_in(TEAM), runs_in(PARTNER)], ignore_index=True)
cols = ["workspace", "run_id", "tags.config", "params.station", "tags.server_metrics_window",
        "metrics.peak_decode_time_s_p50", "metrics.peak_decode_time_s_p95", "metrics.peak_server_tpot_ms_p50",
        "metrics.peak_tpot_ms_p50", "metrics.peak_prefill_time_s_p50", "metrics.peak_ttft_ms_p50",
        "metrics.peak_output_tokens_per_s"]
runs[[c for c in cols if c in runs.columns]]
"""

HISTORY = """
METRICS = [
    # decode (headline)
    "decode_time_s_p50", "decode_time_s_p95", "server_tpot_ms_p50", "server_tpot_ms_p95", "tpot_ms_p50", "tpot_ms_p95",
    "itl_ms_p50",
    # prefill
    "prefill_time_s_p50", "prefill_time_s_p95", "queue_time_s_p50",
    # trade-off + throughput
    "ttft_ms_p50", "ttft_ms_p95", "output_tokens_per_s",
]

def history(run_id: str, workspace: str) -> pd.DataFrame:
    \"\"\"Per-concurrency metric steps of one run, indexed by concurrency (NaN where a metric is missing,
    e.g. server-side metrics for plain-vllm, or a run whose Thanos query used the whole-run window).\"\"\"
    mlflow.set_workspace(workspace)
    frames = []
    for m in METRICS:
        h = client.get_metric_history(run_id, m)
        frames.append(pd.Series({p.step: p.value for p in h}, name=m, dtype="float64"))
    return pd.concat(frames, axis=1).sort_index().rename_axis("concurrency")

BENCH_CONFIGS = ["aggregated", "pd-split", "plain-vllm"]
latest = (runs[runs["tags.config"].isin(BENCH_CONFIGS)]
          .drop_duplicates("tags.config").set_index("tags.config"))
latest[["workspace", "run_id"]]
"""

EX1_MD = """
## Exercise 1 – the decode table
For each config in `latest`, call `history(row["run_id"], row["workspace"])` and store the result in
`hist` (dict: config -> DataFrame). Then show **decode time p50**, **server TPOT p50** and **client TPOT p50**
side by side per concurrency level.
"""
EX1_TODO = """
hist = {}
# TODO: fill hist[config] = history(row["run_id"], row["workspace"]) for every config in latest.iterrows()

decode_table = pd.concat({cfg: df[["decode_time_s_p50", "server_tpot_ms_p50", "tpot_ms_p50"]]
                          for cfg, df in hist.items()}, axis=1)
decode_table
"""
EX1_SOL = """
hist = {cfg: history(row["run_id"], row["workspace"]) for cfg, row in latest.iterrows()}

decode_table = pd.concat({cfg: df[["decode_time_s_p50", "server_tpot_ms_p50", "tpot_ms_p50"]]
                          for cfg, df in hist.items()}, axis=1)
decode_table
"""

EX2_MD = """
## Exercise 2 – plot it: decode first, TTFT last
Four panels against concurrency, one line per config:
1. **decode time** p50 (solid) and p95 (dashed) – the headline
2. **TPOT**: server side (solid) and client side (dotted)
3. **prefill time** p50 – who does the prefill work
4. **TTFT** p50 – the accepted trade-off on A100 (KV over TCP)
"""
PLOT_HEAD = """
fig, axes = plt.subplots(1, 4, figsize=(20, 4))
"""
PLOT_TODO = """
for cfg, df in hist.items():
    # TODO: axes[0]: df["decode_time_s_p50"] (marker="o", label=cfg) and df["decode_time_s_p95"] (linestyle="--")
    # TODO: axes[1]: df["server_tpot_ms_p50"] and df["tpot_ms_p50"] (linestyle=":")
    # TODO: axes[2]: df["prefill_time_s_p50"];  axes[3]: df["ttft_ms_p50"]
    pass
"""
PLOT_SOL = """
for cfg, df in hist.items():
    line, = axes[0].plot(df.index, df["decode_time_s_p50"], marker="o", label=f"{cfg} p50")
    axes[0].plot(df.index, df["decode_time_s_p95"], linestyle="--", color=line.get_color(), label=f"{cfg} p95")
    axes[1].plot(df.index, df["server_tpot_ms_p50"], marker="o", color=line.get_color(), label=f"{cfg} server")
    axes[1].plot(df.index, df["tpot_ms_p50"], linestyle=":", marker=".", color=line.get_color(), label=f"{cfg} client")
    axes[2].plot(df.index, df["prefill_time_s_p50"], marker="o", color=line.get_color(), label=cfg)
    axes[3].plot(df.index, df["ttft_ms_p50"], marker="o", color=line.get_color(), label=cfg)
"""
PLOT_TAIL = """
titles = ["decode time per request (s)  ← headline", "TPOT p50 (ms)", "prefill time p50 (s)",
          "TTFT p50 (ms)  (accepted trade-off)"]
for ax, title in zip(axes, titles):
    ax.set_title(title); ax.set_xlabel("concurrent requests"); ax.grid(alpha=.3); ax.legend(fontsize=7)
plt.tight_layout()
"""

EX3_MD = """
## Exercise 3 – prefill vs. decode per pod role (peak load)
`log_to_mlflow.py` also logged every server metric **per pod role** (`peak_role.<role>.<metric>`).
Build a table with rows = (config, role) and columns = prefill / decode / queue time p50 at peak load.
In `pd-split` you should see the prefill work on the **prefill** pod and almost none on the **decode** pod.
"""
EX3_TODO = """
rows = []
for cfg, row in latest.iterrows():
    for role in ("prefill", "decode", "both"):
        # TODO: read row.get(f"metrics.peak_role.{role}.prefill_time_s_p50") and the same for
        #       decode_time_s_p50 / queue_time_s_p50; skip the role if all three are NaN
        pass
roles = pd.DataFrame(rows)
roles
"""
EX3_SOL = """
rows = []
for cfg, row in latest.iterrows():
    for role in ("prefill", "decode", "both"):
        vals = {m: row.get(f"metrics.peak_role.{role}.{m}_p50", float("nan"))
                for m in ("prefill_time_s", "decode_time_s", "queue_time_s")}
        if all(pd.isna(v) for v in vals.values()):
            continue
        rows.append({"config": cfg, "role": role, **vals})
roles = pd.DataFrame(rows).set_index(["config", "role"]) if rows else pd.DataFrame()
roles
"""

EX4_MD = """
## Exercise 4 – log the comparison back to MLflow
Create a summary run (`run_name="comparison"`, tag `config=comparison`) in **your** workspace that stores
the figure and the ratios `pd-split / aggregated` at peak load for **decode time p50 and p95**, **server
TPOT p50**, **prefill time p50** and **TTFT p50**. A ratio below 1 means the split is faster.
"""
EX4_TODO = """
RATIO_METRICS = ["decode_time_s_p50", "decode_time_s_p95", "server_tpot_ms_p50", "prefill_time_s_p50", "ttft_ms_p50"]
agg, pd_ = latest.loc["aggregated"], latest.loc["pd-split"]
ratios = {}
# TODO: ratios[f"pd_vs_agg_{m}"] = pd_[f"metrics.peak_{m}"] / agg[f"metrics.peak_{m}"]  (skip if either is NaN)

mlflow.set_workspace(TEAM)
mlflow.set_experiment("serving-benchmarks")
with mlflow.start_run(run_name="comparison"):
    mlflow.set_tag("config", "comparison")
    # TODO: mlflow.log_figure(fig, "prefill_decode_vs_load.png") and mlflow.log_metrics(ratios)
    pass
ratios
"""
EX4_SOL = """
RATIO_METRICS = ["decode_time_s_p50", "decode_time_s_p95", "server_tpot_ms_p50", "prefill_time_s_p50", "ttft_ms_p50"]
agg, pd_ = latest.loc["aggregated"], latest.loc["pd-split"]
ratios = {}
for m in RATIO_METRICS:
    a, p = agg.get(f"metrics.peak_{m}", float("nan")), pd_.get(f"metrics.peak_{m}", float("nan"))
    if not (pd.isna(a) or pd.isna(p) or a == 0):
        ratios[f"pd_vs_agg_{m}"] = p / a

mlflow.set_workspace(TEAM)                      # log the comparison into YOUR workspace
mlflow.set_experiment("serving-benchmarks")
with mlflow.start_run(run_name="comparison"):
    mlflow.set_tag("config", "comparison")
    mlflow.log_figure(fig, "prefill_decode_vs_load.png")
    mlflow.log_metrics(ratios)
    flat = decode_table.copy()
    flat.columns = [f"{cfg}:{metric}" for cfg, metric in flat.columns]
    mlflow.log_table(flat.reset_index(), "decode_table.json")
    if not roles.empty:
        mlflow.log_table(roles.reset_index(), "per_role_peak.json")
ratios
"""

DISCUSS = """
## Discuss (3 bullets in your team's notes)
1. **Decode:** did `decode_time_s` and TPOT go down with the split, especially at **p95** and at higher
   concurrency? Why? In `aggregated`, a long prefill of *another* request is batched into the same GPU
   steps and stalls everyone's token streaming. The P/D decode pod only decodes.
2. **Prefill and TTFT:** prefill moved to its own pod (check `role.prefill.*`). So why is TTFT still
   worse? On these A100 nodes there is **one GPU per node and no RDMA**, so after prefill the request's
   KV cache (about 1500 prompt tokens of KV, hundreds of MB) is shipped to the other node **over TCP**
   (NIXL/UCX `tcp,cuda_copy`) before the first token can be decoded. We accepted this cost up front.
   With RDMA or NVLink (several GPUs in one node), that transfer would be much cheaper.
3. **Production choice:** arbiter makes 3 long-output calls per request. Which config would you put
   behind MaaS for it, and what would make you revisit that? Think about: output length vs. prompt
   length, latency SLO on TPOT vs. TTFT, and GPU count (2 GPUs either way here).

Open Grafana (llm-d P/D dashboard) for each run's time window to see prefill vs. decode pod load,
KV-cache usage and queue depth.
"""


def notebook(solution: bool) -> dict:
    cells = [md(INTRO), code(SETUP), code(RUNS), code(HISTORY),
             md(EX1_MD), code(EX1_SOL if solution else EX1_TODO),
             md(EX2_MD), code(PLOT_HEAD + (PLOT_SOL if solution else PLOT_TODO) + PLOT_TAIL),
             md(EX3_MD), code(EX3_SOL if solution else EX3_TODO),
             md(EX4_MD), code(EX4_SOL if solution else EX4_TODO),
             md(DISCUSS)]
    return {"cells": cells, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"}}, "nbformat": 4, "nbformat_minor": 5}


def main() -> None:
    labs = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
    lab = labs / "03-optimized-serving"
    for sol, path in ((False, lab / "analysis.ipynb"), (True, lab / "solution" / "analysis_solution.ipynb")):
        nb = notebook(sol)
        for i, c in enumerate(nb["cells"]):
            c["id"] = f"lab3-{'sol' if sol else 'ex'}-{i:02d}"
        path.write_text(json.dumps(nb, indent=1) + "\n")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
