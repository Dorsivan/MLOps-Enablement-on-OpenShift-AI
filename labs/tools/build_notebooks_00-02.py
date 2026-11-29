"""Generate exercise + solution notebooks for labs 00-02 (nbformat 4)."""
import json, pathlib, sys

ROOT = pathlib.Path(sys.argv[1])  # repo/labs

def md(text): return ("md", text.strip("\n"), None)
def code(ex, sol=None): return ("code", ex.strip("\n"), None if sol is None else sol.strip("\n"))

def to_nb(cells, solution):
    out = []
    for kind, ex, sol in cells:
        src = sol if (solution and sol is not None) else ex
        lines = src.splitlines(keepends=True)
        if kind == "md":
            out.append({"cell_type": "markdown", "metadata": {}, "source": lines})
        else:
            out.append({"cell_type": "code", "execution_count": None, "metadata": {},
                        "outputs": [], "source": lines})
    return {"cells": out, "metadata": {
        "kernelspec": {"display_name": "Python 3.12", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"}},
        "nbformat": 4, "nbformat_minor": 5}

def write(cells, ex_path, sol_path):
    for path, sol in ((ex_path, False), (sol_path, True)):
        p = ROOT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        nb = to_nb(cells, sol)
        if sol:
            nb["cells"].insert(0, {"cell_type": "markdown", "metadata": {}, "source": [
                "> **Reference solution.** Same notebook as the exercise, with every `# TODO` filled in.\n"]})
        p.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")

def bootstrap(experiment, extra=""):
    return code(f'''
# Bootstrap: make labs/common importable and load the workshop environment
import os, sys, pathlib
LABS = pathlib.Path.cwd().resolve()
while LABS.name != "labs" and LABS != LABS.parent:
    LABS = LABS.parent
sys.path.insert(0, str(LABS))
{extra}from common import workshop_env
env = workshop_env.load_env(experiment="{experiment}")
''')

# ----------------------------------------------------------------------------
# Lab 0
# ----------------------------------------------------------------------------
lab0 = [
    md("""
# Lab 0: Environment check

Run every cell top to bottom. At the end, `check.py` must print **All checks passed**.

What this notebook checks:
1. The workshop environment variables are set (MaaS endpoint, model, MLflow).
2. You have a **MaaS API key** (self-service, created with your OpenShift identity).
3. The shared model answers through MaaS.
4. MLflow is reachable and your **workspace** (= your namespace) records a trace.
"""),
    bootstrap("workshop-setup"),
    md("""
## 1. Get a MaaS API key
`ensure_maas_key()` first tries the workbench's ServiceAccount token. If that's not allowed, it asks you to paste your
OpenShift token (console → your user name → **Copy login command** → **Display token**).
The key is stored in `~/.maas/api-key` and reused by every lab.
"""),
    code('''
key = workshop_env.ensure_maas_key()
print("key prefix:", key[:10] + "…")
'''),
    md("## 2. Call the shared model through MaaS"),
    code('''
client = workshop_env.openai_client()
print("models:", [m.id for m in client.models.list().data])

r = client.chat.completions.create(
    model=os.environ["MODEL_NAME"],
    messages=[{"role": "user", "content": "In one sentence, welcome an MLOps team to an OpenShift AI workshop."}],
    max_tokens=60,
)
print(r.choices[0].message.content)
print(r.usage)
'''),
    md("## 3. Connect to MLflow"),
    code('''
import mlflow
exp = workshop_env.setup_mlflow("workshop-setup")
print("MLflow server version:", workshop_env.mlflow_server_version())
print("workspace:", os.environ["MLFLOW_WORKSPACE"], "| experiment id:", exp.experiment_id)
print("UI:", workshop_env.mlflow_ui_link(exp.experiment_id))
'''),
    md("""
## 4. Record a trace
`mlflow.openai.autolog()` traces every OpenAI SDK call. `@mlflow.trace` adds your own spans around it.
"""),
    code('''
mlflow.openai.autolog()

@mlflow.trace(name="setup_check", span_type="CHAIN")
def hello(name: str) -> str:
    r = client.chat.completions.create(
        model=os.environ["MODEL_NAME"],
        messages=[{"role": "user", "content": f"Say hi to {name} in five words."}],
        max_tokens=20,
    )
    return r.choices[0].message.content

print(hello(os.environ["MLFLOW_WORKSPACE"]))
trace_id = mlflow.get_last_active_trace_id()
trace = mlflow.get_trace(trace_id)
print("trace:", trace_id, "| spans:", [s.name for s in trace.data.spans])
'''),
    md("Open the MLflow UI link above → experiment **workshop-setup** → **Traces** tab. You should see `setup_check` with a nested `Completions` span."),
    md("## 5. Run the check"),
    code('!python {LABS}/00-setup/check.py'),
]
write(lab0, "00-setup/check_env.ipynb", "00-setup/solution/check_env.ipynb")

# ----------------------------------------------------------------------------
# Lab 1 prompt texts (solution)
# ----------------------------------------------------------------------------
ANALYZE_V2 = '''You are a Kubernetes architecture expert. You analyze an application description and decide which Kubernetes resources are required to deploy it.

Rules:
- Respond with ONE JSON object and nothing else: no markdown, no code fences, no comments.
- Use exactly these keys: "app_name", "app_type", "resources", "reasoning".
- "app_name": kebab-case, at most 40 characters.
- "app_type": exactly one of "web-app", "api-service", "worker", "cronjob", "stateful-service".
- "resources": a JSON array of Kubernetes kinds, chosen from "Deployment", "StatefulSet", "CronJob", "Service", "Ingress", "ConfigMap", "Secret", "PersistentVolumeClaim", "HorizontalPodAutoscaler", "ServiceAccount", "NetworkPolicy".
- Workers without an HTTP endpoint get no Service. Scheduled work uses a CronJob, not a Deployment. Databases and other stateful components use a StatefulSet.
- "reasoning": one or two sentences.

Example of the expected format:
{"app_name": "orders-api", "app_type": "api-service", "resources": ["Deployment", "Service", "ConfigMap", "Secret"], "reasoning": "Stateless HTTP API with configuration and database credentials."}'''

REVIEW_V2 = '''You are a strict Kubernetes security and best-practices auditor. You review manifests, fix every issue directly, and report what you changed.

Mandatory for every container of every Deployment, StatefulSet, Job and CronJob:
1. securityContext with runAsNonRoot: true, allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities.drop: ["ALL"] and seccompProfile.type: RuntimeDefault.
2. resources.requests AND resources.limits for both cpu and memory.
3. livenessProbe and readinessProbe for long-running containers (not for Jobs or CronJobs).
4. Labels app.kubernetes.io/name and app.kubernetes.io/component on every resource.
5. No privileged containers, no hostPath volumes, no hostNetwork.
6. Secrets are referenced with secretKeyRef or envFrom, never inlined as plain env values.

Respond with ONE JSON object and nothing else (no markdown fences) with the keys "issues", "corrections_applied", "security_notes" and "final_manifests". "final_manifests" is a single string with all corrected YAML documents separated by "---".'''

(ROOT / "02-prompt-management/solution").mkdir(parents=True, exist_ok=True)
(ROOT / "02-prompt-management/solution/sample_best_prompts.json").write_text(json.dumps(
    {"arbiter-analyze-system": ANALYZE_V2, "arbiter-review-system": REVIEW_V2}, indent=2) + "\n")

def triple(s):  # embed a prompt as a python triple-quoted string
    return 'r"""' + s + '"""'

lab1 = [
    md("""
# Lab 1: Prompt crafting and iteration (~45 min)

**Goal:** improve arbiter's prompts in a measurable way. Every variant you try becomes an **MLflow run**,
with its parameters, the prompt text and quick quality scores. Every arbiter request is a **trace**.

arbiter turns a natural-language app description into Kubernetes manifests in 3 LLM calls:
**analyze** (JSON resource plan) → **generate** (YAML) → **review** (JSON audit plus corrected YAML).

In this lab the prompts come from code (`ARBITER_PROMPT_SOURCE=code`). In Lab 2 you move them into the MLflow Prompt Registry.
"""),
    bootstrap("arbiter"),
    code('''
import mlflow
import pandas as pd
from common import prompt_lab
from common.prompt_lab import run_variant, show_prompt, token_usage_table

os.environ["ARBITER_PROMPT_SOURCE"] = "code"   # Lab 1 iterates on the prompts in code
exp = workshop_env.setup_mlflow("arbiter")
mlflow.openai.autolog()                        # trace every LLM call
print("MLflow UI:", workshop_env.mlflow_ui_link(exp.experiment_id))
'''),
    md("## Step 1: Run arbiter once (in this notebook process)"),
    code('''
from app.models import GenerateRequest
from app.pipeline import run_pipeline

resp = run_pipeline(GenerateRequest(
    description="A Python Flask web app with PostgreSQL and Redis",
    namespace="lab1",
))
print("plan:", resp.resource_plan.app_type, resp.resource_plan.resources)
print("review issues:", resp.review.issues[:3])
print(resp.final_manifests[:1200])
print("\\ntrace id:", resp.trace_id)
'''),
    md("""
## Step 2: Read the trace
Each request produces `k8s_manifest_pipeline` → `analyze` / `generate` / `review`, and each of those has an autologged
`Completions` span with the exact messages and the **token usage**. Open the trace in the MLflow UI (experiment **arbiter** → **Traces**) and compare it with the table below.
"""),
    code('''
trace = mlflow.get_trace(resp.trace_id)
usage = pd.DataFrame(token_usage_table(trace))
usage
'''),
    code('''
# TODO: show only the LLM calls (rows with input_tokens), sorted by input_tokens (descending),
#       and print the total tokens one arbiter request costs.
''', '''
llm_calls = usage.dropna(subset=["input_tokens"]).sort_values("input_tokens", ascending=False)
display(llm_calls)
print("total tokens for one request:", int(llm_calls["total_tokens"].sum()))
'''),
    md("""
**Question:** why does the `review` call have the largest input? (Hint: what does its user prompt contain?)
What does that mean for the context window and the cost per request?
"""),
    md("""
## Step 3: Baseline
`run_variant(name, overrides=..., temp=...)` opens an MLflow run tagged `lab=1`. It logs the parameters and prompt texts,
optionally measures how often `analyze` returns valid JSON (`check_json=True`), and scores 4 test cases with
three quick code scorers: `is_valid_yaml`, `has_resource_limits` and `has_security_context`.
"""),
    code('baseline = run_variant("baseline", check_json=True)'),
    md("""
## Step 4a: Make `analyze` return valid JSON reliably
A good **system prompt** holds the role, the rules and the output format. The **user prompt** holds the request data.
Templates use MLflow's `{{variable}}` syntax. The system prompts have no variables.
"""),
    code('''
show_prompt("ANALYZE_SYSTEM_PROMPT")
show_prompt("ANALYZE_USER_TEMPLATE");
'''),
    code('''
# TODO: write a stricter system prompt for `analyze`.
# Ideas: give the exact JSON keys, forbid prose and markdown fences, list the allowed app_type values,
# add rules (workers without HTTP get no Service, scheduled work is a CronJob), and add one short example.
analyze_system_v2 = """
"""

analyze_run = run_variant(
    "analyze-strict-json",
    overrides={"ANALYZE_SYSTEM_PROMPT": analyze_system_v2},
    check_json=True,
)
''', f'''
analyze_system_v2 = {triple(ANALYZE_V2)}

analyze_run = run_variant(
    "analyze-strict-json",
    overrides={{"ANALYZE_SYSTEM_PROMPT": analyze_system_v2}},
    check_json=True,
)
'''),
    md("## Step 4b: Tighten the `review` step's security rules"),
    code('show_prompt("REVIEW_SYSTEM_PROMPT");'),
    code('''
# TODO: write a review system prompt that *requires* the security settings the scorers check
#       (securityContext incl. runAsNonRoot + drop ALL, requests AND limits) and keeps the JSON output contract
#       (keys: issues, corrections_applied, security_notes, final_manifests).
review_system_v2 = """
"""

review_run = run_variant("review-hardened", overrides={"REVIEW_SYSTEM_PROMPT": review_system_v2})
''', f'''
review_system_v2 = {triple(REVIEW_V2)}

review_run = run_variant("review-hardened", overrides={{"REVIEW_SYSTEM_PROMPT": review_system_v2}})
'''),
    md("## Step 4c: Temperature\narbiter defaults to `0.2`. What happens to JSON validity and scores at the extremes?"),
    code('''
# TODO: run the baseline prompts at temperature 0.0 and at 0.9 (use temp=..., check_json=True)
''', '''
t_low = run_variant("temp-0.0", temp=0.0, check_json=True)
t_high = run_variant("temp-0.9", temp=0.9, check_json=True)
'''),
    md("""
## Step 5: Compare
In the MLflow UI: experiment **arbiter** → **Runs**, then select your Lab 1 runs → **Compare**. Look at the scorer metrics
(`…/mean`), `analyze_json_valid_rate` and the logged prompt artifacts (`prompts/…`). Each evaluation row links to its trace.
"""),
    code('prompt_lab.compare_runs()'),
    code('''
# TODO: run your best analyze + review prompts together as "best-combined",
#       then save them for Lab 2 with prompt_lab.save_best({...constant name: text...})
''', '''
best = {"ANALYZE_SYSTEM_PROMPT": analyze_system_v2, "REVIEW_SYSTEM_PROMPT": review_system_v2}
run_variant("best-combined", overrides=best, temp=0.2, check_json=True)
prompt_lab.save_best(best)
'''),
    md("## Check"),
    code('!python {LABS}/01-prompt-engineering/check.py'),
]
write(lab1, "01-prompt-engineering/lab1.ipynb", "01-prompt-engineering/solution/lab1_solution.ipynb")

# ----------------------------------------------------------------------------
# Lab 2
# ----------------------------------------------------------------------------
lab2 = [
    md("""
# Lab 2: Integrated prompt management (~45 min)

**Goal:** move arbiter's prompts out of the code and into the **MLflow Prompt Registry** of your workspace:
- versions with commit messages,
- aliases `staging` and `production`,
- a deployed arbiter that serves `prompts:/…@production`,
- promotion and rollback by **moving an alias**, with no redeploy,
- traces that record which prompt version produced each answer.
"""),
    bootstrap("arbiter", extra='sys.path.insert(0, str(LABS / "02-prompt-management"))\n'),
    code('''
import time
import mlflow
import requests
from common import prompt_lab
from common.prompt_lab import PROMPT_CONSTANTS

os.environ["ARBITER_PROMPT_SOURCE"] = "registry"
os.environ["ARBITER_PROMPT_ALIAS"] = "production"
exp = workshop_env.setup_mlflow("arbiter")
mlflow.openai.autolog()
print("MLflow UI:", workshop_env.mlflow_ui_link(exp.experiment_id))
'''),
    md("""
## Step 1: Register the 6 prompts
`register_prompts.py` (in this folder) reads arbiter's code templates and registers
`arbiter-{analyze,generate,review}-{system,user}`. It creates a version only when the text changed, then points aliases at it.
"""),
    code('''
from register_prompts import register_all

# TODO: register all 6 prompts with the commit message "Initial import from app/prompts.py"
#       and point both aliases ("staging", "production") at the new versions
versions = ...
versions
''', '''
from register_prompts import register_all

versions = register_all("Initial import from app/prompts.py", aliases=("staging", "production"))
versions
'''),
    code('''
for name in PROMPT_CONSTANTS:
    pv = mlflow.genai.load_prompt(f"prompts:/{name}@production")
    print(f"{name:<26} production -> v{pv.version}")

p = mlflow.genai.load_prompt("prompts:/arbiter-review-system@production")
print("\\n", p.template[:400], "…")
'''),
    md("In the MLflow UI open **Prompts**: each prompt shows its versions, commit messages, tags and aliases."),
    md("""
## Step 2: A new version from your Lab 1 winner
`prompt_lab.load_best()` reads the prompts you saved at the end of Lab 1. If you skipped that step, the sample
winner from `solution/sample_best_prompts.json` is used instead.
"""),
    code('''
import json
best = prompt_lab.load_best() or json.loads((LABS / "02-prompt-management/solution/sample_best_prompts.json").read_text())
print("Lab 1 winners:", list(best))
new_template = best.get("arbiter-review-system", next(iter(best.values())))
'''),
    code('''
# TODO: register a new version of "arbiter-review-system" with new_template
#       (commit message + tags={"source": "lab1"}), then point ONLY the "staging" alias at it.
new_version = ...
''', '''
new_versions = {}
for name, template in best.items():
    pv = mlflow.genai.register_prompt(
        name=name,
        template=template,
        commit_message="Lab 1 winner",
        tags={"source": "lab1", "author": os.environ["MLFLOW_WORKSPACE"]},
    )
    mlflow.genai.set_prompt_alias(name, alias="staging", version=pv.version)
    new_versions[name] = int(pv.version)
new_version = new_versions.get("arbiter-review-system")
new_versions
'''),
    md("""
## Step 3: Try `staging` in-process before touching production
`ARBITER_PROMPT_ALIAS=staging` makes arbiter resolve `prompts:/…@staging`. The trace tags record the alias and the version of each prompt.
"""),
    code('''
from app import prompt_store
from app.models import GenerateRequest
from app.pipeline import run_pipeline

os.environ["ARBITER_PROMPT_ALIAS"] = "staging"
prompt_store.clear_cache()
resp = run_pipeline(GenerateRequest(description="A Go gRPC service with MongoDB and Prometheus metrics", namespace="lab2"))
tags = mlflow.get_trace(resp.trace_id).info.tags
print({k: v for k, v in tags.items() if k.startswith("arbiter.")})

os.environ["ARBITER_PROMPT_ALIAS"] = "production"   # back to production for the rest of the lab
prompt_store.clear_cache()
'''),
    md("""
## Step 4: Deploy arbiter in your namespace
Open a **terminal** in the workbench (File → New → Terminal) and run:

```bash
cd ~/MLOps-Enablement-on-OpenShift-AI-/labs/02-prompt-management/arbiter-deploy   # adjust to where you cloned the repo
NS=$(oc project -q)
sed -i "s/^namespace: .*/namespace: ${NS}/" kustomization.yaml
oc create secret generic maas-api-key -n ${NS} --from-file=api-key=$HOME/.maas/api-key   # skip if it exists
oc apply -k .
oc rollout status deploy/arbiter -n ${NS}
```

The deployment reads its prompts from **your** registry (`MLFLOW_WORKSPACE` = pod namespace) with alias `production`
and caches them for 30 s (`ARBITER_PROMPT_CACHE_TTL`).
"""),
    code('''
ARBITER = os.environ["ARBITER_URL"].rstrip("/")
print(requests.get(f"{ARBITER}/health", timeout=10).json())

def served(name="arbiter-review-system"):
    return requests.get(f"{ARBITER}/prompts", timeout=30).json()[name]

print("arbiter serves:", served())
'''),
    code('''
def generate(description="A static website served by nginx with TLS termination"):
    r = requests.post(f"{ARBITER}/generate", json={"description": description, "namespace": "lab2"}, timeout=300)
    r.raise_for_status()
    body = r.json()
    tags = mlflow.get_trace(body["trace_id"]).info.tags if body.get("trace_id") else {}
    print("trace:", body.get("trace_id"))
    print({k: v for k, v in tags.items() if k.startswith("arbiter.prompt")})
    return body

_ = generate()
'''),
    md("""
## Step 5: Promote by moving the alias (no redeploy)
"""),
    code('''
# TODO: point "production" of arbiter-review-system at your new version (mlflow.genai.set_prompt_alias),
#       wait for the cache TTL, check served(), then send a new request with generate().
''', '''
mlflow.genai.set_prompt_alias("arbiter-review-system", alias="production", version=new_version)
for name, v in new_versions.items():
    mlflow.genai.set_prompt_alias(name, alias="production", version=v)
time.sleep(35)                       # ARBITER_PROMPT_CACHE_TTL = 30s
print("arbiter serves:", served())
_ = generate()
'''),
    md("In the MLflow UI compare the last two traces: the `arbiter.prompt.arbiter-review-system` tag changed, and the `review` span's system message is the new text."),
    md("## Step 6: Roll back, then roll forward again"),
    code('''
# TODO: roll production back to v1 (or use: !python {LABS}/02-prompt-management/solution/promote.py --prompt arbiter-review-system --alias production --version 1)
#       verify with served(), then promote your new version again (the check expects production > v1).
''', '''
!python {LABS}/02-prompt-management/solution/promote.py --prompt arbiter-review-system --alias production --version 1
time.sleep(35)
print("after rollback:", served())

!python {LABS}/02-prompt-management/solution/promote.py --prompt arbiter-review-system --alias production --version {new_version}
time.sleep(35)
print("after re-promotion:", served())
_ = generate()
'''),
    md("## Check"),
    code('!python {LABS}/02-prompt-management/check.py'),
]
write(lab2, "02-prompt-management/lab2.ipynb", "02-prompt-management/solution/lab2_solution.ipynb")
print("notebooks written")
