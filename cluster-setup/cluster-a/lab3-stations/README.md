# lab3-stations (apply with `scripts/apply.sh lab3-stations`)

Lab-day infrastructure for **Lab 3** (`labs/03-optimized-serving`). It doesn't deploy any model: teams do that during the lab.

## What it creates
| Path | Resources |
|---|---|
| `teams/team-N` | PVC `gemma-cache` (80Gi, `nfs` RWX) + PostSync Job `gemma-download` (Gemma-4-31B-FP8-dynamic + Eagle3 speculator). Role/RoleBinding `lab3-station-handover`, which lets the **station partner** delete Lab 3 models to free the GPUs. MLflow view for the partner. RoleBinding `lab3-benchmark-metrics-view` (`view` for SA `benchmark`), so the benchmark Job can read vLLM prefill/decode histograms from thanos-querier's tenancy port |
| `models` | the same PVC + download Job in `workshop-models`, for the plain-vLLM baseline |
| `maas/team-access.yaml` | `MaaSAuthPolicy` + `MaaSSubscription` `workshop-team-N` (models `gemma-agg`/`gemma-pd` in `team-N`). Priority 5, below `workshop-participants`, so personal keys still bind to the shared model |

These already come from other apps: team namespaces, team admin + MLflow RBAC, SA `benchmark`, the `ResourceQuota` (`requests.nvidia.com/gpu: 2`) (tenants chart, wave 3), the `hf-token` Secrets (`scripts/create-secrets.sh`), and the GPU node labels (`scripts/label-gpu-nodes.sh`).

## Station layout (A100 only: H100 is not available)
| Station | Nodes (`workshop.redhat.com/gpu-role`) | Teams (round 1 → round 2) |
|---|---|---|
| station-1 | `ocp-gpu-worker-2`, `-3` | team-1 → team-2 |
| station-2 | `ocp-gpu-worker-4`, `-5` | team-3 → team-4 |
| flex | `ocp-gpu-worker-1` | `workshop-models/gemma-plain-vllm` during Lab 3 (scale `qwen3-30b` to 1 replica first) |

## Sync (prep day, at least 2 h before Lab 3)
```bash
# 1. preview (read-only)
oc kustomize cluster-setup/cluster-a/lab3-stations | oc apply --dry-run=server -f -
# 2. sync (manual)
    oc apply -k cluster-setup/cluster-a/lab3-stations
# 3. watch the downloads (5 parallel Jobs, about 35 GB each onto NFS)
oc get jobs -A -l workshop.redhat.com/lab=3 -w
```
Lab-day baseline (facilitator):
```bash
oc -n workshop-models patch llminferenceservice qwen3-30b --type merge -p '{"spec":{"replicas":1}}'
    oc apply -k labs/03-optimized-serving/manifests/plain-vllm
```

## Recovery and cleanup
- Re-sync the app any time. The download Job is idempotent and skips files already present.
- To reset a station: `oc -n team-N delete llminferenceservice -l workshop.redhat.com/lab=3`.
- After the workshop:
  ```bash
  oc delete -k cluster-setup/cluster-a/lab3-stations
  ```
  The `nfs` StorageClass is **Retain**, so also delete the released PVs and their NFS directories to reclaim about 175 GB.
