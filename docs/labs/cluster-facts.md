# Cluster facts (Phase 0, read-only exploration)

## Cluster A: `api.ocp.paladinaura.com` (IBM Cloud), labs + models (checked 2026-11-24)
| Item | Value |
|---|---|
| OCP | 4.20.35 |
| RHOAI | `rhods-operator.3.4.4`, DSC `datasciencecluster.opendatahub.io/v2` `default-dsc` |
| DSC components (before the workshop) | Managed: aipipelines, feastoperator, kserve (+`modelsAsService`, nim), mlflowoperator, modelregistry, ray, trainer, trainingoperator, trustyai, workbenches. Removed: **dashboard**, kueue, llamastackoperator, sparkoperator |
| Other operators | RHCL 1.3.4 (keep on 1.3.x), Authorino 1.3.1, Limitador 1.3.1, Service Mesh 3.5.0, RHBK 26.6.9, GPU operator 26.3.3, NFD, MetalLB, Pipelines 1.24, Kueue operator 1.4.4, cert-manager, LWS, JobSet. **No OpenShift GitOps** (catalog channel `latest`) |
| GPU nodes | `ocp-gpu-worker-0..5`: 1× A100-80GB-PCIe each, 24 vCPU, 118 GiB. MIG not configured |
| CPU nodes | `ocp-worker-0..3`: 8 vCPU / 32 GiB; 2 infra nodes; 3 masters |
| Current GPU use | MaaS fairness POC: `maas-fairness-poc`, `poc-maas-lane2` (worker-2,3), `poc-maas-lane3` (worker-4,5), each 2× Qwen2.5-7B (served as `llama-3-1-8b`) |
| SSO | OAuth IdP `keycloak` (OpenID) → `https://keycloak.apps.ocp.paladinaura.com/realms/openshift`, `groups` claim. Admin secret `keycloak/keycloak-initial-admin` |
| MaaS | `maas-api` in `redhat-ods-applications`, `maas-postgres`, `default-tenant`. CRDs `maas.opendatahub.io/v1alpha1`: MaaSModelRef (`spec.modelRef{kind,name}`), MaaSAuthPolicy, MaaSSubscription, ExternalModel, Tenant. `maas-api-route` sits on `openshift-ingress/maas-default-gateway` at `/maas-api` and `/v1/models` |
| MaaS gateway | `maas-default-gateway` (HTTP listener only, MetalLB IP 10.241.0.201, private). The POC exposes models through edge Routes to the gateway Service on port `http`. **POC MaaSModelRefs are Failed** ("must use openshift-ingress/maas-default-gateway") |
| MaaS keys | `POST /maas-api/v1/api-keys` with an OpenShift Bearer token → `sk-oai-…` (shown once). Cleanup CronJob present |
| MetalLB | pool `maas-gateway-pool` = 10.241.0.200–210 (private only; not reachable off-cluster) |
| MLflow | Operator running, **no `MLflow` CR**. CR is cluster-scoped, **name must be `mlflow`**. Supports `backendStoreUriFrom`, `registryStoreUriFrom`, `serveArtifacts`, `artifactsDestination`, `envFrom`, `workspaceLabelSelector`, `networkPolicyAdditionalEgressRules`. Public URL `https://rh-ai.apps.ocp.paladinaura.com/mlflow`. ClusterRoles `mlflow-operator-mlflow-{edit,view,integration}`. **Server version 3.10.1+rhaiv.3** (deployed 2026-11-24). Server runs in `redhat-ods-applications` (Secrets there). DB migration needs TLS → Postgres uses a service-CA cert, MLflow gets the CA via `caBundleConfigMap`. The operator already sets `MLFLOW_S3_IGNORE_TLS` (don't duplicate it). `quay.io/minio/mc` is no longer pullable |
| llm-d | `LLMInferenceService` `serving.kserve.io/v1alpha2` with `prefill`, `router`, `parallelism`, `worker`, `scaling`. Configs `v3-5-0-kserve-config-llm-{template,scheduler,router-route,prefill-template,decode-template,single-node-pd-template-nvidia-cuda,tracing,…}`. vLLM image `registry.redhat.io/rhaii/vllm-cuda-rhel9@sha256:ba060e…` |
| TrustyAI | LMEvalJob, EvalHub, NeMoGuardrails, GuardrailsOrchestrator CRDs. `lmeval.permitOnline=deny`, `permitCodeExecution=deny` |
| Pipelines | DSPA v2 pattern in `first-ai-project`: external MinIO `minio-api.minio.svc.cluster.local:9000`, mariaDB |
| Monitoring | User-workload monitoring enabled. Grafana runs in `poc-grafana` (POC). Catalog has grafana-operator v5, tempo, otel, COO |
| Storage / objects | MinIO in ns `minio` (`minio-api`, routes `minio-api-minio.apps…`, `minio-console-minio.apps…`) |
| Workbench images | `jupyter-datascience-notebook:3.5` (default, Python 3.12, KFP 2.17). Runtime templates for vLLM CUDA and CPU |
| Kueue | DSC kueue Removed, but ClusterQueues `team-a/team-b-cluster-queue` (cohort `gpu-cohort`) exist |

## Cluster B: `api.ocp.ktthc.sandbox1766.opentlc.com` (AWS), agentic part (parked)
See `docs/plans/agentic-part.md`. In short: SNO g6.8xlarge (32 vCPU / 124 GiB, 1× L4), RHOAI 3.5.3, `ogx`/`mlflowoperator`/`mcplifecycleoperator`/`aigateway` not enabled, RHBK 26.4 with a running Keycloak, no RHCL and no Service Mesh 3.

## Still to verify (after first sync)
- ~~MLflow server version~~ → 3.10.1. Clients pinned to `>=3.10,<3.11` in this repo; the arbiter and llm_evaluation `workshop` branches still say `<4` (arbiter's uv.lock resolved 3.15.1) and need the same pin.
- Whether the `notebooks.opendatahub.io/inject-auth` annotation is the right one for 3.4 workbenches. Run `scripts/dry-run.sh`, then open one workbench.
- Whether MaaS accepts ServiceAccount tokens for key creation (`labs/00-setup` falls back to a pasted user token).
- Whether the cluster's vLLM image supports Gemma 4. The fallback is `gemma-4-26B-A4B-it-FP8-dynamic` or Qwen3-32B.
- GPU-node network (bandwidth, RDMA) for Lab 3 P/D expectations.

## Work-arounds applied (2026-12-01)
- **LLMInferenceService webhook:** `connection-llmisvc-v1alpha1/v1alpha2` entries in `mutating.odh-model-controller.opendatahub.io` point at paths the deployed odh-model-controller doesn't serve, so every LLMInferenceService create/update failed. Both are set to `failurePolicy: Ignore` by `cluster-setup/cluster-a/scripts/fix-llmisvc-webhook.sh`. The operator may revert this; re-run the script (`--check` shows the state).
- **OVN routes:** two missing inter-node routes were re-added by hand (see the networking section of the test plan, `tests/smoke_network.sh`).
