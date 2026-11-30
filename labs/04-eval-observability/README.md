# Lab 4: Evaluation pipelines + observability (~55 min, individual)

## Goal
Treat arbiter's prompts like code: **evaluate** them against a versioned dataset, **automate** the comparison
and promotion in a pipeline, add a **standard benchmark** for the model, and **observe** the whole thing
through metrics, dashboards and traces.

| Part | What | Tooling | Time |
|---|---|---|---|
| A | Evaluate arbiter with `staging` vs `production` prompts | MLflow GenAI eval through `llm_evaluation`, MLflow datasets, LLM-as-judge | 20 min |
| B | Prompt-CI pipeline: eval → gate → promote | Data Science Pipelines (KFP v2), MLflow Prompt Registry | 15 min |
| C | Standard benchmark on the shared model | TrustyAI `LMEvalJob` (offline), results → MLflow | 10 min |
| D | Observability tour | Grafana, Prometheus (PromQL), MLflow traces | 10 min |

## Expected result
- **MLflow, experiment `arbiter-eval`:**
  - runs `eval-staging` and `eval-production`, each with about 11 metrics (`is_valid_yaml/mean`, `k8s_manifest_quality/mean`, …), an `.xlsx` report artifact, and one trace per row (the full arbiter pipeline)
  - runs `kfp-staging`, `kfp-production`, `kfp-gate` (with tag `gate.passed`), and `kfp-promote` if the gate passed
  - a run `lmeval-arbiter-model-ifeval` with `ifeval.*` metrics
- **Prompt Registry:** if the gate passed, `production` now points at the versions that were behind `staging`. Check `promoted_versions.json` on the `kfp-promote` run.
- **Pipelines UI** (RHOAI dashboard → *Data science pipelines* → *Runs*): a green `arbiter-prompt-ci` run. The promote step is skipped when the gate fails.
- **Grafana:** *Workshop · vLLM overview* shows the TTFT, ITL and throughput spikes that your evaluation caused on `workshop-models/qwen3-30b`.

## Before you start
- Labs 0–2 are done: `~/.maas/api-key` exists, and the Secret `maas-api-key` is in your namespace.
- Lab 2 created the prompt aliases `staging` and `production`. If not, the notebook's safety-net cell creates them.
- Your workbench uses the workshop requirements (`labs/requirements.txt`: arbiter@workshop, llm_evaluation@workshop, kfp).

## Steps

### A. The evaluation notebook (`lab4_eval.ipynb`)
1. Open `labs/04-eval-observability/lab4_eval.ipynb` and run the setup cell. It prints your MLflow workspace and a UI link.
2. Fill in the `# TODO` cells:
   - Create or merge the MLflow dataset `arbiter_k8s_manifests_v1` from `arbiter_eval.RECORDS`.
   - Combine the scorers: 7 code scorers, `Correctness` / `Safety` / `RelevanceToQuery`, and the `k8s_manifest_quality` judge. The judges call `qwen3-30b` through MaaS.
   - `eval_alias(alias)`: set `ARBITER_PROMPT_ALIAS`, call `prompt_store.clear_cache()`, then `llm_evaluation.evaluate(..., run_name=f"eval-{alias}", log_excel_to_mlflow=True)`.
   - The comparison table, with `delta = staging − production`.
3. In the MLflow UI, open both runs. Look at the **Evaluations** tab: per-row scores with judge rationales, and click a row to see its arbiter trace. Download the Excel artifact.

The reference is `solution/lab4_eval_solution.ipynb`.

### B. Prompt-CI pipeline (`pipeline/`)
```
load_dataset ─┬─> evaluate(staging)    ─┐
              └─> evaluate(production) ─┴─> gate ──(passed)──> promote staging → production
```
**Pipeline servers are per team.** Your team's server lives in `$PIPELINE_NAMESPACE` (e.g. `team-1`),
but every run logs to **your own** MLflow workspace through the pipeline parameter `mlflow_workspace`
(set to your namespace, e.g. `user3`). **Once per team**, one member stores a MaaS key in the team namespace:
`oc create secret generic maas-api-key -n $PIPELINE_NAMESPACE --from-file=api-key=$HOME/.maas/api-key`

1. Open `pipeline/arbiter_eval_pipeline.py` and fill in the three `TODO(lab)` spots:
   - **gate:** `compare_and_gate(candidate, baseline, thresholds={"is_valid_yaml/mean": min_valid_yaml}, must_not_regress=[no_regression_metric])`
   - **promote:** `mlflow.genai.load_prompt(f"prompts:/{name}@{from_alias}")` → `mlflow.genai.set_prompt_alias(name, alias=to_alias, version=src.version)`
   - **condition:** wrap the promote step in `with dsl.If(decision.output == True):`
2. Compile it with `python pipeline/compile.py`. That writes `pipeline/arbiter_eval_pipeline.yaml`.
3. Submit it with **one** of these:
   - **UI:** RHOAI dashboard → project **team-N** → *Data science pipelines* → *Import pipeline* (upload the YAML) → *Create run*, and set `mlflow_workspace` to your namespace.
   - **CLI:** `python solution/run_pipeline.py --package pipeline/arbiter_eval_pipeline.yaml --wait` (targets `$PIPELINE_NAMESPACE`, passes `mlflow_workspace=$WORKSHOP_NAMESPACE`)
4. Watch the run graph. Then check MLflow (runs `kfp-*`) and the prompt aliases (*Prompts* in the MLflow UI).
5. **Try it:** rerun with `--min-valid-yaml 1.01` to force a failing gate. The promote step is skipped and `kfp-gate` has `gate.passed=False`.

Solution: `solution/arbiter_eval_pipeline.py` (plus the pre-compiled `solution/arbiter_eval_pipeline.yaml`). `python solution/run_pipeline.py` compiles and submits it.

How it runs:
- Every step uses the `lab-runtime` image (`workshop-images/lab-runtime`, which has arbiter, llm_evaluation and labs/common).
- `OPENAI_API_KEY` comes from the Secret `maas-api-key` in the **team** namespace.
- MLflow auth uses the team's pipeline runner ServiceAccount (`pipeline-runner-dspa` in `team-N`, `MLFLOW_TRACKING_AUTH=kubernetes-namespaced`). The tenants chart binds it to MLflow in the team namespace and in each member's namespace.
- Caching is off, because prompts change behind the aliases.

### C. TrustyAI LMEvalJob (`lmeval/`)
Cluster A runs TrustyAI **offline** (`permitOnline: deny`). Datasets, the tokenizer and NLTK data are pre-staged in the
PVC `lmeval-data` in your namespace (see `cluster-setup/cluster-a/lmeval-datasets`).
1. Fill in the TODOs in `lmeval/lmevaljob.yaml`: the model name, the MaaS `.../v1/chat/completions` URL, the task `ifeval`, the PVC `lmeval-data`, and the Secret `maas-api-key`.
2. Run it:
   ```bash
   oc apply -f lmeval/lmevaljob.yaml
   oc get lmevaljob arbiter-model-ifeval -w      # Running → Complete (a few minutes; limit=100)
   oc get lmevaljob arbiter-model-ifeval -o jsonpath='{.status.results}' | jq '.results'
   ```
3. On 3.4, LMEvalJob doesn't write to MLflow, so copy the results over with `python lmeval/solution/lmeval_to_mlflow.py`. That logs `ifeval.prompt_level_strict_acc` and the other metrics, plus the raw JSON, into `arbiter-eval`.

Solution: `lmeval/solution/lmevaljob.yaml`.

Only **generate-until** tasks work against the chat-completions endpoint MaaS exposes. Loglikelihood tasks
(`arc_easy`, `hellaswag`, …) need a completions endpoint with logprobs.

### D. Observability tour
**Grafana** (folder *MLOps Workshop*):
| Dashboard | Use it for |
|---|---|
| *Workshop · vLLM overview* | TTFT / ITL / e2e latency quantiles, queue time, tokens/s, running vs. waiting requests, KV-cache usage, prefix-cache hit rate. Filter `namespace=workshop-models`, `isvc=qwen3-30b` |
| *Workshop · llm-d aggregated vs P/D* | Lab 3: load and latency by `llm_isvc_role` (`both` / `prefill` / `decode`) plus llm-d scheduler (EPP) metrics |
| *Workshop · MaaS usage* | Requests by response code at the MaaS gateway, tokens per model, Limitador token counts and 429s |

**Prometheus** (OpenShift console → *Observe* → *Metrics*, as a user with access to the namespace):
```promql
# p95 time-to-first-token of the shared model (seconds)
histogram_quantile(0.95, sum by (le) (rate(vllm:time_to_first_token_seconds_bucket{namespace="workshop-models", llm_isvc_name="qwen3-30b"}[5m])))

# p95 inter-token latency (seconds)
histogram_quantile(0.95, sum by (le) (rate(vllm:inter_token_latency_seconds_bucket{namespace="workshop-models", llm_isvc_name="qwen3-30b"}[5m])))

# generation throughput (tokens/s) and prompt throughput
sum(rate(vllm:generation_tokens_total{namespace="workshop-models"}[5m]))
sum(rate(vllm:prompt_tokens_total{namespace="workshop-models"}[5m]))

# requests running / queued per replica
sum by (pod) (vllm:num_requests_running{namespace="workshop-models"})
sum by (pod) (vllm:num_requests_waiting{namespace="workshop-models"})

# KV-cache utilisation per replica (0..1)
max by (pod) (vllm:kv_cache_usage_perc{namespace="workshop-models"})

# prefix-cache hit rate: arbiter's long, repeated system prompts should keep this high
sum(rate(vllm:prefix_cache_hits_total{namespace="workshop-models"}[5m])) / sum(rate(vllm:prefix_cache_queries_total{namespace="workshop-models"}[5m]))
```
Run the eval notebook again while watching these. The bursts line up with the judge calls.

**MLflow traces:** the last notebook section aggregates span durations per arbiter step
(`analyze` / `generate` / `review`) from the evaluation traces. Open a single trace in the UI to see the
`ChatCompletion` child spans with token usage. Compare `generate` (long output, so ITL-bound) with `analyze` (short output, so TTFT-bound).

## Check
```bash
python check.py               # parts A + C
python check.py --pipeline    # also require part B
```
`✔` on every line means you're done.

## Files
```
lab4_eval.ipynb                          exercise notebook (part A + D traces)
pipeline/arbiter_eval_pipeline.py        exercise pipeline (TODO(lab) spots)
pipeline/compile.py                      -> pipeline/arbiter_eval_pipeline.yaml
lmeval/lmevaljob.yaml                    exercise LMEvalJob
check.py
solution/lab4_eval_solution.ipynb
solution/arbiter_eval_pipeline.py        finished pipeline
solution/arbiter_eval_pipeline.yaml      pre-compiled IR (kfp 2.13)
solution/run_pipeline.py                 compile + submit to the team DSPA (`dspa` in $PIPELINE_NAMESPACE)
lmeval/solution/lmevaljob.yaml
lmeval/solution/lmeval_to_mlflow.py
```

## Worked example (facilitator demo)
Before starting, the facilitator walks through [`example/`](example/README.md), a short, fully worked demo of the same technique on a different case. A complete reference answer for this lab is in [`solution/`](solution/README.md).
