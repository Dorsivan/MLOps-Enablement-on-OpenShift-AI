#!/usr/bin/env python3
"""Lab 0 check: environment, MaaS key, model call, MLflow workspace and a test trace."""

import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # labs/

from common import workshop_env  # noqa: E402
from common.checks import Checker, get_experiment, recent_traces  # noqa: E402

EXPERIMENT = "workshop-setup"

c = Checker("Lab 0: environment check")
workshop_env.load_env(experiment=EXPERIMENT, quiet=True)

for var in ("MAAS_URL", "OPENAI_API_BASE", "MODEL_NAME", "MLFLOW_TRACKING_URI", "MLFLOW_WORKSPACE"):
    c.expect(os.environ.get(var), f"{var} is set ({os.environ.get(var, '')})")

has_key = c.expect(
    os.environ.get("OPENAI_API_KEY"),
    "MaaS API key is available",
    "run `workshop_env.ensure_maas_key()` in check_env.ipynb",
)

if has_key:
    try:
        client = workshop_env.openai_client()
        models = [m.id for m in client.models.list().data]
        c.expect(os.environ["MODEL_NAME"] in models, f"model list via MaaS: {models}")
        r = client.chat.completions.create(
            model=os.environ["MODEL_NAME"],
            messages=[{"role": "user", "content": "Reply with the single word: ready"}],
            max_tokens=10,
        )
        c.ok(f"chat completion works: {r.choices[0].message.content!r} ({r.usage.total_tokens} tokens)")
    except Exception as exc:  # noqa: BLE001
        c.fail(f"MaaS call failed: {exc}", "check the key, the subscription and OPENAI_API_BASE")

try:
    workshop_env.setup_mlflow(EXPERIMENT)
    version = workshop_env.mlflow_server_version()
    c.ok(f"MLflow reachable (server version: {version or 'unknown'})")
    exp = get_experiment(EXPERIMENT)
    if c.expect(exp is not None, f"experiment '{EXPERIMENT}' exists in workspace {os.environ['MLFLOW_WORKSPACE']}"):
        traces = recent_traces(exp.experiment_id, max_results=10)
        c.expect(len(traces) > 0, f"{len(traces)} trace(s) found", "run the tracing cell in check_env.ipynb")
except Exception as exc:  # noqa: BLE001
    c.fail(f"MLflow check failed: {exc}", "is MLFLOW_TRACKING_AUTH / RoleBinding mlflow-operator-mlflow-integration set up?")

c.done()
