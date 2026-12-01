#!/usr/bin/env python3
"""Inventory of an MLflow workspace: experiments (+ run counts, trace counts), prompts (+ aliases), datasets.
Usage: MLFLOW_WORKSPACE=workshop-demo python tests/mlflow_inventory.py   (inside the cluster, or with
MLFLOW_TRACKING_TOKEN set). Prints direct UI links."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "labs"))
from common import workshop_env  # noqa: E402
import mlflow  # noqa: E402
from mlflow import MlflowClient  # noqa: E402

workshop_env.load_env(quiet=True)
workshop_env.apply_mlflow_auth()
mlflow.set_tracking_uri(os.environ["MLFLOW_TRACKING_URI"])
ws = os.environ["MLFLOW_WORKSPACE"]
mlflow.set_workspace(ws)
c = MlflowClient()
ui = os.environ["MLFLOW_TRACKING_URI"].rstrip("/")
print(f"== workspace {ws}")
for e in c.search_experiments():
    runs = c.search_runs([e.experiment_id], max_results=1000)
    try:
        ntr = len(mlflow.search_traces(experiment_ids=[e.experiment_id], max_results=500, return_type="list"))
    except Exception:
        ntr = "?"
    print(f"{e.name:28s} runs={len(runs):3d} traces={ntr!s:>4}  {ui}/#/experiments/{e.experiment_id}?workspace={ws}")
print("== prompts")
for p in mlflow.genai.search_prompts(max_results=100):
    aliases = getattr(p, "aliases", None) or {}
    try:
        latest = mlflow.genai.load_prompt(f"prompts:/{p.name}@latest").version
    except Exception:
        latest = "?"
    print(f"  {p.name:28s} latest=v{latest} aliases={aliases}")
print("== datasets")
try:
    from mlflow.genai.datasets import search_datasets
    for d in search_datasets(max_results=50):
        print("  ", d.name, getattr(d, "dataset_id", ""))
except Exception as exc:
    print("  (search_datasets unavailable:", type(exc).__name__, ")")
