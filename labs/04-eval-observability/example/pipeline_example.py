"""Lab 4 example (facilitator demo): the smallest useful eval pipeline.

    evaluate (3 records, 2 code scorers) ──> gate (is_valid_yaml/mean >= threshold)

Runs on your TEAM pipeline server ($PIPELINE_NAMESPACE) and logs to YOUR MLflow workspace
(`mlflow_workspace` parameter). Uses the `lab-runtime` image (arbiter + llm_evaluation +
labs/common baked in) and the Secret `maas-api-key` in the team namespace.

    python example/pipeline_example.py                       # compiles example/pipeline_example.yaml
    python solution/run_pipeline.py --package example/pipeline_example.yaml

(run_pipeline.py passes mlflow_workspace=$WORKSHOP_NAMESPACE; extra arguments of the full pipeline
are ignored here, see `arguments` below.)
"""
import pathlib

from kfp import compiler, dsl, kubernetes

LAB_RUNTIME_IMAGE = "image-registry.openshift-image-registry.svc:5000/workshop-images/lab-runtime:latest"
MLFLOW_TRACKING_URI = "https://rh-ai.apps.ocp.paladinaura.com/mlflow"
MAAS_BASE = "http://workshop-gateway-data-science-gateway-class.workshop-models.svc.cluster.local/workshop-models/qwen3-30b/v1"


@dsl.component(base_image=LAB_RUNTIME_IMAGE)
def quick_evaluate(mlflow_workspace: str, prompt_alias: str) -> str:
    """Evaluate arbiter on 3 records with 2 code scorers; return the metrics as JSON."""
    import json
    import os
    os.environ["MLFLOW_WORKSPACE"] = mlflow_workspace
    os.environ["ARBITER_PROMPT_ALIAS"] = prompt_alias
    from common import arbiter_eval, workshop_env
    from llm_evaluation import evaluate

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    workshop_env.setup_mlflow()
    result = evaluate(
        data=arbiter_eval.RECORDS[:3],
        predict_fn=arbiter_eval.predict_inprocess,
        scorers=arbiter_eval.CODE_SCORERS[:2],          # is_valid_yaml, has_deployment
        run_name=f"example-kfp-{prompt_alias}",
        tags={"lab": "4", "kind": "example", "source": "kfp"},
        log_excel_to_mlflow=True,
    )
    metrics = {k: float(v) for k, v in result.metrics.items() if isinstance(v, (int, float))}
    print(json.dumps(metrics, indent=2))
    return json.dumps(metrics)


@dsl.component(base_image=LAB_RUNTIME_IMAGE)
def threshold_gate(mlflow_workspace: str, metrics_json: str, min_valid_yaml: float) -> bool:
    """Pass if is_valid_yaml/mean >= min_valid_yaml; log the decision to MLflow."""
    import json
    import os
    os.environ["MLFLOW_WORKSPACE"] = mlflow_workspace
    import mlflow
    from common import workshop_env

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    workshop_env.setup_mlflow()
    score = json.loads(metrics_json).get("is_valid_yaml/mean", 0.0)
    passed = score >= min_valid_yaml
    with mlflow.start_run(run_name="example-kfp-gate", tags={"lab": "4", "kind": "example"}):
        mlflow.log_metric("is_valid_yaml_mean", score)
        mlflow.log_param("min_valid_yaml", min_valid_yaml)
        mlflow.log_metric("gate_passed", int(passed))
    print(f"is_valid_yaml/mean={score:.2f} threshold={min_valid_yaml} -> {'PASS' if passed else 'FAIL'}")
    return passed


def _wire(task: dsl.PipelineTask) -> dsl.PipelineTask:
    kubernetes.use_secret_as_env(task, secret_name="maas-api-key", secret_key_to_env={"api-key": "OPENAI_API_KEY"})
    for k, v in {
        "MLFLOW_TRACKING_URI": MLFLOW_TRACKING_URI,
        "MLFLOW_TRACKING_AUTH": "kubernetes-namespaced",
        "OPENAI_API_BASE": MAAS_BASE,
        "MODEL_NAME": "qwen3-30b",
        "ARBITER_MAX_TOKENS": "8192",   # 4096 truncates the review JSON
        "MLFLOW_GENAI_EVAL_MAX_WORKERS": "2",   # default 10 saturates the shared GPU
        "ARBITER_PROMPT_SOURCE": "registry",
    }.items():
        task.set_env_variable(k, v)
    task.set_caching_options(False)
    return task


@dsl.pipeline(name="arbiter-eval-example", description="Lab 4 example: evaluate -> gate")
def arbiter_eval_example(
    mlflow_workspace: str,
    prompt_alias: str = "staging",
    min_valid_yaml: float = 0.9,
    # accepted (and ignored) so solution/run_pipeline.py can submit this package unchanged
    no_regression_metric: str = "unused",
):
    ev = _wire(quick_evaluate(mlflow_workspace=mlflow_workspace, prompt_alias=prompt_alias))
    _wire(threshold_gate(mlflow_workspace=mlflow_workspace, metrics_json=ev.output, min_valid_yaml=min_valid_yaml))


if __name__ == "__main__":
    out = pathlib.Path(__file__).with_suffix(".yaml")
    compiler.Compiler().compile(arbiter_eval_example, package_path=str(out))
    print(f"compiled -> {out}")
