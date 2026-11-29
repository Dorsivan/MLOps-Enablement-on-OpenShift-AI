#!/usr/bin/env python3
"""Copy a finished LMEvalJob's results into MLflow (Lab 4, part C).

On RHOAI 3.4 an LMEvalJob does not export to MLflow by itself. Its results are a
JSON string in `.status.results` (the lm-evaluation-harness output). This
script reads them through the Kubernetes API and logs:
  * one metric per task/metric (e.g. `ifeval.prompt_level_strict_acc`)
  * params: model, tasks, limit
  * the raw results JSON as an artifact

    python lmeval/solution/lmeval_to_mlflow.py [--job arbiter-model-ifeval]

Needs `get` on lmevaljobs.trustyai.opendatahub.io in your namespace (tenants chart).
"""
import argparse
import json
import os
import pathlib
import sys

import requests

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3]))  # -> labs/
from common import workshop_env  # noqa: E402

SA_DIR = pathlib.Path("/var/run/secrets/kubernetes.io/serviceaccount")


def get_job(ns: str, name: str) -> dict:
    tok = os.environ.get("KUBE_TOKEN") or (SA_DIR / "token").read_text().strip()
    api = os.environ.get("KUBE_API", "https://kubernetes.default.svc")
    ca = str(SA_DIR / "ca.crt") if (SA_DIR / "ca.crt").exists() else False
    url = f"{api}/apis/trustyai.opendatahub.io/v1alpha1/namespaces/{ns}/lmevaljobs/{name}"
    r = requests.get(url, headers={"Authorization": f"Bearer {tok}"}, verify=ca, timeout=30)
    r.raise_for_status()
    return r.json()


def flatten(results: dict) -> dict[str, float]:
    out: dict[str, float] = {}
    for task, metrics in results.get("results", {}).items():
        for key, value in metrics.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                # lm-eval keys look like "prompt_level_strict_acc,none"
                metric = key.replace(",none", "").replace(",", "_")
                out[f"{task}.{metric}"] = float(value)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", default="arbiter-model-ifeval")
    ap.add_argument("--experiment", default="arbiter-eval")
    args = ap.parse_args()

    workshop_env.load_env(experiment=args.experiment, quiet=True)
    ns = workshop_env.current_namespace()
    job = get_job(ns, args.job)
    status = job.get("status", {})
    if status.get("state") != "Complete" or not status.get("results"):
        sys.exit(f"LMEvalJob {args.job} not complete yet (state={status.get('state')}, reason={status.get('reason')})")

    results = json.loads(status["results"])
    metrics = flatten(results)

    import mlflow

    workshop_env.setup_mlflow()
    spec = job["spec"]
    with mlflow.start_run(run_name=f"lmeval-{args.job}") as run:
        mlflow.set_tags({"source": "trustyai-lmeval", "lmevaljob": args.job,
                         "arbiter.model": os.environ.get("MODEL_NAME", "")})
        mlflow.log_params({
            "model_type": spec.get("model"),
            "tasks": ",".join(spec.get("taskList", {}).get("taskNames", [])),
            "limit": spec.get("limit"),
            **{f"model_arg.{a['name']}": a.get("value") for a in spec.get("modelArgs", [])
               if a["name"] in ("model", "base_url")},
        })
        mlflow.log_metrics(metrics)
        mlflow.log_dict(results, "lmeval_results.json")
    for k, v in sorted(metrics.items()):
        print(f"{k:50s} {v:.4f}")
    print(f"logged to MLflow run {run.info.run_id}")


if __name__ == "__main__":
    main()
