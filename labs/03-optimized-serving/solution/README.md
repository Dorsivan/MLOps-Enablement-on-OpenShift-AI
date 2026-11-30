# Lab 3: reference solution

| File | Use |
|---|---|
| `../manifests/llmisvc-aggregated/llmisvc.yaml` | Complete round-1 manifest (`gemma-agg`, 2 replicas, llm-d EPP) |
| `../manifests/llmisvc-pd/llmisvc.yaml` | Complete round-2 manifest (`gemma-pd`: `spec.prefill` 1 + decode 1, NixlConnector `kv_producer`/`kv_consumer`, `UCX_TLS=tcp,cuda_copy`) |
| `../overlays/teams/team-N/{aggregated,pd}` | The same manifests rendered for a team (namespace + station + `a100` component) |
| `run_round.sh` | Free the station → deploy → wait Ready → MaaS smoke test → decode-heavy guidellm sweep → Thanos prefill/decode times → log to MLflow (`--k6` adds the arbiter end-to-end run) |
| `analysis_solution.ipynb` | Finished analysis across both station workspaces: per-concurrency curves, per-role table, ratios, and a `comparison` run |
| `../example/` | The facilitator's walkthrough of the same analysis on synthetic sample data, plus annotated manifests |

Stations: **station-1** = team-1 (round 1) + team-2 (round 2); **station-2** = team-3 + team-4.

## Step by step

### 0. Before you start (once per team)
```bash
export TEAM=team-1                              # your team namespace
oc project $TEAM
# Team MaaS key (one member creates it; it binds to the team subscription workshop-$TEAM)
KEY=$(curl -sk -X POST https://maas.apps.ocp.paladinaura.com/maas-api/v1/api-keys \
        -H "Authorization: Bearer $(oc whoami -t)" -H "Content-Type: application/json" \
        -d "{\"name\":\"$TEAM-lab3\",\"subscription\":\"workshop-$TEAM\",\"expiresIn\":\"7d\"}" | jq -r .key)
oc create secret generic maas-api-key -n $TEAM --from-literal=api-key="$KEY"
```

### 1. Round 1, aggregated (team-1 / team-3)
```bash
solution/run_round.sh --team $TEAM --config aggregated
```
What it does, and what you should see:

| Phase | Expected |
|---|---|
| Free the station (deletes any Lab 3 model in the partner namespace) | a few seconds |
| `oc apply -k overlays/teams/$TEAM/aggregated` + MaaSModelRef | immediate |
| Pods scheduled on the station's 2 nodes | < 1 min (Pending longer = station still occupied, see Troubleshooting) |
| Weights load from the `gemma-cache` PVC + CUDA graph capture | **~4–8 min** until `Ready=True` |
| MaaS smoke test (one chat completion with the team key) | HTTP 200 |
| guidellm sweep, concurrency 1/4/8/16, ~1500 in / ~1500 out tokens | ~12–16 min |
| `log_to_mlflow.py` | run `aggregated` in experiment `serving-benchmarks`, workspace `$TEAM` |

### 2. Round 2, prefill/decode (team-2 / team-4, same GPUs)
```bash
solution/run_round.sh --team $TEAM --config pd
```
- The script deletes the partner's `gemma-agg`, then deploys `gemma-pd`, which gives 1 prefill pod and 1 decode pod.
- **Ready time** is similar (~4–8 min). Each pod loads the full model.
- The decode pod has two containers: vLLM plus the llm-d routing sidecar.
- It logs run `pd-split` in the team's workspace.

### 3. Analysis (both teams)
Open `analysis_solution.ipynb`, set `LAB3_TEAM`, and run it. It reads both workspaces of the station,
plots the four panels, builds the per-role table, and logs a `comparison` run with the ratios.
```bash
python check.py --team $TEAM        # passes when both runs exist with the required metrics
```

## Expected result shapes on these A100 nodes
(See `../example/` for a plot. Your absolute numbers will differ; the shapes shouldn't.)
- **Decode time / TPOT:**
  - At concurrency 1, the split is the same or slightly better.
  - From concurrency 4 up, `aggregated` TPOT climbs, and p95 much faster than p50, because other requests' prefills stall the token stream.
  - `pd-split` TPOT stays flatter. Expect a decode-time ratio of roughly 0.7–0.9 at p50 and better at p95.
- **Prefill time:** moves to `role=prefill` and is a bit lower, with no decode steps competing for the GPU.
- **TTFT:** **worse with P/D at every concurrency** (roughly +0.4–1 s), because of the KV-cache hop over TCP between the two nodes. That's the accepted trade-off.
- **Output tokens/s:** roughly equal; both configs use 2 GPUs.

If your decode numbers **don't** improve, check `UCX_PROTO_INFO` output in the pod logs: KV transfer must actually happen. Also check that the EPP routed through the P/D profile; the Grafana llm-d P/D dashboard shows load on both pod roles.

## Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| Pods `Pending`, event `Insufficient nvidia.com/gpu` | The station is still occupied: the partner's model, or your other config | `run_round.sh` frees it. By hand: `oc delete llminferenceservice --all -n <partner-team>` (allowed by Role `lab3-station-handover`) |
| Pods `Pending`, event `untolerated taint nvidia.com/gpu` | The manifest lost its toleration | Use the overlays from this repo; they carry `tolerations: nvidia.com/gpu Exists NoSchedule` |
| Pods `Pending`, `didn't match node affinity/selector` | Station label missing on nodes | Facilitator: `cluster-setup/cluster-a/scripts/label-gpu-nodes.sh` |
| P/D decode or prefill pod logs `NIXL` / `UCX` errors, requests hang after prefill | KV transfer can't connect between pods | Check that both pods have `VLLM_NIXL_SIDE_CHANNEL_HOST` = pod IP and `UCX_TLS=tcp,cuda_copy`. Check pod-to-pod connectivity between the two station nodes |
| `401` from the model URL | Missing or invalid key, or a key bound to the wrong subscription | Create the key with `"subscription":"workshop-$TEAM"` and send `Authorization: Bearer $KEY` |
| `403` | Your user or group isn't in the team's MaaSAuthPolicy | Facilitator checks `MaaSAuthPolicy workshop-team-N` |
| `429` during the sweep | The team's token budget per minute was exceeded | Expected under heavy load. Lower the concurrency or ask the facilitator to raise `tokenRateLimits` in `MaaSSubscription workshop-team-N` |
| Benchmark run lacks `decode_time_s_*` (only client metrics) | Thanos query failed or the window didn't match | Client-side TPOT/ITL still tell the decode story. Check that SA `benchmark` has `view` in the team namespace |
| `Ready` takes > 15 min | Weights not in the cache PVC | Facilitator: check the `gemma-download` Job in `lab3-stations` |

## How the station handover works
- Both teams of a station use their own namespace (`team-1` / `team-2`), but the **same 2 GPU nodes**.
- `run_round.sh` deletes the other config in its own namespace and any Lab 3 model in the **partner** namespace. Role `lab3-station-handover` makes that allowed.
- `check.py` and the analysis notebook look in the partner's workspace for the config the team didn't run. Partners get MLflow view access on each other's namespace through the same setup.
