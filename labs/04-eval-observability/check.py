#!/usr/bin/env python3
"""Lab 4 check: exit 0 when the expected results exist in MLflow.

    python check.py                  # part A (eval runs + Excel artifacts) + part C (LMEval logged)
    python check.py --pipeline       # also require part B (gate run from the KFP pipeline)
    python check.py --skip-lmeval    # if part C was skipped

Looks in experiment `arbiter-eval` in your MLflow workspace (= your namespace).
"""
import argparse
import pathlib
import sys

_here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(next(p for p in [_here, *_here.parents] if (p / "common" / "workshop_env.py").exists())))
from common import workshop_env  # noqa: E402

OK, FAIL = "✔", "✘"


def has_excel(client, run_id: str, path: str = "") -> bool:
    for f in client.list_artifacts(run_id, path):
        if f.is_dir and has_excel(client, run_id, f.path):
            return True
        if f.path.endswith(".xlsx"):
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipeline", action="store_true")
    ap.add_argument("--skip-lmeval", action="store_true")
    args = ap.parse_args()

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    exp = workshop_env.setup_mlflow()
    from mlflow.tracking import MlflowClient

    client = MlflowClient()
    runs = client.search_runs([exp.experiment_id], max_results=500, order_by=["attributes.start_time DESC"])
    by_name: dict[str, list] = {}
    for r in runs:
        by_name.setdefault(r.info.run_name or "", []).append(r)

    results: list[tuple[bool, str]] = []

    # Part A: one eval run per alias (notebook "eval-<alias>" or pipeline "kfp-<alias>"), with metrics + Excel
    for alias in ("staging", "production"):
        cands = by_name.get(f"eval-{alias}", []) + by_name.get(f"kfp-{alias}", [])
        good = [r for r in cands if r.data.metrics and has_excel(client, r.info.run_id)]
        if good:
            m = good[0].data.metrics
            yaml_ok = m.get("is_valid_yaml/mean")
            results.append((True, f"eval run for {alias!r}: {good[0].info.run_name} "
                                  f"({len(m)} metrics, is_valid_yaml/mean={yaml_ok}) + Excel artifact"))
        elif cands:
            results.append((False, f"eval run for {alias!r} exists but has no metrics or no .xlsx artifact"))
        else:
            results.append((False, f"no eval run for {alias!r} (expected run name eval-{alias})"))

    # Part B (optional): the pipeline's gate step logs a run named kfp-gate
    if args.pipeline:
        gates = by_name.get("kfp-gate", [])
        if gates:
            results.append((True, f"pipeline gate ran: passed={gates[0].data.tags.get('gate.passed')}"))
        else:
            results.append((False, "no kfp-gate run: submit the pipeline (solution/run_pipeline.py)"))

    # Part C: LMEval results copied to MLflow
    if not args.skip_lmeval:
        lm = [r for r in runs if r.data.tags.get("source") == "trustyai-lmeval" and r.data.metrics]
        if lm:
            k, v = next(iter(sorted(lm[0].data.metrics.items())))
            results.append((True, f"LMEval results logged ({lm[0].info.run_name}: {k}={v:.3f})"))
        else:
            results.append((False, "no LMEval run: apply lmeval/…/lmevaljob.yaml, then run lmeval/solution/lmeval_to_mlflow.py"))

    for ok, msg in results:
        print(f"{OK if ok else FAIL} {msg}")
    passed = all(ok for ok, _ in results)
    print("\nLab 4 complete!" if passed else "\nNot there yet; see the ✘ lines above.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
