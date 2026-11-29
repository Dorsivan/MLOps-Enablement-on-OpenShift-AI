#!/usr/bin/env python3
"""Lab 3 check: both serving configs were benchmarked and logged to MLflow.

Passes (exit 0) when experiment "serving-benchmarks" has at least one FINISHED run tagged
config=aggregated and one tagged config=pd-split, each with client-side decode metrics (TPOT/ITL)
and throughput. Server-side prefill/decode times (from Thanos) are reported and WARNED about if
missing, but not required (the Thanos query is best effort).
Runs are looked up in the team's workspace first, then in the station partner's workspace
(the two teams of a station split the rounds). Prints a side-by-side summary.

Usage (from your workbench):  python check.py --team team-1
"""
from __future__ import annotations

import argparse
import os
import sys

REQUIRED = ["peak_output_tokens_per_s", "peak_tpot_ms_p50", "peak_itl_ms_p50"]
SERVER = ["peak_decode_time_s_p50", "peak_prefill_time_s_p50"]
TABLE = ["peak_decode_time_s_p50", "peak_decode_time_s_p95", "peak_server_tpot_ms_p50", "peak_tpot_ms_p50",
         "peak_itl_ms_p50", "peak_prefill_time_s_p50", "peak_output_tokens_per_s",
         "peak_ttft_ms_p50"]   # TTFT last: the accepted trade-off on A100 (KV over TCP)
CONFIGS = ["aggregated", "pd-split"]
PARTNERS = {"team-1": "team-2", "team-2": "team-1", "team-3": "team-4", "team-4": "team-3"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default=os.environ.get("LAB3_TEAM"), help="team-1..team-4")
    ap.add_argument("--experiment", default="serving-benchmarks")
    args = ap.parse_args()
    if not args.team:
        print("FAIL: pass --team team-N (or set LAB3_TEAM)")
        return 2

    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI",
                                           "https://rh-ai.apps.ocp.paladinaura.com/mlflow"))
    partner = PARTNERS.get(args.team)

    def latest_run(workspace: str, cfg: str):
        try:
            mlflow.set_workspace(workspace)
            client = MlflowClient()
            exp = client.get_experiment_by_name(args.experiment)
            if exp is None:
                return None
            runs = client.search_runs([exp.experiment_id],
                                      filter_string=f"tags.config = '{cfg}' and attributes.status = 'FINISHED'",
                                      order_by=["attributes.start_time DESC"], max_results=1)
            return runs[0] if runs else None
        except Exception as exc:  # no access to the partner workspace, etc.
            print(f"  (could not read workspace {workspace}: {exc.__class__.__name__})")
            return None

    ok = True
    summary = {}
    for cfg in CONFIGS:
        run = latest_run(args.team, cfg)
        where = args.team
        if run is None and partner:
            run, where = latest_run(partner, cfg), partner
        if run is None:
            print(f"FAIL: no finished run with tag config={cfg} in {args.team} or {partner}")
            ok = False
            continue
        print(f"found {cfg}: run {run.info.run_id} in workspace {where}")
        runs = [run]
        m = runs[0].data.metrics
        missing = [k for k in REQUIRED if k not in m]
        if missing:
            print(f"FAIL: run {runs[0].info.run_id} ({cfg}) is missing metrics {missing}")
            ok = False
        no_server = [k for k in SERVER if k not in m]
        if no_server:
            print(f"WARN: run {runs[0].info.run_id} ({cfg}) has no server-side {no_server} "
                  "(Thanos query failed? check the log-to-mlflow container log)")
        summary[cfg] = m

    if summary:
        print(f"{'metric (peak load)':<28}" + "".join(f"{c:>14}" for c in summary))
        for k in TABLE:
            print(f"{k:<28}" + "".join(f"{summary[c].get(k, float('nan')):>14.1f}" for c in summary))
    print("PASS: both configs benchmarked" if ok else "Lab 3 not complete yet")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
