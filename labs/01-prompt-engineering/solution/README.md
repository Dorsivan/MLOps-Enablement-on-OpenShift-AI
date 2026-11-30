# Lab 1 reference solution

`lab1_solution.ipynb` is the exercise notebook with every `# TODO` filled in, plus the reference answer to the
context-window question. **Run All** produces the same runs participants should end up with, so `check.py` passes.

## The answers
| Step | Answer | Why it works |
|---|---|---|
| 2: rank LLM calls | Keep the rows with `input_tokens`, sort descending, sum `total_tokens` | Only the autologged `Completions` spans carry token usage; the parent spans don't |
| 2: question | `review` is the biggest call. Its user prompt contains all of `generate`'s YAML, and it outputs the corrected YAML again | It pays for the manifests twice. It dominates cost and latency and is the first to hit the context limit |
| 4a: `analyze` system prompt | Exact JSON keys, the allowed `app_type` values, an allowed resource-kind list, rules (no Service for queue workers, CronJob for scheduled work, StatefulSet for databases), no fences or prose, one example | Rules and output format go in the **system** prompt; the request data stays in the user template. With JSON mode on, explicit keys and allowed values remove the remaining failure modes |
| 4b: `review` system prompt | Mandatory checklist: securityContext (`runAsNonRoot`, `drop: [ALL]`, no privilege escalation, read-only root FS, seccomp), requests **and** limits, probes, labels, no privileged/hostPath, secrets by reference. Keeps the 4-key JSON contract | The quick scorers check exactly these fields. Naming them turns "best practices" into checkable requirements |
| 4c: temperature | Two runs, `temp-0.0` and `temp-0.9`, both with `check_json=True` | Shows the variance trade-off: 0.0 is the most repeatable, and 0.9 tends to lower JSON validity and scores |
| 5: best combined | Strict analyze + hardened review at 0.2, then `save_best(...)` for Lab 2 | Writes `~/lab1_best_prompts.json`, which Lab 2 registers as new versions |

## Expected numbers (4 records per variant, Qwen3-30B-A3B)
These are typical ranges, not guarantees. With 4 records, one bad generation moves a mean by 0.25.

| Run | `analyze_json_valid_rate` | `is_valid_yaml/mean` | `has_resource_limits/mean` | `has_security_context/mean` |
|---|---|---|---|---|
| `baseline` | 0.8–1.0 | 0.75–1.0 | 0.5–1.0 | 0.5–1.0 |
| `analyze-strict-json` | 1.0 | 0.75–1.0 | similar to baseline | similar to baseline |
| `review-hardened` | n/a (not measured) | 0.75–1.0 | 0.75–1.0 | 0.75–1.0 |
| `temp-0.0` | ~1.0 | ≈ baseline | ≈ baseline | ≈ baseline |
| `temp-0.9` | 0.6–1.0 | can drop | can drop | can drop |
| `best-combined` | 1.0 | 0.75–1.0 | 0.75–1.0 | 0.75–1.0 |

The shared model runs vLLM with JSON mode (`response_format: json_object`) on `analyze` and `review`, so the baseline's
JSON validity is already high. The strict prompt mostly fixes *wrong* values (app type, resource kinds), not broken JSON.

## Check
```bash
python labs/01-prompt-engineering/check.py
```
It needs at least 2 `lab=1` runs carrying all three quick-scorer metrics, at least one of which overrides a prompt. The
solution produces 6.
