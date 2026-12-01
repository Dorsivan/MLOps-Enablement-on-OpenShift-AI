# MLOps Enablement on OpenShift AI – 1-day workshop

A one-day workshop for an MLOps team of 5–15 people, scoped by the SOW (`SOW - RHOAI Workshop - for KD.pdf`):
- **Morning:** a high-level showcase.
- **Afternoon:** hands-on labs built on a real LLM app ([arbiter](https://github.com/Dorsivan/arbiter)) and an evaluation library ([evaluation_library](https://github.com/Dorsivan/evaluation_library), renamed `llm_evaluation` on the `workshop` branch). MLflow is used everywhere: traces, experiments, the prompt registry, datasets and evaluations.

## Agenda
| Time | Block |
|---|---|
| Morning | High-level showcase, presented by the facilitator (no material in this repo) |
| 13:15–14:00 | **Lab 1**: Prompt crafting and iteration (MLflow tracing and experiments) |
| 14:00–14:45 | **Lab 2**: Integrated prompt management (MLflow Prompt Registry, aliases, promote and roll back) |
| 15:00–15:50 | **Lab 3**: Optimized serving: KServe/llm-d + MaaS vs. standard vLLM, aggregated vs. prefill/decode (teams) |
| 15:50–16:45 | **Lab 4**: Evaluation pipelines (llm_evaluation + KFP gate/promote, TrustyAI LMEval) + observability (Grafana, Prometheus, traces) |

## Repo map
| Path | What |
|---|---|
| `labs/` | Lab guides, exercise notebooks, a `solution/` and `check.py` per lab, shared code in `labs/common/` |
| `cluster-setup/cluster-a/` | Declarative setup for the lab cluster (kustomize + Helm, applied item by item with `scripts/apply.sh`). **Start with its README** |
| `docs/labs/conventions.md` | Names, URLs, env vars and interfaces shared by everything (the source of truth) |
| `docs/labs/cluster-facts.md` | Verified facts about clusters A and B, plus items still to verify |
| `docs/plans/agentic-part.md` | Agentic showcase plan (out of scope; kept for reference) |

## Lab cluster (cluster A)
OpenShift 4.20 with Red Hat OpenShift AI 3.4 and 6× NVIDIA A100-80GB. API: `https://api.ocp.paladinaura.com:6443`

### Links
| What | Link |
|---|---|
| OpenShift console | https://console-openshift-console.apps.ocp.paladinaura.com |
| OpenShift AI dashboard (projects, workbenches, pipelines) | https://rh-ai.apps.ocp.paladinaura.com |
| MLflow (pick your workspace = your project, e.g. `user3`) | https://rh-ai.apps.ocp.paladinaura.com/mlflow |
| MLflow reference results (all labs, solved) | https://rh-ai.apps.ocp.paladinaura.com/mlflow (workspace `workshop-demo`) |
| Grafana (vLLM / llm-d / MaaS dashboards, read-only) | https://workshop-grafana.apps.ocp.paladinaura.com |
| MaaS: create an API key | `POST https://maas.apps.ocp.paladinaura.com/maas-api/v1/api-keys` (done for you by `labs/00-setup/check_env.ipynb`) |
| Shared model `qwen3-30b` (OpenAI-compatible, needs a MaaS key) | `https://maas-gateway-workshop-models.apps.ocp.paladinaura.com/workshop-models/qwen3-30b/v1` |
| Lab 3 team models (per team) | `https://maas-gateway-team-N.apps.ocp.paladinaura.com/team-N/<model>/v1` |
| Login (SSO) | https://keycloak.apps.ocp.paladinaura.com (realm `openshift`) |

### Accounts
- **Participants:** `user1` … `user15`. The facilitator hands out the password. Each user has their own project `userN` with a ready workbench and their own MLflow workspace.
- **Lab 3 teams:** `team-1` (user1–4), `team-2` (user5–8), `team-3` (user9–12), `team-4` (user13–15). Each team has a project with its pipeline server.

### Participant quick start
1. Log in to the [OpenShift AI dashboard](https://rh-ai.apps.ocp.paladinaura.com) as `userN`, open project `userN`, then open the workbench.
2. In the workbench terminal:
   ```bash
   git clone -b workshop https://github.com/Dorsivan/MLOps-Enablement-on-OpenShift-AI.git
   pip install -r MLOps-Enablement-on-OpenShift-AI/labs/requirements.txt
   ```
3. Run `labs/00-setup/check_env.ipynb` (it creates your MaaS key and checks MLflow), then follow [`labs/README.md`](labs/README.md).

### Related repos (`workshop` branches)
- [arbiter@workshop](https://github.com/Dorsivan/arbiter/tree/workshop): the LLM app used in the labs
- [evaluation_library@workshop](https://github.com/Dorsivan/evaluation_library/tree/workshop): `llm_evaluation`, used in Labs 1 and 4

### Facilitator links
- Cluster setup and recovery: [`cluster-setup/cluster-a/README.md`](cluster-setup/cluster-a/README.md)
- Test plan and smoke tests: [`docs/testing/test-plan.md`](docs/testing/test-plan.md), `tests/run_all.sh`
- What to verify yourself: [`docs/testing/user-verification.md`](docs/testing/user-verification.md)
- Names, URLs and env vars: [`docs/labs/conventions.md`](docs/labs/conventions.md)

## Clusters
- **A** (`api.ocp.paladinaura.com`, RHOAI 3.4, 6× A100): labs, shared models, MaaS, MLflow.
- **B** (`api.ocp.ktthc.sandbox1766.opentlc.com`, RHOAI 3.5 SNO): not used (agentic showcase is out of scope).

### Nice addition

```
export MLFLOW_TRACKING_URI="https://<dashboard-url>/mlflow"
export MLFLOW_TRACKING_TOKEN="$(oc whoami --show-token)"
export MLFLOW_WORKSPACE="<project-name>"
```

https://showroom-showroom-gj792-1-user.apps.cluster-gj792.dyn.redhatworkshops.io/
