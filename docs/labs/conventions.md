# Workshop conventions (single source of truth)

Every lab, manifest and script uses these names. If you change one, change it here first.

## Cluster A endpoints
| What | Value |
|---|---|
| Apps domain | `apps.ocp.paladinaura.com` |
| RHOAI dashboard / data-science gateway | `https://rh-ai.apps.ocp.paladinaura.com` |
| MLflow tracking URI | `https://rh-ai.apps.ocp.paladinaura.com/mlflow` |
| MaaS key API host (edge Route, path `/maas-api` only → `maas-default-gateway`) | `https://maas.apps.ocp.paladinaura.com` |
| Model gateways (POC pattern: per-namespace Gateway + edge Route) | `https://maas-gateway-<ns>.apps.ocp.paladinaura.com/<ns>/<model>/v1` |
| MaaS key API | `POST ${MAAS_URL}/maas-api/v1/api-keys` (Bearer = OpenShift token) |
| Keycloak (SSO realm `openshift`, has a `groups` claim) | `https://keycloak.apps.ocp.paladinaura.com/realms/openshift` |
| MinIO API (existing, ns `minio`) | `https://minio-api-minio.apps.ocp.paladinaura.com`, in-cluster `http://minio-api.minio.svc:9000` |

## Namespaces
| Namespace | Purpose |
|---|---|
| `workshop-infra` | MLflow Postgres, setup Jobs |
| `workshop-models` | Shared model `qwen3-30b`, plain-vLLM baseline (Lab 3) |
| `workshop-images` | BuildConfigs / ImageStreams (`arbiter`, `lab-runtime`) |
| `user1` … `userN` | One per participant: workbench, MLflow workspace, arbiter deploy (Lab 2+) |
| `team-1` … `team-4` | Lab 3 deployments + benchmark Jobs, and the team's **pipeline server** (`dspa`, Lab 4). Pipeline runs log to the submitting user's MLflow workspace (pipeline param `mlflow_workspace`); Secret `maas-api-key` must exist in the team ns |

## Groups (OpenShift Groups, synced from Keycloak realm `openshift`)
- `workshop-participants`: all `userN`
- `workshop-facilitators`
- `workshop-team-1` … `workshop-team-4`

## Models
| Model | Where | Served name | OpenAI base URL (through MaaS) |
|---|---|---|---|
| `Qwen/Qwen3-30B-A3B-Instruct-2507` | `workshop-models/qwen3-30b` (`LLMInferenceService`) | `qwen3-30b` | `https://maas-gateway-workshop-models.apps.ocp.paladinaura.com/workshop-models/qwen3-30b/v1` |
| `RedHatAI/gemma-4-31B-it-FP8-dynamic` (Lab 3) | `team-N/gemma-agg` or `team-N/gemma-pd` | `gemma-4-31b` | `https://maas-gateway-team-N.apps.ocp.paladinaura.com/team-N/gemma-agg/v1` (per-team `team-gateway` + Route `maas-gateway` in `team-N`) (or `gemma-pd`) |
| Same Gemma, plain vLLM `Deployment` | `workshop-models/gemma-plain-vllm` | `gemma-4-31b` | in-cluster `http://gemma-plain-vllm.workshop-models.svc:8000/v1` (no MaaS) |

## GPU node placement (applied 2026-11-30)
| Node | Use |
|---|---|
| `ocp-gpu-worker-2` | **shared**: `qwen3-30b` (1 replica now; scale to 2 on lab day for Labs 1/2/4 if flex is free) |
| `ocp-gpu-worker-3` | **flex**: `gemma-plain-vllm` baseline (Lab 3; 0 replicas until lab day) / optional 2nd `qwen3-30b` replica |
| `ocp-gpu-worker-4`, `-5` | **station-1** (`team-1` then `team-2`) |
| `ocp-gpu-worker-0`, `-1` | unlabeled: still run `maas-fairness-poc`. On lab day, once it is stopped, label them **station-2** (`team-3` then `team-4`) |

All GPU nodes are tainted `nvidia.com/gpu=present:NoSchedule`; every workshop GPU manifest carries the matching toleration.
Placement uses node label `workshop.redhat.com/gpu-role=shared|flex|station-1|station-2`, applied by `cluster-setup/cluster-a/scripts/label-gpu-nodes.sh`. All GPUs are A100-80GB (one per node, no RDMA); there is no H100 profile. Lab 3 measures prefill and decode time (server side, from Thanos) and treats the P/D TTFT penalty as an accepted trade-off.

## Environment variables (workbenches, arbiter, Jobs)
| Var | Value / meaning |
|---|---|
| `MAAS_URL` | `https://maas.apps.ocp.paladinaura.com` |
| `OPENAI_API_BASE` | `https://maas-gateway-workshop-models.apps.ocp.paladinaura.com/workshop-models/qwen3-30b/v1` |
| `OPENAI_API_KEY` | participant's `sk-oai-…` MaaS key (Secret `maas-api-key`, key `api-key`; in the workbench also `~/.maas/api-key`) |
| `MODEL_NAME` | `qwen3-30b` |
| `LLM_BACKEND` | `openai` |
| `MLFLOW_TRACKING_URI` | `https://rh-ai.apps.ocp.paladinaura.com/mlflow` |
| `MLFLOW_WORKSPACE` | the namespace (`userN` / `team-N`) |
| `MLFLOW_TRACKING_AUTH` | `kubernetes-namespaced` (uses the pod SA token; needs a RoleBinding to ClusterRole `mlflow-operator-mlflow-integration`) |
| `MLFLOW_EXPERIMENT_NAME` | `arbiter` (Labs 1, 2), `arbiter-eval` (Lab 4), `serving-benchmarks` (Lab 3) |
| `JUDGE_MODEL_URL` / `JUDGE_MODEL_NAME` / `JUDGE_API_KEY` | same as `OPENAI_API_BASE` / `MODEL_NAME` / `OPENAI_API_KEY` |
| `ARBITER_PROMPT_SOURCE` | `registry` (default; falls back to code if missing) or `code` |
| `ARBITER_PROMPT_ALIAS` | `production` (default) or `staging` |
| `ARBITER_PROMPT_CACHE_TTL` | seconds, default `30` |
| `ARBITER_URL` | the participant's arbiter, `http://arbiter.userN.svc:8000` |
| `TEAM` / `PIPELINE_NAMESPACE` | the participant's team namespace (`team-N`), which hosts their pipeline server |

## arbiter (`Dorsivan/arbiter`, branch `workshop`, based on `origin/otel-tracing`)
- **Prompt names** in the MLflow Prompt Registry: `arbiter-{analyze,generate,review}-{system,user}`. That's 6 prompts, with aliases `staging` and `production`.
- **Template syntax:** MLflow double-brace (`{{description}}`) everywhere, including the code fallback constants in `app/prompts.py`.
- **Public API:**
  - `app.pipeline.run_pipeline(GenerateRequest) -> GenerateResponse`: same as today, and traced (`k8s_manifest_pipeline` → `analyze`/`generate`/`review`).
  - `app.prompt_store.get_prompt(step: str, role: str) -> LoadedPrompt` with attributes `.template` (str), `.version` (int or None), `.uri` (str or None), `.source` ("registry" or "code"), and `.format(**vars) -> str`.
  - `app.prompt_store.clear_cache()`.
  - `register_prompts.register_prompts(commit_message=None, alias=None) -> dict[name, version]`.
  - `config.setup_mlflow()`: sets the tracking URI, the workspace (via `mlflow.set_workspace`, without popping the env var) and the experiment.
- **Trace tags** on every pipeline run: `arbiter.prompt_alias`, `arbiter.model`, `arbiter.prompt.<name>=<version|code>`.
- **HTTP:** `POST /generate`, `GET /health`, and `GET /prompts` (`?refresh=true` clears the cache), which returns the currently resolved prompt versions.
- **Extra env:** `ARBITER_TEMPERATURE` (default `0.2`) and `ARBITER_REGISTER_PROMPTS_ON_START` (default `false`).
- **Registry helper:** `register_prompts.py --message M --alias A`. It registers a version only when the text changed, and resolves the latest version with `prompts:/<name>@latest`.
- **Image:** UBI 9 Python 3.12. The kustomize base `manifests/` uses image name `quay.io/rh-ee-dsivan/arbiter` (tag `workshop`); override it with `images:`. `k6/` is a kustomization that runs the load test as a Job.

## llm_evaluation (`Dorsivan/evaluation_library`, branch `workshop`; renamed from `tase_evaluation`)
- Same public API as `tase_evaluation`: `configure`, `get_config`, `EvalConfig`, `create_dataset`, `create_dataset_from_df`, `evaluate`, `create_judge`, `scorer`, `Correctness`, `Safety`, `RelevanceToQuery`, `make_judge`, `write_results_to_excel`.
- **Addition:** `evaluate(..., log_excel_to_mlflow: bool = True, run_name: str | None = None, tags: dict | None = None)` logs the Excel report as an artifact of the evaluation run.
- **Addition:** `llm_evaluation.pipelines` with plain-Python helpers used by the KFP components (implemented on branch `workshop`):
  - `run_evaluation(dataset, predict_fn, scorers, *, experiment_name=None, run_name=None, tags=None, judge_prompt=None, excel_path=None, log_excel_to_mlflow=True) -> {"metrics": {name: float}, "run_id": str}`. `dataset` can be an MLflow dataset, a list of records, or a dataset name. In-process vs. HTTP prediction and the quick vs. full scorer profile are chosen by passing `predict_fn` / `scorers` (for example from `labs/common/arbiter_eval.py`).
  - `compare_and_gate(candidate_metrics, baseline_metrics=None, thresholds=None, must_not_regress=None, tolerance=0.0) -> (passed: bool, reasons: list[str])`.
  - `log_gate_decision(passed, reasons, run_id=None)` sets tags `gate.passed` / `gate.reasons`.
- If an MLflow run is already active, `evaluate()` logs into it. Metric keys look like `<scorer>/mean`, for example `is_valid_yaml/mean`.
- `mlflow` requirement relaxed to `>=3.10,<4` (pin it to the server version once known).

## Shared lab code (this repo, `labs/common/`)
- **`labs/common/workshop_env.py`**:
  - `load_env()` fills the env vars above, using `~/.maas/api-key` and the namespace from the SA.
  - `setup_mlflow(experiment)`.
  - `openai_client()`.
  - `ensure_maas_key()` creates a key through the maas-api with the pod SA token or a pasted token, then saves it.
- **`labs/common/arbiter_eval.py`**:
  - `DATASET_NAME = "arbiter_k8s_manifests_v1"`
  - `RECORDS` (15 cases)
  - `CODE_SCORERS` (7 scorers: `is_valid_yaml`, `has_deployment`, `has_service`, `has_resource_limits`, `has_security_context`, `has_health_probes`, `uses_correct_namespace`)
  - `QUICK_SCORERS` (`is_valid_yaml`, `has_resource_limits`, `has_security_context`)
  - `k8s_judge()`, `llm_scorers()`
  - `predict_inprocess(description: str) -> str`, which calls `run_pipeline` with `namespace="evaluation"` and returns `final_manifests`
  - `predict_http(description: str) -> str`, which POSTs to `${ARBITER_URL}/generate`

## Lab layout (every lab)
```
labs/NN-name/
  README.md            # Goal → Expected result → Steps → Check
  labN.ipynb           # exercise notebook with "# TODO" cells
  solution/            # working reference (solution notebook + scripts/manifests)
  check.py             # verifies the expected result (exit 0 = done)
```
