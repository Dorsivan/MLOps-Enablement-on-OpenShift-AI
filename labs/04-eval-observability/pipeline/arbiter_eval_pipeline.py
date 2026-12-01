"""Lab 4, part B: arbiter prompt CI pipeline (Kubeflow Pipelines v2 / RHOAI Data Science Pipelines).

    load_dataset ─┬─> evaluate(alias=staging)   ─┐
                  └─> evaluate(alias=production) ─┴─> gate ──(passed)──> promote staging -> production

* Every component runs in the `lab-runtime` image, which has arbiter@workshop,
  llm_evaluation@workshop and labs/common baked in.
* Runs on the TEAM pipeline server (namespace team-N); every step logs to the SUBMITTING USER's
  MLflow workspace (pipeline parameter `mlflow_workspace`, experiment `arbiter-eval`).
* The MaaS key comes from the Secret `maas-api-key` (key `api-key`) in the TEAM namespace
  (one team member creates it once).
* MLflow auth uses the pipeline pod's ServiceAccount token (`pipeline-runner-dspa`)
  via MLFLOW_TRACKING_AUTH=kubernetes-namespaced. That SA needs a RoleBinding to
  ClusterRole `mlflow-operator-mlflow-integration`, which the tenants chart creates.

Places marked `TODO(lab)` are what you fill in. solution/arbiter_eval_pipeline.py is
the finished version.
"""


from kfp import dsl, kubernetes

LAB_RUNTIME_IMAGE = "image-registry.openshift-image-registry.svc:5000/workshop-images/lab-runtime:latest"
MLFLOW_TRACKING_URI = "https://rh-ai.apps.ocp.paladinaura.com/mlflow"
MAAS_BASE = "http://workshop-gateway-data-science-gateway-class.workshop-models.svc.cluster.local/workshop-models/qwen3-30b/v1"
EXPERIMENT = "arbiter-eval"

ARBITER_PROMPTS = [
    f"arbiter-{step}-{role}"
    for step in ("analyze", "generate", "review")
    for role in ("system", "user")
]


# --------------------------------------------------------------------------- #
# Components
# --------------------------------------------------------------------------- #
@dsl.component(base_image=LAB_RUNTIME_IMAGE)
def load_dataset(mlflow_workspace: str, dataset_name: str) -> int:
    """Create/merge the MLflow evaluation dataset; return the number of records."""
    import os as _os
    _os.environ["MLFLOW_WORKSPACE"] = mlflow_workspace  # submitting user's workspace (team pipeline server)
    from common import workshop_env, arbiter_eval
    from llm_evaluation import create_dataset

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    workshop_env.setup_mlflow()
    ds = create_dataset(
        name=dataset_name,
        records=arbiter_eval.RECORDS,
        tags={"domain": "kubernetes-manifests", "source": "kfp"},
    )
    print(f"dataset {dataset_name}: {len(arbiter_eval.RECORDS)} records")
    return len(arbiter_eval.RECORDS)


@dsl.component(base_image=LAB_RUNTIME_IMAGE)
def evaluate_alias(
    mlflow_workspace: str,
    dataset_name: str,
    prompt_alias: str,
    num_records: int,
    metrics_out: dsl.Output[dsl.Metrics],
) -> str:
    """Evaluate arbiter (in-process) with prompts resolved from `prompt_alias`.

    Returns the metrics dict as JSON (consumed by the gate) and also emits KFP
    Metrics so they show in the pipeline UI.
    """
    import os as _os
    _os.environ["MLFLOW_WORKSPACE"] = mlflow_workspace  # submitting user's workspace (team pipeline server)
    import json
    import os

    os.environ["ARBITER_PROMPT_ALIAS"] = prompt_alias
    from common import workshop_env, arbiter_eval

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    workshop_env.setup_mlflow()

    from app import prompt_store
    from llm_evaluation.pipelines import run_evaluation

    prompt_store.clear_cache()
    versions = {
        f"arbiter-{step}-{role}": prompt_store.get_prompt(step, role).version
        for step in ("analyze", "generate", "review")
        for role in ("system", "user")
    }

    result = run_evaluation(
        dataset_name,
        arbiter_eval.predict_inprocess,
        arbiter_eval.CODE_SCORERS + arbiter_eval.llm_scorers() + [arbiter_eval.k8s_judge()],
        experiment_name="arbiter-eval",
        run_name=f"kfp-{prompt_alias}",
        tags={
            "arbiter.prompt_alias": prompt_alias,
            "source": "kfp",
            **{f"arbiter.prompt.{k}": str(v) for k, v in versions.items()},
        },
    )
    metrics = {k: float(v) for k, v in result["metrics"].items() if isinstance(v, (int, float))}
    for k, v in metrics.items():
        metrics_out.log_metric(k.replace("/", "_"), v)
    metrics["_mlflow_run_id"] = result["run_id"]  # type: ignore[assignment]
    print(json.dumps(metrics, indent=2, default=str))
    return json.dumps(metrics, default=str)


@dsl.component(base_image=LAB_RUNTIME_IMAGE)
def gate(
    mlflow_workspace: str,
    candidate_json: str,
    baseline_json: str,
    min_valid_yaml: float,
    no_regression_metric: str,
) -> bool:
    """Decide whether `staging` (candidate) may replace `production` (baseline)."""
    import os as _os
    _os.environ["MLFLOW_WORKSPACE"] = mlflow_workspace  # submitting user's workspace (team pipeline server)
    import json
    import mlflow

    from common import workshop_env
    from llm_evaluation.pipelines import compare_and_gate

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    workshop_env.setup_mlflow()

    candidate = {k: v for k, v in json.loads(candidate_json).items() if not k.startswith("_")}
    baseline = {k: v for k, v in json.loads(baseline_json).items() if not k.startswith("_")}

    # TODO(lab): call compare_and_gate with
    #   thresholds        -> {"is_valid_yaml/mean": min_valid_yaml}
    #   must_not_regress  -> [no_regression_metric]
    passed, reasons = ...  # TODO(lab)

    with mlflow.start_run(run_name="kfp-gate"):
        mlflow.set_tags({"source": "kfp", "gate.passed": str(passed)})
        mlflow.log_dict({"passed": passed, "reasons": reasons,
                         "candidate": candidate, "baseline": baseline}, "gate.json")
    print(("PASSED" if passed else "FAILED") + "\n" + "\n".join(reasons))
    return bool(passed)


@dsl.component(base_image=LAB_RUNTIME_IMAGE)
def promote(mlflow_workspace: str, prompt_names: list, from_alias: str, to_alias: str) -> str:
    """Point `to_alias` at the versions currently behind `from_alias`, for every prompt."""
    import os as _os
    _os.environ["MLFLOW_WORKSPACE"] = mlflow_workspace  # submitting user's workspace (team pipeline server)
    import json
    import mlflow

    from common import workshop_env

    workshop_env.load_env(experiment="arbiter-eval", quiet=True)
    workshop_env.setup_mlflow()

    moved = {}
    for name in prompt_names:
        # TODO(lab): resolve the version behind `from_alias` and move `to_alias` to it
        src = ...  # TODO(lab): mlflow.genai.load_prompt(...)
        ...        # TODO(lab): mlflow.genai.set_prompt_alias(...)
        moved[name] = src.version

    with mlflow.start_run(run_name="kfp-promote"):
        mlflow.set_tags({"source": "kfp", "promotion": f"{from_alias}->{to_alias}"})
        mlflow.log_dict(moved, "promoted_versions.json")
    print(json.dumps(moved, indent=2))
    return json.dumps(moved)


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
def _wire_env(task: dsl.PipelineTask) -> dsl.PipelineTask:
    """Env + secrets shared by all steps."""
    kubernetes.use_secret_as_env(
        task,
        secret_name="maas-api-key",
        secret_key_to_env={"api-key": "OPENAI_API_KEY"},
    )
    task.set_env_variable("MLFLOW_TRACKING_URI", MLFLOW_TRACKING_URI)
    task.set_env_variable("MLFLOW_TRACKING_AUTH", "kubernetes-namespaced")
    task.set_env_variable("MLFLOW_EXPERIMENT_NAME", EXPERIMENT)
    task.set_env_variable("OPENAI_API_BASE", MAAS_BASE)
    task.set_env_variable("MODEL_NAME", "qwen3-30b")
    task.set_env_variable("ARBITER_PROMPT_SOURCE", "registry")
    task.set_env_variable("ARBITER_MAX_TOKENS", "8192")   # 4096 truncates the review JSON
    task.set_env_variable("MLFLOW_GENAI_EVAL_MAX_WORKERS", "2")   # default 10 saturates the shared GPU
    task.set_caching_options(False)  # always re-evaluate; prompts change behind aliases
    return task


@dsl.pipeline(
    name="arbiter-prompt-ci",
    description="Evaluate staging vs production prompts for arbiter, gate, and promote.",
)
def arbiter_prompt_ci(
    mlflow_workspace: str,
    dataset_name: str = "arbiter_k8s_manifests_v1",
    min_valid_yaml: float = 0.95,
    no_regression_metric: str = "k8s_manifest_quality/mean",
):
    ds = _wire_env(load_dataset(mlflow_workspace=mlflow_workspace, dataset_name=dataset_name))

    staging = _wire_env(evaluate_alias(
        mlflow_workspace=mlflow_workspace, dataset_name=dataset_name, prompt_alias="staging", num_records=ds.output))
    staging.set_display_name("evaluate staging")
    production = _wire_env(evaluate_alias(
        mlflow_workspace=mlflow_workspace, dataset_name=dataset_name, prompt_alias="production", num_records=ds.output))
    production.set_display_name("evaluate production")

    decision = _wire_env(gate(
        mlflow_workspace=mlflow_workspace,
        candidate_json=staging.outputs["Output"],
        baseline_json=production.outputs["Output"],
        min_valid_yaml=min_valid_yaml,
        no_regression_metric=no_regression_metric,
    ))

    # TODO(lab): only promote when the gate passed. Wrap the promote step in
    #            `with dsl.If(decision.output == True):`
    if True:
        _wire_env(promote(
            mlflow_workspace=mlflow_workspace,
            prompt_names=ARBITER_PROMPTS, from_alias="staging", to_alias="production",
        )).set_display_name("promote staging -> production")
