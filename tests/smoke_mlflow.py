#!/usr/bin/env python3
"""MLflow smoke test: version, experiment+run+artifact in a workspace, trace, prompt registry, isolation.
Self-cleaning (deletes what it creates). Usage: MLFLOW_WORKSPACE=user1 python tests/smoke_mlflow.py
Needs: pip install 'mlflow[kubernetes]>=3.10,<3.11'; token from `oc whoami -t` (MLFLOW_TRACKING_TOKEN)."""
import os, subprocess, sys, tempfile, uuid
import requests
URL = os.environ.get("MLFLOW_TRACKING_URI", "https://rh-ai.apps.ocp.paladinaura.com/mlflow")
WS = os.environ.get("MLFLOW_WORKSPACE", "user1")
OTHER = os.environ.get("OTHER_WORKSPACE", "user2")
tok = os.environ.get("MLFLOW_TRACKING_TOKEN") or subprocess.run(["oc", "whoami", "-t"], capture_output=True, text=True, timeout=20).stdout.strip()
if not tok:  # cert-based kubeconfig: use a workshop SA that has MLflow access in user1
    tok = subprocess.run(["oc", "create", "token", "default", "-n", "user1", "--duration=15m"], capture_output=True, text=True, timeout=20).stdout.strip()
os.environ.update(MLFLOW_TRACKING_URI=URL, MLFLOW_TRACKING_TOKEN=tok, MLFLOW_TRACKING_INSECURE_TLS="true")
P = F = 0
def ok(i, d):
    global P; P += 1; print(f"PASS  {i} {d}")
def bad(i, d):
    global F; F += 1; print(f"FAIL  {i} {d}")
r = requests.get(f"{URL}/version", headers={"Authorization": f"Bearer {tok}"}, verify=False, timeout=20)
(ok if r.status_code == 200 and r.text.startswith("3.10") else bad)("ML-01", f"server version {r.status_code} {r.text[:20]}")
import mlflow
from mlflow import MlflowClient
mlflow.set_tracking_uri(URL); mlflow.set_workspace(WS)
name = f"smoke-{uuid.uuid4().hex[:6]}"
exp_id = mlflow.create_experiment(name); c = MlflowClient()
try:
    with mlflow.start_run(experiment_id=exp_id) as run:
        mlflow.log_param("p", 1); mlflow.log_metric("m", 0.5)
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f: f.write("artifact"); fn = f.name
        mlflow.log_artifact(fn)
        @mlflow.trace(name="smoke_span")
        def f(x): return x + 1
        f(1)
    arts = [a.path for a in c.list_artifacts(run.info.run_id)]
    (ok if any(a.endswith(".txt") for a in arts) else bad)("ML-02", f"run + artifact via server (MinIO) in workspace {WS}: {arts}")
    try:
        mlflow.flush_trace_async_logging()
    except Exception:
        pass
    traces = mlflow.search_traces(experiment_ids=[exp_id])
    (ok if len(traces) >= 1 else bad)("ML-03", f"trace recorded ({len(traces)})")
    pn = f"smoke-prompt-{uuid.uuid4().hex[:6]}"
    pv = mlflow.genai.register_prompt(name=pn, template="Hello {{name}}")
    mlflow.genai.set_prompt_alias(pn, alias="production", version=pv.version)
    lp = mlflow.genai.load_prompt(f"prompts:/{pn}@production")
    (ok if lp.format(name="x") == "Hello x" else bad)("ML-04", "prompt registry register/alias/load")
    try: c.delete_prompt_version(pn, str(pv.version)); c.delete_prompt(pn)
    except Exception: pass
    mlflow.set_workspace(OTHER)
    seen = [e.name for e in c.search_experiments() if e.name == name]
    (ok if not seen else bad)("ML-05", f"isolation: experiment not visible from workspace {OTHER}")
finally:
    mlflow.set_workspace(WS)
    try: c.delete_experiment(exp_id)
    except Exception as e: print("cleanup:", e)
print(f"---- smoke_mlflow.py: PASS={P} FAIL={F}"); sys.exit(1 if F else 0)
