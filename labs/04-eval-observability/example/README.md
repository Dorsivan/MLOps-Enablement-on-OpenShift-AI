# Lab 4 examples (facilitator demos)

Short worked examples shown **before** participants start Lab 4. The full answers are in `../solution/`.

| Example | Shows | How to run |
|---|---|---|
| `eval_example.ipynb` | A tiny `llm_evaluation` run: 3 records, 2 code scorers + 1 custom LLM judge. Results, traces and the Excel report land in MLflow | Open it in the workbench and run all cells (about 2–3 min) |
| `pipeline_example.py` / `.yaml` | The smallest eval pipeline: evaluate → gate, on the team pipeline server, logging to your MLflow workspace | `python solution/run_pipeline.py --package example/pipeline_example.yaml` |
| `observability.md` | 6 PromQL queries, what to look for in each Grafana dashboard, and how to read an MLflow trace | Follow along in the console, Grafana and MLflow |

**Prerequisites:** the same as the lab. `labs/00-setup` passed (MaaS key in `~/.maas/api-key`), and for the pipeline,
the Secret `maas-api-key` exists in your team namespace (`$PIPELINE_NAMESPACE`).

**Expected results:**
- **Notebook:** MLflow experiment `lab4-example` shows a run `example-eval` with metrics `is_valid_yaml/mean`, `has_resource_limits/mean`, `production_ready/mean`, plus 3 traces and an `.xlsx` artifact.
- **Pipeline:** two green steps in the team's pipeline UI. In your MLflow experiment `arbiter-eval`: run `example-kfp-staging` (metrics + Excel) and `example-kfp-gate` (`gate_passed` = 1 or 0).
