# Lab 1: Prompt crafting and iteration (45 min)

## Goal
Improve arbiter's prompts in a **measurable** way:
- read a full LLM-pipeline trace and the token usage of each step,
- use **system vs. user** prompt patterns: role, rules and output format in the system prompt, request data in the user prompt,
- make the `analyze` step return valid JSON reliably, harden the `review` step's security rules, and explore temperature,
- record every variant as an **MLflow run** (params, prompt text, scores) and compare them.

## Expected result
In MLflow, experiment **arbiter** in your workspace:
- **Traces:** `k8s_manifest_pipeline` traces with `analyze` → `generate` → `review` spans, each with an autologged
  `Completions` span (messages, model, token usage).
- **Runs** tagged `lab=1`: `baseline`, `analyze-strict-json`, `review-hardened`, `temp-0.0`, `temp-0.9` and `best-combined`. Each has:
  - params `variant`, `temperature`, `overridden_prompts`,
  - metrics `is_valid_yaml/mean`, `has_resource_limits/mean`, `has_security_context/mean`, `analyze_json_valid_rate`,
  - artifacts `prompts/<prompt-name>.txt` with the prompt text that was tried,
  - an evaluation table whose rows link to their traces.
- `~/lab1_best_prompts.json`, holding your winning prompts. Lab 2 registers them as new versions.

![Comparing Lab 1 runs](../../docs/img/lab1-compare.png)

## Steps
1. Open `lab1.ipynb`, run the bootstrap cells and **Step 1** (one arbiter request, in-process).
2. **Step 2:** inspect the trace in the notebook and in the MLflow UI. Fill in the TODO that ranks the LLM calls by input tokens.
3. **Step 3:** run the baseline variant.
4. **Step 4a/4b/4c:** write the TODO prompts and temperature runs. Templates use MLflow `{{variable}}` syntax.
5. **Step 5:** compare runs (`prompt_lab.compare_runs()` and the MLflow **Compare** view), then save the winner with `prompt_lab.save_best`.

How variants work: `ARBITER_PROMPT_SOURCE=code` makes arbiter read the prompt constants in `app/prompts.py` at call time.
`run_variant(..., overrides={"REVIEW_SYSTEM_PROMPT": text})` swaps a constant only for the duration of that run.

## Check
```bash
python labs/01-prompt-engineering/check.py
```
Passes when experiment `arbiter` has pipeline traces and at least 2 `lab=1` runs with all three quick-scorer metrics, one of which overrides a prompt.

## Reference solution
`solution/lab1_solution.ipynb` has the filled-in prompts (strict-JSON analyze, hardened review).

## Worked example (facilitator demo)
Before starting, the facilitator walks through [`example/`](example/README.md), a short, fully worked demo of the same technique on a different case. A complete reference answer for this lab is in [`solution/`](solution/README.md).
