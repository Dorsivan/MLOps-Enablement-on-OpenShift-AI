# Lab 1 example: one prompt change, measured end to end

A short, fully worked demo (about 8 minutes) for the facilitator to run **before** participants start Lab 1.
It uses the same building blocks as the lab, on a different step, so it doesn't give away the exercise answers.

## What it demonstrates
**Scenario:** arbiter's `generate` step often omits health probes and the standard `app.kubernetes.io/*` labels.
The `review` step usually repairs that, which hides the problem and spends extra tokens.
The demo changes only the `generate` **system prompt** and measures the effect on the raw `generate` output.

1. Run one arbiter request in-process and read its trace and token usage per step.
2. Record a **baseline** MLflow run (params, prompt text, per-input table, mean metrics).
3. Replace `GENERATE_SYSTEM_PROMPT` with explicit, checkable rules: labels, liveness and readiness probes, requests and limits, API versions.
4. Record the **variant** the same way, then compare both runs.

## How to run
1. Open `example/lab1_example.ipynb` in a workbench, with the workshop environment loaded (`labs/00-setup` done).
2. Choose **Run All**. There are about 7 arbiter requests (one to read the trace, then 3 per variant), which takes a few minutes on the shared model.

The demo uses `ARBITER_PROMPT_SOURCE=code` and `prompt_lab.prompt_overrides`, so nothing is registered or deployed.

## Expected result (MLflow UI)
In experiment **arbiter** of your workspace, two runs tagged `lab=1-example`:

| Run | `raw_probes_rate` | `raw_std_labels_rate` | `raw_valid_yaml_rate` |
|---|---|---|---|
| `example-generate-baseline` | often 0.0–0.67 | often 0.0–0.67 | ~1.0 |
| `example-generate-explicit-rules` | ~1.0 | ~1.0 | ~1.0 |

With 3 inputs the numbers are noisy. The point is the method, not the exact values.

Each run has:
- params `variant`, `overridden_prompts`, `model`
- the artifacts `prompts/GENERATE_SYSTEM_PROMPT.txt` (variant only) and `per_input.json`, with one row per input and its trace id
- linked `k8s_manifest_pipeline` traces in the **Traces** tab. Compare the `generate` span output between the two runs.

The `lab=1-example` tag keeps these runs out of the Lab 1 check, which counts `lab=1` runs.
