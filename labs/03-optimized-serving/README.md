# Lab 3: Optimized serving with KServe/llm-d + MaaS vs. standard vLLM (teams, ~50 min)

## Goal
Deploy a 31B model (`RedHatAI/gemma-4-31B-it-FP8-dynamic`) the "platform way": `LLMInferenceService` with the llm-d router, published through **MaaS**. Then measure how two serving topologies behave under an arbiter-shaped workload, using the **same two GPUs** for both:

| Round | Team | Config | Topology |
|---|---|---|---|
| 1 | team A of the station | `aggregated` (`gemma-agg`) | 2 replicas. Every pod does prefill **and** decode. The llm-d EPP balances load with prefix-cache awareness |
| 2 | team B of the station | `pd-split` (`gemma-pd`) | 1 **prefill** pod + 1 **decode** pod. The KV cache moves prefill → decode over NIXL/UCX |

**What we measure:** where the time goes, split into **prefill time** and above all **decode time**: server-side per pod role from the vLLM histograms, plus client-side TPOT/ITL from guidellm. The headline question is: *does taking prefill off the decode GPU make decoding faster and steadier under load?*
- TTFT on the split is **expected to be worse** on our A100 nodes, because the KV cache crosses nodes over TCP. We record it and treat it as the accepted trade-off (see "What to expect on A100s").
- Every result goes into MLflow (`serving-benchmarks`, workspace = your team namespace), where you compare them.

## Expected result
- `oc get llminferenceservice -n team-N` shows your config `READY=True`. `oc get maasmodelref -n team-N` shows `Ready`.
- `curl https://maas-gateway-team-N.apps.ocp.paladinaura.com/team-N/gemma-agg/v1/chat/completions` with the team key answers. Without the key you get **401**.
- MLflow → workspace `team-N` → experiment `serving-benchmarks` has runs **`aggregated`** and **`pd-split`**. Each has, per concurrency step (1, 4, 8, 16):
  - **server-side** `decode_time_s_p50/p95`, `prefill_time_s_p50/p95`, `queue_time_s_*` and `server_tpot_ms_*`, plus per role (`role.prefill.*`, `role.decode.*`, `role.both.*`), from Thanos
  - **client-side** `tpot_ms_*`, `itl_ms_*`, `ttft_ms_*` and `output_tokens_per_s` from guidellm
  - the raw `guidellm/benchmarks.json` artifact
- A `comparison` run with the decode/prefill/TTFT plots and the pd/agg ratios (from `analysis.ipynb`). The headline is `pd_vs_agg_decode_time_s_p50` < 1.
- `python check.py --team team-N` prints `PASS`.

## Stations and teams
| Station | GPU nodes (label `workshop.redhat.com/gpu-role`) | Round 1 (aggregated) | Round 2 (pd-split) |
|---|---|---|---|
| station-1 | `ocp-gpu-worker-2`, `-3` (`station-1`) | team-1 | team-2 |
| station-2 | `ocp-gpu-worker-4`, `-5` (`station-2`) | team-3 | team-4 |

`workshop-models/gemma-plain-vllm` on the flex GPU (`ocp-gpu-worker-1`) is the **standard vLLM** baseline that facilitators run.

Each team namespace has `ResourceQuota requests.nvidia.com/gpu=2` and a `benchmark` ServiceAccount with MLflow access (tenants chart). Gemma is pre-cached on the PVC `gemma-cache` (`cluster-setup/cluster-a/lab3-stations`).

## Steps

### 0. Team setup (5 min, one person per team)
Create the team MaaS key. Your OpenShift token proves you are in `workshop-team-N`, and the key is bound to subscription `workshop-team-N`:
```bash
export MAAS_URL=https://maas.apps.ocp.paladinaura.com TEAM=team-1   # MAAS_URL = key API only
export MODEL_HOST=https://maas-gateway-$TEAM.apps.ocp.paladinaura.com    # team model gateway
KEY=$(curl -sk -X POST "$MAAS_URL/maas-api/v1/api-keys" -H "Authorization: Bearer $(oc whoami -t)" \
  -H 'Content-Type: application/json' -d "{\"name\":\"$TEAM-lab3\",\"subscription\":\"workshop-$TEAM\",\"expiresIn\":\"7d\"}" | jq -r .key)
oc -n $TEAM create secret generic maas-api-key --from-literal=api-key="$KEY"
```

### 1. Walkthrough: standard vLLM vs. KServe/llm-d + MaaS (facilitator, 5 min)
Compare `manifests/plain-vllm/deployment.yaml` with `manifests/llmisvc-aggregated/llmisvc.yaml`:

| | Plain vLLM `Deployment` | `LLMInferenceService` (KServe + llm-d) + MaaS |
|---|---|---|
| What you write | Deployment, Service, probes, volumes, Route, auth: all by hand | One CR. Platform templates (`v3-5-0-kserve-config-llm-*`) fill in probes, TLS, security context, the vLLM command |
| Routing across replicas | kube-proxy round robin, blind to load | **llm-d EPP**: scores pods by prefix-cache hits, KV-cache usage and queue depth |
| Prefill/decode disaggregation | Not possible | `spec.prefill` + NIXL KV transfer + routing sidecar |
| Exposure | In-cluster Service (or a Route with no auth) | Gateway API route on the team's own `team-gateway` (POC pattern), protected via `MaaSModelRef` |
| AuthN/Z | None | MaaS API keys (`sk-oai-…`), `MaaSAuthPolicy` (who), Authorino |
| Budgets | None | `MaaSSubscription` token rate limits (per minute), usage metering |
| Model artifact | Whatever you mount | `spec.model.uri` (`hf://`, `pvc://`, `oci://`), storage initializer |
| Observability | vLLM `/metrics` only if you scrape it | vLLM + EPP metrics, Gateway/MaaS token metrics, tracing config (`llm-tracing`) |
| Lifecycle | `kubectl rollout` | Managed by the KServe controller: status conditions (`MainWorkloadReady`, `RouterReady`, `SchedulerWorkloadReady`, …) |

### 2. Round 1, team A: aggregated (20 min)
Exercise: fill the TODOs in `exercise/llmisvc-aggregated.yaml` (replicas, gateway, station label, prefix caching). Then:
```bash
oc apply -n $TEAM -f exercise/llmisvc-aggregated.yaml -f manifests/maas/aggregated/maasmodelref.yaml
oc -n $TEAM get llminferenceservice gemma-agg -w      # Ready after ~5-12 min (weights load from NFS)
```
Reference or shortcut (GitOps overlay, complete):
```bash
oc apply -k overlays/teams/$TEAM/aggregated
```
Smoke test through MaaS:
```bash
curl -sk $MODEL_HOST/$TEAM/gemma-agg/v1/chat/completions -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' -d '{"model":"gemma-4-31b","messages":[{"role":"user","content":"hi"}]}'
```
Benchmark. guidellm runs a **decode-heavy** concurrency sweep `[1,4,8,16]`, with about 1500 prompt tokens and about 1500 output tokens per request, capped at 48 requests or 4 minutes per level (about 15 min in total).
- `log_to_mlflow.py` then queries Thanos (tenancy port 9092, `namespace=$TEAM`) for the vLLM `request_prefill_time`, `request_decode_time`, `request_queue_time` and `time_per_output_token` histograms over the benchmark window, split by `llm_isvc_role`.
- It logs everything as run `aggregated`:
```bash
solution/run_round.sh --team $TEAM --config aggregated      # deploy (idempotent) + wait + benchmark + log
```
Or do the benchmark by hand. `benchmark/job.yaml` is a template:
```bash
oc -n $TEAM create configmap lab3-benchmark-scripts --from-file=benchmark/log_to_mlflow.py
sed -e "s|\${TEAM}|$TEAM|g; s|\${CONFIG}|aggregated|g; s|\${STATION}|station-1|g" \
    -e "s|\${LLMISVC}|gemma-agg|g; s|\${TARGET}|$MODEL_HOST/$TEAM/gemma-agg|g; s|\${STREAMS}|[1,4,8,16]|g" benchmark/job.yaml | oc create -f -
```
While it runs, open **Grafana** (llm-d P/D dashboard) and watch prefill vs. decode time per role, KV-cache usage, queue depth, and how the EPP spreads requests across the 2 pods.

Optional end-to-end check: `solution/run_round.sh --team $TEAM --config aggregated --k6` deploys arbiter in your team namespace against `gemma-agg` and runs a k6 ramp. arbiter's 3-step traces land in MLflow experiment `arbiter-lab3`.

### 3. Round 2, team B: prefill/decode split (20 min)
The station only has 2 GPUs, so team A's `gemma-agg` has to go first. `run_round.sh` deletes it for you: station partners hold the `lab3-station-handover` Role in each other's namespace.

Exercise: fill the TODOs in `exercise/llmisvc-pd.yaml`. There are 3 of them: the disaggregation field, the KV role of each side, and the station label. Then:
```bash
oc -n <partner-team> delete llminferenceservice gemma-agg   # free the GPUs (tell team A first!)
oc apply -n $TEAM -f exercise/llmisvc-pd.yaml -f manifests/maas/pd/maasmodelref.yaml
```
Reference: `oc apply -k overlays/teams/$TEAM/pd`. Or run everything with:
```bash
solution/run_round.sh --team $TEAM --config pd
```
Check the topology: `oc -n $TEAM get pods -o wide -l app.kubernetes.io/name=gemma-pd` should show 2 pods on 2 different station nodes. The decode pod runs an extra `llm-d-routing-sidecar` (`pd-sidecar --kv-connector=nixlv2`).

### 4. Analysis, both teams (10 min)
Open `analysis.ipynb` and set `LAB3_TEAM`. It reads runs from your workspace **and** your station partner's, because each team ran one round. Fill the 3 TODOs and log the `comparison` run. The reference is `solution/analysis_solution.ipynb`. Discuss the three questions at the end of the notebook.

## What to expect on A100s (read before drawing conclusions)
**H100 is not available for this workshop.** Every station is two single-GPU A100 nodes with no RDMA.
- **Prefill and decode are on different nodes.** In `pd-split`, every request's KV cache (about 1500 prompt tokens) crosses the network over **TCP** (`UCX_TLS=tcp,cuda_copy`, NIXL). That transfer lands in **TTFT**, so expect TTFT to be **worse** than `aggregated`. We accept that and don't optimize for it.
- **Decode is where the split should pay off.** The decode pod never runs another request's prefill, so its batches aren't interrupted by long prefill steps. Compare `decode_time_s_p50/p95` and `server_tpot_ms_*` (server side) with `tpot_ms_*` / `itl_ms_*` (client side) as concurrency grows. The p95 shows the gain most clearly.
- **Prefill time per role:** in `pd-split`, `role.prefill.prefill_time_s_*` is the real prefill on the prefill pod. `role.decode.prefill_time_s_*` is small, because the decode pod only receives the KV cache. In `aggregated`, every pod (`role.both`) does both.
- **FP8 on A100:** A100 has no FP8 tensor cores, so the FP8 checkpoint runs as **weight-only FP8**. It saves memory (more KV-cache room for decode), not compute.

## Stretch: speculative decoding (Eagle3)
`RedHatAI/gemma-4-31B-it-speculator.eagle3` is pre-cached inside the model directory on the PVC (`/mnt/models/eagle3`). Add the following to the `gemma-agg` container args, redeploy, and benchmark as run `aggregated-eagle3` (`run_round.sh` → edit `RUN_NAME`, or set the `config` tag manually):
```yaml
- --speculative-config
- '{"method":"eagle3","model":"/mnt/models/eagle3","num_speculative_tokens":3}'
```
Speculative decoding helps ITL on a single GPU and works on A100. Note that the template wraps vLLM args in `eval`, so keep the JSON in single quotes, exactly as shown.

## Check
```bash
python check.py --team $TEAM
```
`PASS` means both `aggregated` and `pd-split` runs exist with TPOT/ITL/throughput metrics. It warns if the server-side prefill/decode times are missing, and prints a decode-first side-by-side table.

## Files
| Path | What |
|---|---|
| `manifests/` | complete manifests (the reference solution, used by GitOps and `run_round.sh`) |
| `exercise/` | the same manifests with TODOs |
| `overlays/teams/team-N/{aggregated,pd}` | per-team overlays = namespace + station component + `a100` component |
| `overlays/stations/*`, `overlays/a100` | kustomize Components (node placement, UCX over TCP) |
| `benchmark/job.yaml`, `benchmark/log_to_mlflow.py` | guidellm Job (initContainers) + Thanos prefill/decode metrics + MLflow logger (main container) |
| `benchmark/k6/` | arbiter-on-team-model + k6 load Job (optional) |
| `solution/` | `run_round.sh`, `analysis_solution.ipynb` |
| `check.py` | completion check |

## Worked example (facilitator demo)
Before starting, the facilitator walks through [`example/`](example/README.md): an offline analysis of sample aggregated vs prefill/decode results plus an annotated walkthrough of both manifests. The complete reference answer is in [`solution/`](solution/README.md).
