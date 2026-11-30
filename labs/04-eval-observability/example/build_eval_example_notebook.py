import json, sys, pathlib
out = pathlib.Path(sys.argv[1])
cells = []
def md(s): cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)})
def code(s): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n").splitlines(True)})

md("""
# Lab 4 example: a tiny evaluation with `llm_evaluation`

A facilitator demo of the building blocks Lab 4 uses, on a small scale:
* **3 records**: app descriptions arbiter turns into Kubernetes manifests.
* **2 code scorers**: deterministic checks written with `@scorer`.
* **1 custom LLM judge**: the shared `qwen3-30b` (through MaaS) decides "production-ready?".

Everything lands in MLflow: one evaluation run with metrics, one trace per record (the full arbiter
pipeline, because arbiter runs **in-process**), and the Excel report as an artifact.
""")
code("""
import sys, pathlib
LABS = next(p for p in [pathlib.Path.cwd(), *pathlib.Path.cwd().parents] if (p / "common").is_dir())
sys.path.insert(0, str(LABS))

from common import workshop_env
workshop_env.load_env(experiment="lab4-example")
workshop_env.setup_mlflow()
""")
md("""
## 1. Data: three records
Each record has `inputs` (what goes into the predict function) and optional `expectations`.
""")
code("""
records = [
    {"inputs": {"description": "A Python Flask web application with PostgreSQL database and Redis cache"},
     "expectations": {"expected_resources": ["Deployment", "Service", "ConfigMap", "Secret"]}},
    {"inputs": {"description": "A static website served by nginx with TLS termination"},
     "expectations": {"expected_resources": ["Deployment", "Service", "Ingress"]}},
    {"inputs": {"description": "A scheduled data pipeline that runs ETL jobs every hour using Python"},
     "expectations": {"expected_resources": ["CronJob", "ConfigMap", "Secret"]}},
]
len(records)
""")
md("""
## 2. Two code scorers
A scorer is a plain function decorated with `@scorer`. It declares only the arguments it needs
(`inputs`, `outputs`, `expectations`, `trace`) and returns a bool, number or string.
""")
code("""
import yaml
from llm_evaluation import scorer

def _docs(text):
    try:
        return [d for d in yaml.safe_load_all(text) if isinstance(d, dict)]
    except yaml.YAMLError:
        return []

@scorer
def is_valid_yaml(outputs: str) -> bool:
    \"\"\"The final manifests parse as one or more YAML documents.\"\"\"
    return len(_docs(outputs)) > 0

@scorer
def has_resource_limits(outputs: str) -> bool:
    \"\"\"Every container in every workload sets requests AND limits.\"\"\"
    workloads = [d for d in _docs(outputs) if d.get("kind") in ("Deployment", "StatefulSet", "CronJob", "Job")]
    if not workloads:
        return False
    for d in workloads:
        spec = d.get("spec", {})
        pod = spec.get("jobTemplate", {}).get("spec", {}).get("template", {}) if d["kind"] == "CronJob" else spec.get("template", {})
        for c in pod.get("spec", {}).get("containers", []):
            r = c.get("resources", {})
            if not (r.get("requests") and r.get("limits")):
                return False
    return True
""")
md("""
## 3. One custom LLM judge
`create_judge` wraps MLflow's `make_judge`. The instructions reference `{{ inputs }}` and `{{ outputs }}`.
The judge model is the shared `qwen3-30b` through MaaS. `llm_evaluation` takes the endpoint and key from the environment,
which `load_env()` filled in.
""")
code("""
from llm_evaluation import create_judge

production_ready = create_judge(
    name="production_ready",
    description="Are the generated manifests production-ready?",
    instructions=(
        "You review Kubernetes manifests.\\n"
        "Application description: {{ inputs }}\\n"
        "Generated manifests:\\n{{ outputs }}\\n\\n"
        "Answer true only if the manifests include resource requests/limits, liveness or readiness "
        "probes, a non-root securityContext and every resource the application needs."
    ),
    feedback_value_type=bool,
)
""")
md("""
## 4. Run the evaluation
`predict_inprocess` calls arbiter's `run_pipeline` inside this Python process, so each row's trace contains
the whole analyze → generate → review chain. `evaluate()` also writes an Excel report and logs it to the run.
""")
code("""
from common import arbiter_eval
from llm_evaluation import evaluate

result = evaluate(
    data=records,
    predict_fn=arbiter_eval.predict_inprocess,
    scorers=[is_valid_yaml, has_resource_limits, production_ready],
    run_name="example-eval",
    tags={"lab": "4", "kind": "example"},
    log_excel_to_mlflow=True,
)
result.metrics
""")
code("""
cols = [c for c in result.result_df.columns if c.endswith("/value") or c in ("request", "inputs")]
result.result_df[cols].head()
""")
md("""
## 5. Look at it in MLflow
* **Experiment `lab4-example` → run `example-eval`:** metrics `is_valid_yaml/mean`, `has_resource_limits/mean`,
  `production_ready/mean`, and the `.xlsx` report under *Artifacts*.
* **The run's evaluation tab:** one row per record with each scorer's value and the judge's rationale.
* **Traces:** open a trace to see `k8s_manifest_pipeline` → `analyze` / `generate` / `review`, with token usage per call.

**Takeaway for the lab:** the same three building blocks (dataset, scorers, judge) scaled to 15 records and
two prompt aliases, then wrapped in a pipeline with a gate, is exactly what Lab 4 builds.
""")
code("""
print(workshop_env.mlflow_ui_link())
""")
nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3.12", "language": "python", "name": "python3"},
      "language_info": {"name": "python", "version": "3.12"}}, "nbformat": 4, "nbformat_minor": 5}
for i, c in enumerate(cells): c["id"] = f"cell-{i:02d}"
out.write_text(json.dumps(nb, indent=1) + "\n")
print("wrote", out)
