"""Workshop environment bootstrap for lab notebooks, scripts and Jobs.

Usage (first cell of every notebook):

    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path.cwd().parents[0]))  # -> labs/
    from common import workshop_env
    env = workshop_env.load_env()

Every value follows docs/labs/conventions.md. Variables already set in the
environment are never overwritten, so a facilitator can override anything.
"""

from __future__ import annotations

import json
import os
import pathlib
import stat
from typing import Any

import requests

APPS_DOMAIN = "apps.ocp.paladinaura.com"
DEFAULT_MAAS_URL = f"https://maas.{APPS_DOMAIN}"
DEFAULT_MLFLOW_URI = f"https://rh-ai.{APPS_DOMAIN}/mlflow"
SHARED_MODEL_NAMESPACE = "workshop-models"
SHARED_MODEL = "qwen3-30b"

SA_DIR = pathlib.Path("/var/run/secrets/kubernetes.io/serviceaccount")
SA_TOKEN_PATH = SA_DIR / "token"
SA_NAMESPACE_PATH = SA_DIR / "namespace"
MAAS_KEY_PATH = pathlib.Path.home() / ".maas" / "api-key"


# --------------------------------------------------------------------------- #
# Basics
# --------------------------------------------------------------------------- #
def current_namespace() -> str:
    """The workbench / pod namespace (userN or team-N)."""
    if os.environ.get("WORKSHOP_NAMESPACE"):
        return os.environ["WORKSHOP_NAMESPACE"]
    if SA_NAMESPACE_PATH.exists():
        return SA_NAMESPACE_PATH.read_text().strip()
    return os.environ.get("MLFLOW_WORKSPACE", "user1")


def _read_maas_key() -> str | None:
    if MAAS_KEY_PATH.exists():
        key = MAAS_KEY_PATH.read_text().strip()
        return key or None
    return None


def _setdefault(name: str, value: str | None) -> None:
    if value is not None and not os.environ.get(name):
        os.environ[name] = value


_PUBLIC_MODEL_HOST = "https://maas-gateway-workshop-models.apps.ocp.paladinaura.com"
_INCLUSTER_MODEL_HOST = "http://workshop-gateway-data-science-gateway-class.workshop-models.svc.cluster.local"


def _prefer_incluster_model_url() -> None:
    """Inside the cluster, call the model gateway directly.

    The public route goes out through the internet-facing load balancer and the OpenShift router,
    which drop long-waiting requests (~70-80 s) -> APIConnectionError on long arbiter steps.
    The in-cluster service path has no such limit and MaaS auth still applies.
    """
    if not SA_TOKEN_PATH.exists():
        return  # laptop / outside the cluster: keep the public URL
    for var in ("OPENAI_API_BASE", "JUDGE_MODEL_URL"):
        val = os.environ.get(var, "")
        if val.startswith(_PUBLIC_MODEL_HOST):
            os.environ[var] = _INCLUSTER_MODEL_HOST + val[len(_PUBLIC_MODEL_HOST):]


def load_env(experiment: str | None = None, quiet: bool = False) -> dict[str, str]:
    """Fill in the workshop env vars (without overwriting existing ones).

    Returns a dict of the effective values (API keys masked) for display.
    """
    ns = current_namespace()
    maas_url = os.environ.get("MAAS_URL") or DEFAULT_MAAS_URL

    _setdefault("WORKSHOP_NAMESPACE", ns)
    _setdefault("MAAS_URL", maas_url)
    _setdefault(
        "OPENAI_API_BASE",
        f"https://maas-gateway-{SHARED_MODEL_NAMESPACE}.{APPS_DOMAIN}/{SHARED_MODEL_NAMESPACE}/{SHARED_MODEL}/v1"
    )
    _setdefault("MODEL_NAME", SHARED_MODEL)
    _setdefault("LLM_BACKEND", "openai")
    _setdefault("OPENAI_API_KEY", _read_maas_key())

    _setdefault("MLFLOW_TRACKING_URI", DEFAULT_MLFLOW_URI)
    _setdefault("MLFLOW_WORKSPACE", ns)
    apply_mlflow_auth()
    if experiment:
        os.environ["MLFLOW_EXPERIMENT_NAME"] = experiment
    _setdefault("MLFLOW_EXPERIMENT_NAME", "arbiter")

    # LLM-as-judge uses the same shared model through MaaS
    _setdefault("JUDGE_MODEL_URL", os.environ["OPENAI_API_BASE"])
    _setdefault("JUDGE_MODEL_NAME", os.environ["MODEL_NAME"])
    _setdefault("JUDGE_API_KEY", os.environ.get("OPENAI_API_KEY"))

    _setdefault("ARBITER_PROMPT_SOURCE", "registry")
    _setdefault("ARBITER_PROMPT_ALIAS", "production")
    _setdefault("ARBITER_PROMPT_CACHE_TTL", "30")
    _setdefault("ARBITER_MAX_TOKENS", "8192")
    _setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "2")   # default 10 saturates the shared GPU
    _setdefault("ARBITER_URL", f"http://arbiter.{ns}.svc:8000")

    shown = {
        k: os.environ.get(k, "")
        for k in [
            "WORKSHOP_NAMESPACE",
            "MAAS_URL",
            "OPENAI_API_BASE",
            "MODEL_NAME",
            "OPENAI_API_KEY",
            "MLFLOW_TRACKING_URI",
            "MLFLOW_WORKSPACE",
            "MLFLOW_TRACKING_AUTH",
            "MLFLOW_EXPERIMENT_NAME",
            "ARBITER_PROMPT_SOURCE",
            "ARBITER_PROMPT_ALIAS",
            "ARBITER_URL",
        ]
    }
    if shown.get("OPENAI_API_KEY"):
        shown["OPENAI_API_KEY"] = shown["OPENAI_API_KEY"][:10] + "…"
    else:
        shown["OPENAI_API_KEY"] = "<missing: run workshop_env.ensure_maas_key()>"
    if not quiet:
        width = max(len(k) for k in shown)
        for k, v in shown.items():
            print(f"{k.ljust(width)} = {v}")
    _prefer_incluster_model_url()
    return shown


# --------------------------------------------------------------------------- #
# MaaS
# --------------------------------------------------------------------------- #
def _tls_verify() -> bool | str:
    """Honour a custom CA bundle if the workbench has one mounted."""
    for var in ("REQUESTS_CA_BUNDLE", "SSL_CERT_FILE"):
        if os.environ.get(var):
            return os.environ[var]
    return True


def ensure_maas_key(force: bool = False, expires_in: str = "7d") -> str:
    """Return a MaaS API key, creating one through the maas-api if needed.

    Auth order: (1) the pod ServiceAccount token, (2) a pasted `oc whoami -t`
    token. The key is saved to ~/.maas/api-key (mode 0600) and exported as
    OPENAI_API_KEY / JUDGE_API_KEY.
    """
    if not force:
        existing = os.environ.get("OPENAI_API_KEY") or _read_maas_key()
        if existing:
            os.environ["OPENAI_API_KEY"] = existing
            os.environ.setdefault("JUDGE_API_KEY", existing)
            return existing

    ns = current_namespace()
    maas_url = os.environ.get("MAAS_URL", DEFAULT_MAAS_URL)
    url = f"{maas_url}/maas-api/v1/api-keys"
    body = {"name": f"{ns}-workbench", "expiresIn": expires_in}

    tokens: list[tuple[str, str]] = []
    if SA_TOKEN_PATH.exists():
        tokens.append(("serviceaccount", SA_TOKEN_PATH.read_text().strip()))

    last_error = ""
    for source, token in tokens:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            json=body,
            timeout=30,
            verify=_tls_verify(),
        )
        if resp.ok:
            return _save_key(resp.json(), source)
        last_error = f"{source}: HTTP {resp.status_code} {resp.text[:200]}"
        print(f"Key creation with the {source} token failed ({last_error}).")

    import getpass

    print(
        "Paste your OpenShift token. In the console: user menu → "
        "'Copy login command' → 'Display token', or run `oc whoami -t`."
    )
    token = getpass.getpass("OpenShift token: ").strip()
    resp = requests.post(
        url,
        headers={"Authorization": f"Bearer {token}"},
        json=body,
        timeout=30,
        verify=_tls_verify(),
    )
    if not resp.ok:
        raise RuntimeError(
            f"MaaS key creation failed: HTTP {resp.status_code} {resp.text[:300]}"
            f" (previous attempts: {last_error or 'none'})"
        )
    return _save_key(resp.json(), "pasted token")


def _save_key(payload: dict[str, Any], source: str) -> str:
    key = payload["key"]
    MAAS_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    MAAS_KEY_PATH.write_text(key + "\n")
    MAAS_KEY_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)
    os.environ["OPENAI_API_KEY"] = key
    os.environ["JUDGE_API_KEY"] = key
    print(
        f"Created MaaS key '{payload.get('name')}' (subscription: "
        f"{payload.get('subscription')}, expires {payload.get('expiresAt')}) "
        f"using the {source}. Saved to {MAAS_KEY_PATH}."
    )
    print(
        "To make it available to your arbiter Deployment (Lab 2), run in a terminal:\n"
        f"  oc create secret generic maas-api-key -n {current_namespace()} "
        f"--from-file=api-key={MAAS_KEY_PATH}"
    )
    return key


def openai_client():
    """OpenAI SDK client pointed at the shared model behind MaaS."""
    from openai import OpenAI

    return OpenAI(
        base_url=os.environ["OPENAI_API_BASE"],
        api_key=os.environ.get("OPENAI_API_KEY") or "missing-key",
    )


# --------------------------------------------------------------------------- #
# MLflow
# --------------------------------------------------------------------------- #
def _has_mlflow_auth_provider(name: str) -> bool:
    try:
        import importlib.metadata as md
        return any(e.name == name for e in md.entry_points(group="mlflow.request_auth_provider"))
    except Exception:
        return False


def apply_mlflow_auth() -> None:
    """Authenticate to the RHOAI MLflow with a bearer token.

    Always prefer an explicit MLFLOW_TRACKING_TOKEN, else the pod's ServiceAccount token. Any
    MLFLOW_TRACKING_AUTH provider is disabled: on 3.10 it doesn't exist, and on newer clients
    (e.g. the image's 3.14) the `kubernetes-namespaced` provider doesn't authenticate through the
    RHOAI 3.4 gateway, so requests hit the HTML login page ("Invalid JSON ... server-info").
    """
    if not os.environ.get("MLFLOW_TRACKING_TOKEN") and SA_TOKEN_PATH.exists():
        os.environ["MLFLOW_TRACKING_TOKEN"] = SA_TOKEN_PATH.read_text().strip()
    if os.environ.get("MLFLOW_TRACKING_TOKEN"):
        os.environ.pop("MLFLOW_TRACKING_AUTH", None)


_AUTH_HELP = (
    "MLflow rejected the request as not authenticated (the gateway answered with its login page). "
    "In your workbench this is automatic: run `git pull` and restart the kernel. Outside the cluster, "
    "set MLFLOW_TRACKING_TOKEN to your OpenShift token first: export MLFLOW_TRACKING_TOKEN=$(oc whoami -t)"
)


def setup_mlflow(experiment: str | None = None):
    """Point MLflow at the RHOAI instance, the namespace workspace and an experiment.

    Returns the mlflow Experiment object.
    """
    import mlflow

    apply_mlflow_auth()
    if experiment:
        os.environ["MLFLOW_EXPERIMENT_NAME"] = experiment
    mlflow.set_tracking_uri(os.environ["MLFLOW_TRACKING_URI"])
    workspace = os.environ.get("MLFLOW_WORKSPACE")
    if workspace and hasattr(mlflow, "set_workspace"):
        mlflow.set_workspace(workspace)
    try:
        return mlflow.set_experiment(os.environ.get("MLFLOW_EXPERIMENT_NAME", "arbiter"))
    except Exception as exc:
        if "Invalid JSON" in str(exc) or "server-info" in str(exc):
            raise RuntimeError(_AUTH_HELP) from exc
        raise


def mlflow_server_version() -> str | None:
    """Best-effort GET {tracking_uri}/version (served by the MLflow server)."""
    uri = os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_MLFLOW_URI).rstrip("/")
    headers = {}
    token = os.environ.get("MLFLOW_TRACKING_TOKEN")
    if not token and SA_TOKEN_PATH.exists():
        token = SA_TOKEN_PATH.read_text().strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        resp = requests.get(f"{uri}/version", headers=headers, timeout=15, verify=_tls_verify())
        if resp.ok:
            text = resp.text.strip()
            try:
                return str(json.loads(text))
            except ValueError:
                return text
    except requests.RequestException:
        pass
    return None


def mlflow_ui_link(experiment_id: str | None = None) -> str:
    """Link to the MLflow UI (optionally an experiment) for the current workspace."""
    base = os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_MLFLOW_URI).rstrip("/")
    ws = os.environ.get("MLFLOW_WORKSPACE", "")
    if experiment_id:
        return f"{base}/#/experiments/{experiment_id}?workspace={ws}"
    return f"{base}/#/experiments?workspace={ws}"
