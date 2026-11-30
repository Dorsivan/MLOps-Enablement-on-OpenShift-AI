# Lab 4 – full solution

Everything here is the finished version of the lab. Every TODO is answered. All MLflow output lands in **your**
workspace (= your namespace, `$WORKSHOP_NAMESPACE`), experiment **`arbiter-eval`**.

| File | Part | What it does |
|---|---|---|
| `lab4_eval_solution.ipynb` | A | Builds the MLflow dataset `arbiter_k8s_manifests_v1` (15 records). Evaluates arbiter **in-process** with the 7 code scorers, Correctness/Safety/Relevance and the `k8s_manifest_quality` judge, once for prompt alias `staging` and once for `production`. Compares the two |
| `arbiter_eval_pipeline.py` + `.yaml` | B | KFP pipeline `arbiter-prompt-ci`: load dataset → evaluate staging ∥ evaluate production → gate → (passed) promote staging → production. The `.yaml` is the compiled package |
| `run_pipeline.py` | B | Compiles and submits the pipeline to your **team** pipeline server (`$PIPELINE_NAMESPACE`, DSPA `dspa`), passing `mlflow_workspace=$WORKSHOP_NAMESPACE`. `--wait` blocks until the run finishes |
| `../lmeval/solution/lmevaljob.yaml` | C | TrustyAI LMEvalJob: `ifeval` (100 prompts), offline from PVC `lmeval-data`, against `qwen3-30b` through MaaS, kept off GPU nodes |
| `../lmeval/solution/lmeval_to_mlflow.py` | C | Copies the finished job's `.status.results` into MLflow (run `lmeval-<job>`, tag `source=trustyai-lmeval`) |

## Run it
```bash
cd ~/MLOps-Enablement-on-OpenShift-AI/labs/04-eval-observability
# A: open solution/lab4_eval_solution.ipynb → Run All                       (~10–15 min: 2 × 15 arbiter runs + judges)
# B: one team member creates the MaaS key Secret in the team namespace, once:
oc create secret generic maas-api-key -n $PIPELINE_NAMESPACE --from-file=api-key=$HOME/.maas/api-key
python solution/run_pipeline.py --wait                                     # ~15–20 min
# C:
oc apply -n $WORKSHOP_NAMESPACE -f lmeval/solution/lmevaljob.yaml
oc get lmevaljob arbiter-model-ifeval -n $WORKSHOP_NAMESPACE -w            # → Complete (~5–10 min)
python lmeval/solution/lmeval_to_mlflow.py
python check.py --pipeline                                                 # all checks PASS
```

## Expected results (MLflow experiment `arbiter-eval`, your workspace)
| Run | Source | Must have |
|---|---|---|
| `eval-staging`, `eval-production` | notebook (part A) | metrics such as `is_valid_yaml/mean`, `has_resource_limits/mean`, `k8s_manifest_quality/mean`, plus an `.xlsx` report under `reports/` |
| `kfp-staging`, `kfp-production` | pipeline (part B) | same as above |
| `kfp-gate` | pipeline (part B) | the gate decision (passed / failed) and its reasons. If passed, the `production` alias of all 6 `arbiter-*` prompts now points at the former `staging` versions |
| `lmeval-arbiter-model-ifeval` | part C | tag `source=trustyai-lmeval`, metrics like `ifeval.prompt_level_strict_acc`, the raw JSON as an artifact |

Typical numbers with `qwen3-30b`: `is_valid_yaml/mean` ≈ 0.9–1.0, `has_resource_limits/mean` ≈ 0.7–1.0. Whether the
gate passes depends on the staging prompt you wrote in Lab 2. A failing gate is a valid outcome, because the pipeline simply
doesn't promote.

## How `check.py` validates
- **Part A:** for each alias, a run named `eval-<alias>` **or** `kfp-<alias>` exists, with metrics **and** an `.xlsx` artifact.
- **Part B** (`--pipeline`): a `kfp-gate` run exists.
- **Part C** (skip with `--skip-lmeval`): a run tagged `source=trustyai-lmeval` with metrics exists.

Exit code 0 means everything passed. Each failed check prints what is missing and which command produces it.

## Troubleshooting
| Symptom | Likely cause |
|---|---|
| Pipeline step fails with 401 against MaaS | Secret `maas-api-key` is missing in the **team** namespace, or the key expired. Recreate it |
| Runs appear in the team's workspace, not yours | `mlflow_workspace` wasn't passed. Use `run_pipeline.py`, which sets it |
| LMEvalJob stays Pending | The PVC `lmeval-data` isn't bound yet (the `lmeval-datasets` setup item), or the CPU workers are full |
| Judge scorers error with `base_url` | An MLflow client newer than 3.10 is mixed with the old library. Use the `workshop` branch of `llm_evaluation` (pinned to MLflow 3.10.x) |
