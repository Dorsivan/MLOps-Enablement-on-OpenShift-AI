# Cluster A (RHOAI 3.4, 6× A100) – workshop setup

All workshop state on cluster A is declared in this folder as kustomize directories plus one Helm chart.
Each item is applied directly (no Argo CD), one at a time, with `scripts/apply.sh <item>`. Every item is
idempotent, so **recovery is simply re-running the same item**. Secrets are never committed (see
`scripts/create-secrets.sh`). Leftover `argocd.argoproj.io/*` annotations in manifests do nothing.

## Rollout order
| # | Item (`scripts/apply.sh <item>`) | Path | GPU | What it does |
|---|---|---|---|---|
| 1 | `namespaces` | `namespaces/` | – | `workshop-infra`, `workshop-models`, `workshop-images` + image-puller RoleBinding |
| 2 | `secrets` | `scripts/create-secrets.sh` | – | MLflow DB / S3, MinIO admin, Grafana admin. Re-run after `tenants` for the per-namespace `dspa-minio` |
| 3 | `keycloak-users` | `scripts/create-keycloak-users.sh` | – | `user1..15` in realm `openshift` (password from `WORKSHOP_USER_PASSWORD` in `secrets.env`) |
| 4 | `identity` | `identity/` | – | OpenShift Groups: participants, facilitators, team-1..4 (used by RBAC and MaaS) |
| 5 | `dsc` | `dsc/` | – | **Partial** DSC (server-side apply): `dashboard: Managed` only |
| 6 | `mlflow` | `mlflow/` | – | Postgres (`workshop-infra`), MinIO bucket Job, cluster `MLflow` CR |
| 7 | `images` | `images/` | – | BuildConfigs `arbiter:workshop`, `lab-runtime:latest` (need the `workshop` branches pushed) |
| 8 | `maas-access` | `maas-access/` | – | Route `maas.apps…` → `maas-default-gateway`, MaaS policy + subscriptions, Limitador PodMonitor |
| 9 | `tenants` | `tenants/` (Helm) | – | `user1..15` + `team-1..4`: RBAC, MLflow RBAC, quotas, LimitRanges, env ConfigMap, DSPA, workbench. Stage with `TENANT_ARGS="--set userCount=2"` |
| 10 | `grafana` | `grafana/` | – | Workshop Grafana (Thanos datasource + vLLM / llm-d / MaaS dashboards) |
| 11 | `lmeval-datasets` | `lmeval-datasets/` | – | Pre-staged LMEval datasets per user namespace (`permitOnline=deny`) |
| 11b | `demo` | `demo/` | – | `workshop-demo` reference workspace: RBAC, env, PVCs, LMEval data. Key Secret via `scripts/create-demo-key.sh`. Lab results produced by `demo/run/` Jobs |
| 12 | `gpu-labels` | `scripts/label-gpu-nodes.sh` | – | Node roles shared / flex / station-1 / station-2 (only after the POC lanes are freed) |
| 13 | `shared-model` | `shared-model/` | 2 | `qwen3-30b` + MaaSModelRef |
| 14 | `lab3-stations` | `lab3-stations/` | – | Gemma cache + download Jobs, team handover / metrics RBAC, team MaaS access |
| 15 | `plain-vllm` | `labs/03-optimized-serving/manifests/plain-vllm` | 1 | Standard-vLLM baseline (lab day; scale `qwen3-30b` to 1 first) |

Every item accepts `--dry-run` (server-side, nothing persisted): `scripts/apply.sh mlflow --dry-run`.
`scripts/dry-run.sh` validates every kustomize item plus the chart.

## Secrets
`scripts/secrets.env` (git-ignored) holds the generated DB and Grafana passwords and the existing MinIO credentials.

## Things this setup deliberately does NOT do
- **Scale down or modify the MaaS fairness POC lanes.** That's manual and agreed with the POC owner.
- **Upgrade RHCL**, which stays on 1.3.x, or change any DSC field other than `dashboard`.
- **Commit secrets or MaaS API keys.** Participants create their own keys in `labs/00-setup`.
- **Delete anything.** Removal is always a manual `oc delete -k <dir>`.
