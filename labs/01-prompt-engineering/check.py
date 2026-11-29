#!/usr/bin/env python3
"""Lab 1 check: at least two prompt-variant runs (tag lab=1) with quick-scorer metrics,
and at least one arbiter trace in experiment 'arbiter'."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # labs/

import mlflow  # noqa: E402

from common import workshop_env  # noqa: E402
from common.checks import Checker, get_experiment, recent_traces  # noqa: E402

EXPERIMENT = "arbiter"
QUICK = ("is_valid_yaml", "has_resource_limits", "has_security_context")

c = Checker("Lab 1: prompt crafting and iteration")
workshop_env.load_env(experiment=EXPERIMENT, quiet=True)
workshop_env.setup_mlflow(EXPERIMENT)

exp = get_experiment(EXPERIMENT)
if not c.expect(exp is not None, f"experiment '{EXPERIMENT}' exists"):
    c.done()

traces = recent_traces(exp.experiment_id, max_results=50)
pipeline_traces = [
    t for t in traces
    if any(s.name == "k8s_manifest_pipeline" for s in t.data.spans)
]
c.expect(pipeline_traces, f"{len(pipeline_traces)} arbiter pipeline trace(s) found")

runs = mlflow.search_runs(experiment_ids=[exp.experiment_id], filter_string="tags.lab = '1'")
c.expect(len(runs) >= 2, f"{len(runs)} Lab 1 variant run(s) (need at least 2)", "use run_variant(...) for each variant")

scored = 0
for _, row in runs.iterrows():
    metric_cols = [col for col in runs.columns if col.startswith("metrics.") and row.notna()[col]]
    if all(any(col.startswith(f"metrics.{q}") for col in metric_cols) for q in QUICK):
        scored += 1
c.expect(scored >= 2, f"{scored} run(s) carry all quick-scorer metrics {QUICK}")

params = runs.get("params.overridden_prompts")
c.expect(
    params is not None and any(p and p != "none" for p in params.dropna()),
    "at least one run overrides a prompt",
    "pass overrides={...} to run_variant",
)
c.done()
