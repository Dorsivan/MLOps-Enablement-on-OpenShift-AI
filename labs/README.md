# Hands-on labs: MLOps for LLM applications on OpenShift AI

The afternoon labs follow one application from prompt to production: **arbiter**, an LLM service that turns a
natural-language description of an app into reviewed Kubernetes manifests (analyze → generate → review).
Every lab records its work in **MLflow** (traces, runs, prompts, datasets, evaluations).

| # | Lab | Format | Time | You will… |
|---|---|---|---|---|
| 0 | [Environment check](00-setup/README.md) | individual | 10 min | get a MaaS API key, call the shared model, record your first trace |
| 1 | [Prompt crafting and iteration](01-prompt-engineering/README.md) | individual | 45 min | read arbiter's traces, improve its prompts, score every variant as an MLflow run |
| 2 | [Integrated prompt management](02-prompt-management/README.md) | individual | 45 min | move prompts to the MLflow Prompt Registry, deploy arbiter, promote/roll back by alias |
| 3 | [Optimized serving: llm-d + MaaS vs. vLLM](03-optimized-serving/README.md) | teams | 50 min | deploy Gemma-4-31B aggregated vs. prefill/decode split, benchmark, compare in MLflow and Grafana |
| 4 | [Evaluation pipelines and observability](04-eval-observability/README.md) | individual | 55 min | evaluate arbiter with `llm_evaluation`, gate prompt promotion in a pipeline, run TrustyAI LMEval, read the dashboards |

Suggested schedule: 13:15 Lab 0+1 · 14:00 Lab 2 · 14:45 break · 15:00 Lab 3 · 15:50 Lab 4 · 16:45 wrap-up.

Every lab folder has the same layout:

```
README.md     Goal → Expected result → Steps → Check
labN.ipynb    the exercise; fill in the "# TODO" cells
solution/     a working reference (solution notebook + scripts/manifests)
check.py      verifies your result: exit code 0 = done
```

Stuck or short on time? Open the notebook in `solution/` and run it. It produces the same expected result.

## Prerequisites (prepared by the facilitators)
- A user `userN` in the workshop SSO, a namespace (Data Science Project) `userN` and a running workbench.
- Membership in group `workshop-participants`, which holds a MaaS subscription to the shared model `qwen3-30b`.
- For Lab 3, a team namespace `team-N` (see the team mapping below).

## Open your workbench
1. Open the OpenShift AI dashboard at `https://rh-ai.apps.ocp.paladinaura.com` and log in with **keycloak** as `userN`.
2. **Data Science Projects** → `userN` → **Workbenches** → open `lab-workbench`.
3. In JupyterLab open a terminal and clone this repository (if it isn't already there), then install the lab requirements:
   ```bash
   git clone -b workshop https://github.com/Dorsivan/MLOps-Enablement-on-OpenShift-AI.git
   pip install -r MLOps-Enablement-on-OpenShift-AI/labs/requirements.txt
   ```
4. Start with `labs/00-setup/check_env.ipynb`.

Every notebook starts with a bootstrap cell that adds `labs/` to `sys.path` and calls
`common.workshop_env.load_env()`. That cell sets the MaaS endpoint, the model, your MLflow workspace (your namespace)
and the experiment. All names and URLs are listed in [docs/labs/conventions.md](../docs/labs/conventions.md).

## Team mapping (Lab 3)
| Station | GPUs | Round 1 (aggregated) | Round 2 (prefill/decode) |
|---|---|---|---|
| station-1 | `ocp-gpu-worker-2`, `-3` | `team-1` | `team-2` |
| station-2 | `ocp-gpu-worker-4`, `-5` | `team-3` | `team-4` |

Teams have 3–4 participants. The facilitator assigns `userN` → `team-N` at the start of Lab 3.

## Shared code
| Module | Used in | What it does |
|---|---|---|
| `common/workshop_env.py` | all | env bootstrap, MaaS key self-service, MLflow setup |
| `common/prompt_lab.py` | 1, 2 | prompt overrides, `run_variant`, token-usage tables, Lab 1 → Lab 2 hand-off |
| `common/arbiter_eval.py` | 1, 4 | the `arbiter_k8s_manifests_v1` dataset (15 cases), code scorers, LLM judges, predict functions |
| `common/checks.py` | all `check.py` | pass/fail helpers |
