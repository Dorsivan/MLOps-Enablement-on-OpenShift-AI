#!/usr/bin/env python3
"""Log example/sample_runs.json (SYNTHETIC numbers) into MLflow so the Lab 3 analysis can be shown
without GPUs. Runs go to experiment `lab3-example-synthetic` (never mixed with real benchmarks) and
carry tag synthetic=true. Usage (workbench): python example/log_sample_to_mlflow.py"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # labs/
from common import workshop_env  # noqa: E402

import mlflow  # noqa: E402

workshop_env.load_env(quiet=True)
workshop_env.setup_mlflow("lab3-example-synthetic")
data = json.loads((pathlib.Path(__file__).parent / "sample_runs.json").read_text())
for name, run in data["runs"].items():
    with mlflow.start_run(run_name=f"{name} (synthetic)"):
        mlflow.set_tags({"synthetic": "true", "lab": "3-example", "config": name, "model": data.get("model", "")})
        mlflow.log_params({**run.get("params", {}), "prompt_tokens": data.get("prompt_tokens"), "output_tokens": data.get("output_tokens")})
        for metric, series in run["history"].items():
            for conc, value in sorted(series.items(), key=lambda kv: int(kv[0])):
                mlflow.log_metric(metric, float(value), step=int(conc))
        peak = max(int(c) for c in next(iter(run["history"].values())))
        for metric, series in run["history"].items():
            mlflow.log_metric(f"peak_{metric}", float(series[str(peak)]))
    print("logged", name)
