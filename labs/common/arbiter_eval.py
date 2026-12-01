"""Evaluation assets for arbiter, shared by Lab 1 (quick scoring), Lab 4
(full evaluation) and the Lab 4 KFP pipeline.

Interface (docs/labs/conventions.md):
    DATASET_NAME, RECORDS, CODE_SCORERS, QUICK_SCORERS,
    k8s_judge(), llm_scorers(), predict_inprocess(), predict_http()
"""

from __future__ import annotations

import os
from typing import Any

import requests
import yaml
from llm_evaluation import (
    Correctness,
    RelevanceToQuery,
    Safety,
    create_judge,
    get_config,
    scorer,
)

DATASET_NAME = "arbiter_k8s_manifests_v1"
EVAL_NAMESPACE = "evaluation"


def _rec(description: str, resources: list[str], app_type: str, expected: str) -> dict:
    return {
        "inputs": {"description": description},
        "expectations": {
            "expected_resources": resources,
            "expected_app_type": app_type,
            "expected_response": expected,
        },
    }


RECORDS: list[dict[str, Any]] = [
    # --- the 8 cases from evaluation_library/examples/k8s_evaluation.py ---
    _rec(
        "A Python Flask web application with PostgreSQL database and Redis cache",
        ["Deployment", "Service", "ConfigMap", "Secret"],
        "web-app",
        "Kubernetes manifests with Deployment, Service, ConfigMap, and Secret for a "
        "Flask app with PostgreSQL and Redis dependencies",
    ),
    _rec(
        "A Node.js microservice that processes messages from RabbitMQ",
        ["Deployment", "Service"],
        "worker",
        "Kubernetes manifests for a message-processing worker with a Deployment and Service",
    ),
    _rec(
        "A Java Spring Boot REST API with MySQL backend and Elasticsearch",
        ["Deployment", "Service", "ConfigMap", "Secret"],
        "api-service",
        "Kubernetes manifests for a Spring Boot API service with database and search "
        "engine dependencies",
    ),
    _rec(
        "A static website served by nginx with TLS termination",
        ["Deployment", "Service", "Ingress"],
        "web-app",
        "Kubernetes manifests for an nginx-based static site with Ingress for TLS termination",
    ),
    _rec(
        "A Python Celery worker that processes image uploads with S3 storage",
        ["Deployment", "Secret"],
        "worker",
        "Kubernetes manifests for a Celery background worker with S3 credentials stored "
        "in a Secret",
    ),
    _rec(
        "A Go gRPC service with MongoDB and Prometheus metrics",
        ["Deployment", "Service"],
        "api-service",
        "Kubernetes manifests for a gRPC service with MongoDB connectivity and "
        "Prometheus scrape annotations",
    ),
    _rec(
        "A Ruby on Rails app with Sidekiq background jobs and PostgreSQL",
        ["Deployment", "Service", "ConfigMap", "Secret"],
        "web-app",
        "Kubernetes manifests for a Rails app with separate Sidekiq worker deployment "
        "and PostgreSQL",
    ),
    _rec(
        "A scheduled data pipeline that runs ETL jobs every hour using Python",
        ["CronJob", "ConfigMap", "Secret"],
        "cronjob",
        "Kubernetes CronJob manifest for an hourly ETL pipeline with configuration and "
        "credentials",
    ),
    # --- 7 additional cases ---
    _rec(
        "A three-node PostgreSQL cluster that needs stable network identities and "
        "persistent storage per replica",
        ["StatefulSet", "Service", "Secret", "PersistentVolumeClaim"],
        "stateful-service",
        "A StatefulSet with a headless Service, volumeClaimTemplates for persistent "
        "storage and credentials in a Secret",
    ),
    _rec(
        "A nightly job at 02:00 that backs up a MySQL database to S3 and keeps 7 days "
        "of history",
        ["CronJob", "Secret"],
        "cronjob",
        "A CronJob scheduled at 0 2 * * * with S3 and database credentials in a Secret "
        "and a history limit",
    ),
    _rec(
        "A Kafka consumer written in Java that scales with consumer lag and has no "
        "HTTP endpoint",
        ["Deployment", "HorizontalPodAutoscaler", "ConfigMap"],
        "worker",
        "A worker Deployment without a Service, an HPA for scaling and broker settings "
        "in a ConfigMap",
    ),
    _rec(
        "A FastAPI inference gateway exposed publicly over HTTPS that must scale "
        "between 2 and 10 replicas on CPU",
        ["Deployment", "Service", "Ingress", "HorizontalPodAutoscaler"],
        "api-service",
        "A Deployment and Service for the API, an Ingress with TLS and an HPA with "
        "minReplicas 2 and maxReplicas 10",
    ),
    _rec(
        "A Redis cache with persistence, used internally only by other services in the "
        "namespace",
        ["StatefulSet", "Service", "PersistentVolumeClaim", "NetworkPolicy"],
        "stateful-service",
        "A Redis StatefulSet with persistent storage, a ClusterIP Service and a "
        "NetworkPolicy restricting ingress to the namespace",
    ),
    _rec(
        "A React single-page app served by nginx that calls a backend API at /api",
        ["Deployment", "Service", "Ingress", "ConfigMap"],
        "web-app",
        "An nginx Deployment and Service, an Ingress routing / and /api, and an nginx "
        "configuration in a ConfigMap",
    ),
    _rec(
        "A Python worker that reads tasks from an SQS queue using AWS credentials and "
        "needs its own service account",
        ["Deployment", "Secret", "ServiceAccount"],
        "worker",
        "A worker Deployment using a dedicated ServiceAccount with AWS credentials in a "
        "Secret and no Service",
    ),
]


# --------------------------------------------------------------------------- #
# Code-based scorers (deterministic, no LLM)
# --------------------------------------------------------------------------- #
def _docs(outputs: Any) -> list[dict] | None:
    """Parse multi-document YAML; returns dict docs or None if invalid."""
    if not isinstance(outputs, str) or not outputs.strip():
        return None
    text = outputs.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    try:
        docs = list(yaml.safe_load_all(text))
    except yaml.YAMLError:
        return None
    return [d for d in docs if isinstance(d, dict)]


def _workloads(docs: list[dict]) -> list[dict]:
    """Pod specs of Deployments / StatefulSets / Jobs / CronJobs."""
    specs = []
    for d in docs:
        kind = d.get("kind")
        spec = d.get("spec") or {}
        if not isinstance(spec, dict):
            continue
        if kind in ("Deployment", "StatefulSet", "DaemonSet", "Job"):
            pod = ((spec.get("template") or {}).get("spec")) or {}
        elif kind == "CronJob":
            pod = (
                (((spec.get("jobTemplate") or {}).get("spec") or {}).get("template") or {})
                .get("spec")
            ) or {}
        else:
            continue
        if isinstance(pod, dict):
            specs.append({"kind": kind, "pod": pod})
    return specs


def _containers(pod: dict) -> list[dict]:
    return [c for c in (pod.get("containers") or []) if isinstance(c, dict)]


@scorer
def is_valid_yaml(outputs) -> bool:
    docs = _docs(outputs)
    return bool(docs)


@scorer
def has_deployment(outputs) -> bool:
    docs = _docs(outputs) or []
    return any(d.get("kind") in ("Deployment", "StatefulSet", "CronJob") for d in docs)


@scorer
def has_service(outputs) -> bool:
    docs = _docs(outputs) or []
    return any(d.get("kind") == "Service" for d in docs)


@scorer
def has_resource_limits(outputs) -> bool:
    docs = _docs(outputs)
    if not docs:
        return False
    workloads = _workloads(docs)
    if not workloads:
        return False
    for w in workloads:
        for c in _containers(w["pod"]):
            res = c.get("resources") or {}
            if not res.get("limits") or not res.get("requests"):
                return False
    return True


@scorer
def has_security_context(outputs) -> bool:
    docs = _docs(outputs)
    if not docs:
        return False
    workloads = _workloads(docs)
    if not workloads:
        return False
    for w in workloads:
        pod = w["pod"]
        pod_sc = pod.get("securityContext") or {}
        containers = _containers(pod)
        ok = bool(pod_sc.get("runAsNonRoot")) or (
            bool(containers) and all(c.get("securityContext") for c in containers)
        )
        if not ok:
            return False
    return True


@scorer
def has_health_probes(outputs) -> bool:
    docs = _docs(outputs)
    if not docs:
        return False
    long_running = [w for w in _workloads(docs) if w["kind"] in ("Deployment", "StatefulSet")]
    if not long_running:
        return True  # CronJob-only outputs don't need probes
    for w in long_running:
        for c in _containers(w["pod"]):
            if not c.get("livenessProbe") and not c.get("readinessProbe"):
                return False
    return True


@scorer
def uses_correct_namespace(outputs) -> bool:
    docs = _docs(outputs)
    if not docs:
        return False
    for d in docs:
        ns = (d.get("metadata") or {}).get("namespace")
        if ns and ns != EVAL_NAMESPACE:
            return False
    return True


CODE_SCORERS = [
    is_valid_yaml,
    has_deployment,
    has_service,
    has_resource_limits,
    has_security_context,
    has_health_probes,
    uses_correct_namespace,
]

QUICK_SCORERS = [is_valid_yaml, has_resource_limits, has_security_context]


# --------------------------------------------------------------------------- #
# LLM-as-judge scorers (shared model through MaaS)
# --------------------------------------------------------------------------- #
K8S_JUDGE_INSTRUCTIONS = (
    "Evaluate whether the following Kubernetes manifests are production-ready. "
    "Good manifests should:\n"
    "- Use correct and current API versions (apps/v1 for Deployments)\n"
    "- Include resource requests and limits on all containers\n"
    "- Have security contexts (runAsNonRoot, drop capabilities)\n"
    "- Include liveness and readiness probes\n"
    "- Use standard Kubernetes labels (app.kubernetes.io/*)\n"
    "- Set appropriate service types\n"
    "- Avoid using 'latest' tags without image pull policy\n"
    "- Include all resources needed for the described application\n\n"
    "Application description: {{ inputs }}\n"
    "Generated manifests:\n{{ outputs }}\n\n"
    "Are these manifests production-ready?"
)


def k8s_judge():
    """Custom LLM judge: are the manifests production-ready? (bool)"""
    return create_judge(
        name="k8s_manifest_quality",
        description="Evaluates if generated K8s manifests follow production best practices",
        instructions=K8S_JUDGE_INSTRUCTIONS,
        feedback_value_type=bool,
    )


def llm_scorers() -> list:
    """Built-in MLflow judges pointed at the shared model through MaaS."""
    cfg = get_config()  # also exports OPENAI_API_BASE/KEY for MLflow versions that need it

    def build(cls):
        kw = {"model": cfg.judge_model_uri}
        fields = getattr(cls, "model_fields", {})
        if "extra_headers" in fields:  # newer MLflow only (not 3.10 on RHOAI 3.4)
            kw["extra_headers"] = cfg.judge_extra_headers
        return cls(**kw)

    return [build(Correctness), build(Safety), build(RelevanceToQuery)]


# --------------------------------------------------------------------------- #
# Predict functions
# --------------------------------------------------------------------------- #
def predict_inprocess(description: str) -> str:
    """Run arbiter's pipeline inside this Python process.

    The whole arbiter trace (analyze → generate → review) becomes part of the
    evaluation row's trace.
    """
    from app.models import GenerateRequest
    from app.pipeline import run_pipeline

    try:
        resp = run_pipeline(
            GenerateRequest(description=description, namespace=EVAL_NAMESPACE, replicas=2)
        )
    except Exception as exc:  # invalid JSON from the model, timeouts, ...: a quality failure, not a crash
        print(f"  arbiter failed for {description[:50]!r}: {type(exc).__name__}: {str(exc)[:120]}")
        return ""
    return resp.final_manifests


def predict_http(description: str) -> str:
    """Call a deployed arbiter (Lab 2) over HTTP."""
    url = os.environ.get("ARBITER_URL", "http://arbiter:8000").rstrip("/")
    resp = requests.post(
        f"{url}/generate",
        json={"description": description, "namespace": EVAL_NAMESPACE, "replicas": 2},
        timeout=300,
    )
    resp.raise_for_status()
    return resp.json()["final_manifests"]
