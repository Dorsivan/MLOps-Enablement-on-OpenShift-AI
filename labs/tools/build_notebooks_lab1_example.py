"""Builds labs/01-prompt-engineering/example/lab1_example.ipynb and patches the solution notebook."""
import json, pathlib, sys

LAB = pathlib.Path(sys.argv[1])  # .../labs/01-prompt-engineering

def md(s): return {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)}
def code(s): return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n").splitlines(True)}
META = {"kernelspec": {"display_name": "Python 3.12", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"}}

BOOT = '''
# Bootstrap: make labs/common importable and load the workshop environment
import os, sys, pathlib
LABS = pathlib.Path.cwd().resolve()
while LABS.name != "labs" and LABS != LABS.parent:
    LABS = LABS.parent
sys.path.insert(0, str(LABS))
from common import workshop_env
env = workshop_env.load_env(experiment="arbiter")
'''

cells = [
md('''
# Lab 1 example: one prompt change, measured end to end (facilitator demo, ~8 min)

**Scenario:** arbiter's `generate` step often forgets **health probes** and the standard **`app.kubernetes.io/*` labels**.
The `review` step usually repairs that later, which hides the problem and costs an extra round of tokens.
We change only the **`generate` system prompt**, then measure the effect on the *raw* `generate` output.

What this shows (the same loop participants use in the lab):
1. Read one pipeline trace and its token usage.
2. Record a **baseline** as an MLflow run with params, prompt text and metrics.
3. Change one prompt (rules + output format in the **system** prompt; the request data stays in the user prompt).
4. Record the **variant** the same way and compare both runs in the MLflow UI.

This is a different step (`generate`) from the lab exercises (`analyze`, `review`, temperature), so it doesn't give answers away.
'''),
code(BOOT),
code('''
import mlflow
import pandas as pd
import yaml
from common import arbiter_eval
from common.prompt_lab import prompt_overrides, show_prompt, token_usage_table
from app.models import GenerateRequest
from app.pipeline import run_pipeline, analyze, generate

os.environ["ARBITER_PROMPT_SOURCE"] = "code"   # read prompts from code, so we can swap one in-process
exp = workshop_env.setup_mlflow("arbiter")
mlflow.openai.autolog()                        # every LLM call becomes a traced span
print("MLflow UI:", workshop_env.mlflow_ui_link(exp.experiment_id))
'''),
md('''
## 1. The three inputs and the two measurements
Three HTTP services from the shared eval dataset (probes matter for all of them). For each request we score the **raw
`generate` output** (`resp.raw_manifests`), before `review` touches it:
- `has_health_probes`: every long-running container has a liveness or readiness probe (shared scorer from `labs/common`),
- `has_std_labels`: every workload carries `app.kubernetes.io/name` and `app.kubernetes.io/component` (small local check).
'''),
code('''
INPUTS = [arbiter_eval.RECORDS[i]["inputs"]["description"] for i in (2, 5, 13)]
for d in INPUTS:
    print("-", d)

WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}

def has_std_labels(manifests: str) -> bool:
    try:
        docs = [d for d in yaml.safe_load_all(manifests) if isinstance(d, dict)]
    except yaml.YAMLError:
        return False
    workloads = [d for d in docs if d.get("kind") in WORKLOAD_KINDS]
    if not workloads:
        return False
    need = {"app.kubernetes.io/name", "app.kubernetes.io/component"}
    return all(need <= set((d.get("metadata") or {}).get("labels") or {}) for d in workloads)

def score(scorer, text):
    """Call a shared @scorer directly and return a plain bool."""
    value = scorer(outputs=text)
    return bool(getattr(value, "value", value))
'''),
md('''
## 2. One request, one trace
Before measuring anything, look at what a single request costs: one parent span, three LLM steps, three autologged completions.
'''),
code('''
resp = run_pipeline(GenerateRequest(description=INPUTS[0], namespace="lab1-example"))
trace = mlflow.get_trace(mlflow.get_last_active_trace_id())
usage = pd.DataFrame(token_usage_table(trace))
display(usage)
print("tokens for one request:", int(usage["total_tokens"].dropna().sum()))
print("raw generate output has probes:", score(arbiter_eval.has_health_probes, resp.raw_manifests),
      "| std labels:", has_std_labels(resp.raw_manifests))
'''),
md('''
## 3. A helper that turns one variant into one MLflow run
Same pattern as `run_variant` in the lab: params, the prompt text as an artifact, one row per input, mean metrics.
'''),
code('''
@mlflow.trace(name="example_analyze_generate", span_type="CHAIN")
def analyze_and_generate(desc, namespace="lab1-example"):
    """analyze -> generate only (no review); returns (raw manifests, trace id)."""
    plan = analyze(desc, None, namespace)
    raw = generate(plan, desc, namespace, 2)
    return raw, mlflow.get_active_trace_id()


def run_example_variant(name, overrides=None):
    overrides = overrides or {}
    rows = []
    with mlflow.start_run(run_name=f"example-{name}", tags={"lab": "1-example", "variant": name}):
        mlflow.log_params({"variant": name, "model": os.environ.get("MODEL_NAME", ""),
                           "overridden_prompts": ",".join(sorted(overrides)) or "none",
                           "n_inputs": len(INPUTS)})
        for const, text in overrides.items():
            mlflow.log_text(text, f"prompts/{const}.txt")
        with prompt_overrides(**overrides):
            for desc in INPUTS:
                # Only analyze + generate matter here (we score the raw generate output), so skip the
                # review call. A failing input is recorded instead of stopping the demo.
                try:
                    raw, trace_id = analyze_and_generate(desc)
                    rows.append({
                        "description": desc,
                        "probes": score(arbiter_eval.has_health_probes, raw),
                        "std_labels": has_std_labels(raw),
                        "valid_yaml": score(arbiter_eval.is_valid_yaml, raw),
                        "error": "",
                        "trace_id": trace_id,
                    })
                except Exception as exc:  # e.g. the model returned invalid JSON in analyze
                    rows.append({"description": desc, "probes": 0.0, "std_labels": 0.0,
                                 "valid_yaml": 0.0, "error": type(exc).__name__, "trace_id": None})
        df = pd.DataFrame(rows)
        mlflow.log_metrics({
            "raw_probes_rate": df["probes"].mean(),
            "raw_std_labels_rate": df["std_labels"].mean(),
            "raw_valid_yaml_rate": df["valid_yaml"].mean(),
        })
        mlflow.log_table(df, "per_input.json")
    display(df.drop(columns=["trace_id"]))
    return df
'''),
md('''
## 4. Baseline
'''),
code('''
show_prompt("GENERATE_SYSTEM_PROMPT")
baseline = run_example_variant("generate-baseline")
'''),
md('''
## 5. The change: explicit, checkable rules in the system prompt
"Use best practices" is vague; the model has to guess what we check. The variant spells out the exact fields the scorers
look for and keeps the output contract (YAML only, `---` separators) unchanged.
'''),
code('''
generate_system_v2 = """You are a Kubernetes manifest generator. You produce production-ready Kubernetes YAML.

Every manifest you output MUST follow these rules:
1. Every resource has metadata.labels with app.kubernetes.io/name (the application name) and
   app.kubernetes.io/component (e.g. "server", "worker", "database"), plus app.kubernetes.io/part-of.
2. Every long-running container (Deployment, StatefulSet, DaemonSet) has BOTH a livenessProbe and a readinessProbe.
   Use an httpGet probe on the container port for HTTP services, a tcpSocket probe otherwise.
3. Every container sets resources.requests and resources.limits for cpu and memory.
4. Use current API versions (apps/v1, batch/v1, networking.k8s.io/v1).

Output only valid YAML documents separated by "---". No prose, no markdown fences."""

variant = run_example_variant("generate-explicit-rules", {"GENERATE_SYSTEM_PROMPT": generate_system_v2})
'''),
md('''
## 6. Compare
'''),
code('''
runs = mlflow.search_runs(experiment_ids=[exp.experiment_id], filter_string="tags.lab = '1-example'",
                          order_by=["attributes.start_time DESC"])
cols = ["tags.mlflow.runName", "params.overridden_prompts",
        "metrics.raw_probes_rate", "metrics.raw_std_labels_rate", "metrics.raw_valid_yaml_rate"]
runs[[c for c in cols if c in runs.columns]].head(4)
'''),
md('''
**What to point out in the MLflow UI** (experiment **arbiter** → Runs → select the two `example-*` runs → **Compare**):
- the metric bars for `raw_probes_rate` and `raw_std_labels_rate`; expect the variant to be at or near 1.0,
- the **Artifacts** tab: `prompts/GENERATE_SYSTEM_PROMPT.txt` records exactly what was tried,
- the **Traces** tab: open a trace from each run and compare the `generate` span's output.

**Takeaways for the lab:** one change at a time, a measurable target, every attempt is a run. With 3 inputs the numbers are
noisy; the lab uses 4 records per variant, and Lab 4 evaluates the full 15-case dataset.
'''),
]
ex = {"cells": cells, "metadata": META, "nbformat": 4, "nbformat_minor": 5}
(LAB / "example").mkdir(exist_ok=True)
(LAB / "example" / "lab1_example.ipynb").write_text(json.dumps(ex, indent=1) + "\n")

# --- solution: add the answer to the open question after the question cell ---
p = LAB / "solution" / "lab1_solution.ipynb"
nb = json.loads(p.read_text())
marker = "**Answer (reference):**"
if not any(marker in "".join(c["source"]) for c in nb["cells"]):
    idx = next(i for i, c in enumerate(nb["cells"]) if c["cell_type"] == "markdown" and "**Question:** why does the `review` call" in "".join(c["source"]))
    nb["cells"].insert(idx + 1, md('''
**Answer (reference):** `review`'s user prompt contains the **complete manifests produced by `generate`** plus the
expected resource list, and it must output the corrected manifests again inside JSON. So it pays for the YAML twice:
once as input, once as output. In practice it is the largest call of the three (often 2-3x the `analyze` input).
Consequences: the review step dominates cost and latency per request, and for large applications (many resources) it is
the first call to approach the model's context window (`--max-model-len 32768` on the shared model). Ways to reduce it:
send only the documents that changed, ask `review` for a patch list instead of full manifests, or cap `generate`'s output.
'''))
    p.write_text(json.dumps(nb, indent=1) + "\n")
print("ok")
