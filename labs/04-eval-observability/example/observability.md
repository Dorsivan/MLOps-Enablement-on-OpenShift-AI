# Lab 4 example: observability tour (facilitator demo)

Three places to look, in this order. Generate some load first, e.g. run `example/eval_example.ipynb`
or a few arbiter requests, so the graphs move.

## 1. Grafana: `https://workshop-grafana.apps.ocp.paladinaura.com` (folder "MLOps Workshop")
| Dashboard | Panel | What to point out |
|---|---|---|
| Workshop · vLLM overview | Running vs waiting requests | Waiting > 0 means the model is saturated, so requests queue (see "Queue time") |
| | Time to first token (TTFT) | User-perceived latency to the first token. It grows with prompt length and queueing |
| | Inter-token latency (ITL) | Decode speed (time per output token). It rises when many requests decode together |
| | Prefill vs decode time per request (p95) | Where a request's time goes. Arbiter's long outputs make decode dominate |
| | KV cache usage | Close to 100% means preemptions follow (see `vllm:num_preemptions_total`) |
| Workshop · MaaS usage | Requests/s by response code | 200 vs 401 (no key) vs 429 (token budget exceeded) |
| | Tokens/s per model | Prompt + generation tokens served through MaaS |
| Workshop · llm-d P/D (Lab 3) | prefill vs decode load | Same idea for the disaggregated Gemma deployments |

## 2. Prometheus queries (OpenShift console → Observe → Metrics, or Grafana Explore)
```promql
# 1. TTFT p95 per model (seconds)
histogram_quantile(0.95, sum by (le, llm_isvc_name) (rate(vllm:time_to_first_token_seconds_bucket{namespace="workshop-models"}[5m])))

# 2. Inter-token latency p50 (seconds per output token)
histogram_quantile(0.50, sum by (le, llm_isvc_name) (rate(vllm:inter_token_latency_seconds_bucket{namespace="workshop-models"}[5m])))

# 3. Prefill vs decode time per request, p95
histogram_quantile(0.95, sum by (le) (rate(vllm:request_prefill_time_seconds_bucket{namespace="workshop-models"}[5m])))
histogram_quantile(0.95, sum by (le) (rate(vllm:request_decode_time_seconds_bucket{namespace="workshop-models"}[5m])))

# 4. Throughput: generated tokens per second
sum by (llm_isvc_name) (rate(vllm:generation_tokens_total{namespace="workshop-models"}[5m]))

# 5. Saturation: running vs waiting requests
sum by (pod) (vllm:num_requests_running{namespace="workshop-models"})
sum by (pod) (vllm:num_requests_waiting{namespace="workshop-models"})

# 6. Prefix-cache hit rate (arbiter re-sends the same long system prompts, so expect a high rate)
sum(rate(vllm:prefix_cache_hits_total{namespace="workshop-models"}[5m]))
  / sum(rate(vllm:prefix_cache_queries_total{namespace="workshop-models"}[5m]))
```
Extra: MaaS rejections: `sum by (response_code) (rate(istio_requests_total{response_code=~"401|429"}[5m]))`.

## 3. MLflow traces: `https://rh-ai.apps.ocp.paladinaura.com/mlflow` (your workspace = your namespace)
- **Experiment `arbiter-eval` → Traces.** Open one evaluation row. The tree is `k8s_manifest_pipeline` → `analyze` / `generate` / `review` → `ChatCompletion`. Compare span durations: `generate` is usually the longest.
- **Span attributes:** token usage per LLM call, and the tags `arbiter.prompt_alias`, `arbiter.prompt.<name>` (which prompt version produced this trace).
- **Evaluation runs:** the `eval-staging` vs `eval-production` metrics side by side, plus the Excel report under the run's artifacts (`reports/`).
