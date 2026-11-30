# Lab 3: worked example (facilitator walkthrough)

This folder is what the facilitator shows before teams start. It needs **no GPU and no cluster**.

| File | What it is |
|---|---|
| `lab3_example.ipynb` | The Lab 3 analysis, run end to end on a bundled sample. Same code as `../solution/analysis_solution.ipynb`. Set `USE_SAMPLE = False` to read real runs from MLflow. |
| `sample_runs.json` | **Synthetic** results for `aggregated` and `pd-split` at concurrency 1/4/8/16 (`"synthetic": true`). The shapes match what we expect on 1× A100-80GB nodes without RDMA, but they are not a measurement. |
| `build_example_notebook.py` | Regenerates the notebook. |

Run it locally:
```bash
pip install pandas matplotlib jupyter
jupyter nbconvert --to notebook --execute lab3_example.ipynb --output /tmp/lab3_example_run.ipynb   # or open it in JupyterLab
```

## What the example shows (≈10 minutes)
1. **Decode table:** decode time per request and TPOT, server side (vLLM) vs. client side (guidellm).
2. **Four panels against concurrency:** decode time (p50/p95), TPOT, prefill time, and TTFT last.
3. **Per pod role at peak:** `role=both` in aggregated; `role=prefill` / `role=decode` in the split.
4. **P/D ÷ aggregated ratios** at peak load. Below 1.0 means P/D is better:

| metric | sample ratio | reading |
|---|---|---|
| decode_time_s_p50 | 0.78 | tokens stream ~20% faster per request under load |
| decode_time_s_p95 | 0.55 | the slowest streams improve most: no prefill interrupts |
| server_tpot_ms_p50 | 0.78 | same story, measured inside vLLM |
| prefill_time_s_p50 | 0.76 | prefill runs on its own pod, without decode steps mixed in |
| ttft_ms_p50 | **1.55** | the accepted cost: KV cache crosses nodes over TCP |
| output_tokens_per_s | 0.96 | same 2 GPUs, so about the same throughput |

## Annotated manifests: aggregated vs. prefill/decode
Both deploy `RedHatAI/gemma-4-31B-it-FP8-dynamic` (served as `gemma-4-31b`) from the pre-filled
`gemma-cache` PVC. The complete files are `../manifests/llmisvc-aggregated/llmisvc.yaml` and
`../manifests/llmisvc-pd/llmisvc.yaml`. Only the fields that matter are shown here.

### Round 1: `gemma-agg` (aggregated, 2 GPUs)
```yaml
apiVersion: serving.kserve.io/v1alpha2
kind: LLMInferenceService
metadata:
  name: gemma-agg
spec:
  baseRefs:                                   # reusable LLMInferenceServiceConfigs shipped with the platform
    - name: v3-5-0-kserve-config-llm-template        # the vLLM container (image, probes, `vllm serve /mnt/models`)
    - name: v3-5-0-kserve-config-llm-scheduler       # the llm-d endpoint picker (EPP)
    - name: v3-5-0-kserve-config-llm-router-route    # the HTTPRoute that publishes the model on a gateway
  model:
    name: gemma-4-31b                         # becomes --served-model-name (the "model" field in API calls)
    uri: pvc://gemma-cache/gemma-4-31b-it-fp8-dynamic   # weights pre-downloaded, so startup is minutes, not tens
  replicas: 2                                 # two identical vLLM pods; each does prefill AND decode
  router:
    gateway:
      refs: [...]                             # which Gateway publishes it (see "Gateway refs" below)
    route: {}                                 # let the controller create the HTTPRoute
    scheduler: {}                             # default llm-d EPP: prefix-cache + KV/queue-load aware routing
  template:                                   # a pod spec for the vLLM pods
    nodeSelector:
      workshop.redhat.com/gpu-role: station-1 # your station's 2 GPU nodes (set by overlays/stations/station-N)
    tolerations:                              # GPU nodes are tainted nvidia.com/gpu=present:NoSchedule,
      - {key: nvidia.com/gpu, operator: Exists, effect: NoSchedule}   # so GPU pods must tolerate it
    containers:
      - name: main
        args: [--max-model-len, "16384", --max-num-seqs, "32", --gpu-memory-utilization, "0.92",
               --enable-prefix-caching, --enable-force-include-usage, --enable-prompt-tokens-details]
        resources: {limits: {nvidia.com/gpu: "1"}}   # 1 A100 per pod
```

### Round 2: `gemma-pd` (prefill/decode split, still 2 GPUs)
What changes compared with round 1:
```yaml
spec:
  baseRefs:
    - name: v3-5-0-kserve-config-llm-decode-template    # decode pool + llm-d routing sidecar (pd-sidecar, nixlv2)
    - name: v3-5-0-kserve-config-llm-prefill-template   # template for the spec.prefill pool
    - name: v3-5-0-kserve-config-llm-scheduler
    - name: v3-5-0-kserve-config-llm-router-route
  replicas: 1                     # the main pool is now the DECODE pool
  router:
    scheduler: {}                 # with spec.prefill present, the EPP runs its P/D profile:
                                  # pick a prefill pod, then a decode pod, and hand the KV cache over
  template:                       # decode pod
    containers:
      - name: main
        env:
          - name: VLLM_ADDITIONAL_ARGS              # this pod RECEIVES KV blocks
            value: "--kv_transfer_config '{\"kv_connector\":\"NixlConnector\",\"kv_role\":\"kv_consumer\"}'"
          - name: VLLM_NIXL_SIDE_CHANNEL_HOST       # NIXL advertises the pod IP to its peer
            valueFrom: {fieldRef: {fieldPath: status.podIP}}
          - {name: UCX_TLS, value: "tcp,cuda_copy"} # A100 nodes: 1 GPU each, no RDMA -> KV over TCP
          - {name: KSERVE_INFER_ROCE, value: "false"}
  prefill:                        # NEW: a separate pool that only does prefill
    replicas: 1
    template:
      containers:
        - name: main
          env:
            - name: VLLM_ADDITIONAL_ARGS            # this pod PRODUCES KV blocks
              value: "--kv_transfer_config '{\"kv_connector\":\"NixlConnector\",\"kv_role\":\"kv_producer\"}'"
            - {name: UCX_TLS, value: "tcp,cuda_copy"}
      # same nodeSelector + tolerations as the decode pod
```

**Why `UCX_TLS=tcp,cuda_copy` on this cluster:**
- Each A100 node has one GPU, so the prefill and decode pods always land on **different nodes**.
- There's no RDMA (RoCE/InfiniBand) between them, so UCX moves the KV cache **GPU → host → TCP → host → GPU**.
- That copy happens once per request, between prefill and the first decoded token. It's why TTFT rises while TPOT improves.
- On a multi-GPU node with NVLink, or with RDMA, you'd allow `cuda_ipc` / `rc` transports instead, and the hop shrinks dramatically.

**Gateway refs (how the model is published):**
- The workshop follows the same pattern as the cluster's existing MaaS models: each team namespace has its **own Gateway** plus an edge Route.
- The model answers at `https://maas-gateway-team-N.apps.ocp.paladinaura.com/team-N/<gemma-agg|gemma-pd>/v1`.
- A `MaaSModelRef` plus the team's `MaaSAuthPolicy`/`MaaSSubscription` make the maas-controller attach the auth and token-limit policies to the model's HTTPRoute. Requests then need a MaaS key (`sk-oai-…`) or an OpenShift token. Without one you get **401**, and above the team's token budget **429**.
- **Gateway conversion pending:** if `router.gateway.refs` in the manifests still says `maas-default-gateway`, the switch to per-team gateways hasn't landed yet. Use whatever URL `../README.md` gives.

**Plain vLLM (the "standard vLLM" baseline, `../manifests/plain-vllm/`):** the same model as a plain `Deployment` plus `Service`. Compared with the two configs above, it has:
- no EPP (no prefix-cache or load-aware routing)
- no P/D option
- no MaaS (no keys, no token limits, no usage metrics)
- no model lifecycle: you manage the image, probes and rollout yourself
