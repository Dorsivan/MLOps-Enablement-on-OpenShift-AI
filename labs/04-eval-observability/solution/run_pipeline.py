#!/usr/bin/env python3
"""Submit the arbiter prompt-CI pipeline to this namespace's Data Science Pipelines server.

Run from the workbench terminal (or a notebook cell with `%run`):

    python solution/run_pipeline.py                      # compiles + submits the solution pipeline
    python solution/run_pipeline.py --package pipeline/arbiter_eval_pipeline.yaml
    python solution/run_pipeline.py --min-valid-yaml 0.9 --wait

The DSPA is named `dspa` and lives in your TEAM namespace ($PIPELINE_NAMESPACE, e.g. team-1),
created by the tenants chart. Runs log to YOUR MLflow workspace ($WORKSHOP_NAMESPACE).
Host resolution order: --host, $KFP_HOST, the DSPA Route (`ds-pipeline-dspa`), the
in-cluster Service. Token: $KFP_TOKEN, then the pod ServiceAccount token.
"""
import argparse
import os
import pathlib
import sys

import kfp

HERE = pathlib.Path(__file__).resolve().parent
SA_DIR = pathlib.Path("/var/run/secrets/kubernetes.io/serviceaccount")


def namespace() -> str:
    if os.environ.get("WORKSHOP_NAMESPACE"):
        return os.environ["WORKSHOP_NAMESPACE"]
    if (SA_DIR / "namespace").exists():
        return (SA_DIR / "namespace").read_text().strip()
    sys.exit("cannot determine namespace; set WORKSHOP_NAMESPACE")


def pipeline_namespace() -> str:
    """Team namespace that hosts the pipeline server (tenants chart sets PIPELINE_NAMESPACE)."""
    return os.environ.get("PIPELINE_NAMESPACE") or namespace()


def token() -> str:
    if os.environ.get("KFP_TOKEN"):
        return os.environ["KFP_TOKEN"]
    if (SA_DIR / "token").exists():
        return (SA_DIR / "token").read_text().strip()
    sys.exit("no token; set KFP_TOKEN=$(oc whoami -t)")


def resolve_host(ns: str, tok: str) -> str:
    if os.environ.get("KFP_HOST"):
        return os.environ["KFP_HOST"]
    # Look up the DSPA Route through the API server (needs `get routes` in ns).
    try:
        import requests

        api = "https://kubernetes.default.svc"
        ca = str(SA_DIR / "ca.crt") if (SA_DIR / "ca.crt").exists() else False
        r = requests.get(
            f"{api}/apis/route.openshift.io/v1/namespaces/{ns}/routes/ds-pipeline-dspa",
            headers={"Authorization": f"Bearer {tok}"}, verify=ca, timeout=10,
        )
        if r.ok:
            return "https://" + r.json()["spec"]["host"]
    except Exception as exc:  # noqa: BLE001
        print(f"route lookup failed ({exc}); falling back to the Service")
    return f"https://ds-pipeline-dspa.{ns}.svc.cluster.local:8443"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host")
    ap.add_argument("--package", help="compiled pipeline YAML (default: compile the solution)")
    ap.add_argument("--experiment", default="arbiter-prompt-ci")
    ap.add_argument("--min-valid-yaml", type=float, default=0.95)
    ap.add_argument("--no-regression-metric", default="k8s_manifest_quality/mean")
    ap.add_argument("--wait", action="store_true", help="block until the run finishes")
    args = ap.parse_args()

    user_ns, tok = namespace(), token()
    ns = pipeline_namespace()            # team pipeline server
    host = args.host or resolve_host(ns, tok)

    package = args.package
    if not package:
        sys.path.insert(0, str(HERE))
        from kfp import compiler
        from arbiter_eval_pipeline import arbiter_prompt_ci

        package = str(HERE / "arbiter_eval_pipeline.yaml")
        compiler.Compiler().compile(arbiter_prompt_ci, package_path=package)

    service_ca = "/var/run/secrets/kubernetes.io/serviceaccount/service-ca.crt"
    client = kfp.Client(
        host=host,
        existing_token=tok,
        ssl_ca_cert=service_ca if ".svc" in host and os.path.exists(service_ca) else None,
    )
    run = client.create_run_from_pipeline_package(
        package,
        arguments={
            "mlflow_workspace": user_ns,     # results land in the submitting user's MLflow workspace
            "min_valid_yaml": args.min_valid_yaml,
            "no_regression_metric": args.no_regression_metric,
        },
        experiment_name=args.experiment,
        run_name=f"arbiter-prompt-ci-{user_ns}",
        namespace=ns,
    )
    dashboard = os.environ.get("RHOAI_DASHBOARD", "https://rh-ai.apps.ocp.paladinaura.com")
    print(f"run id : {run.run_id}")
    print(f"KFP UI : {host}/#/runs/details/{run.run_id}")
    print(f"RHOAI  : {dashboard}/develop-train/pipelines/runs/{ns}/runs/{run.run_id}")
    if args.wait:
        result = client.wait_for_run_completion(run.run_id, timeout=3600)
        print(f"state  : {result.state}")
        sys.exit(0 if str(result.state).upper() == "SUCCEEDED" else 1)


if __name__ == "__main__":
    main()
