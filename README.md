# MLOps Enablement on OpenShift AI – 1-day workshop

A one-day workshop for an MLOps team of 5–15 people, scoped by the SOW (`SOW - RHOAI Workshop - for KD.pdf`):
- **Morning:** a high-level showcase.
- **Afternoon:** hands-on labs built on a real LLM app ([arbiter](https://github.com/Dorsivan/arbiter)) and an evaluation library ([evaluation_library](https://github.com/Dorsivan/evaluation_library), renamed `llm_evaluation` on the `workshop` branch). MLflow is used everywhere: traces, experiments, the prompt registry, datasets and evaluations.

## Agenda
| Time | Block |
|---|---|
| 09:00–09:30 | GenAIOps concepts: LLM mechanics, tokenization, context windows, model lifecycle |
| 09:30–10:15 | Platform and resources: GPUs, quotas, quantization, catalog/registry, multi-tenancy |
| 10:30–11:30 | Agents: tool calling, RAG, MCP Gateway, AgentOps (plan parked: `docs/plans/agentic-part.md`) |
| 11:30–12:00 | Guardrails and GenAI security |
| 12:00–12:30 | Platform operations and air-gap; fine-tuning, pipelines, Feast, GitOps overview; RHOAI vs. LiteLLM |
| 13:15–14:00 | **Lab 1**: Prompt crafting and iteration (MLflow tracing and experiments) |
| 14:00–14:45 | **Lab 2**: Integrated prompt management (MLflow Prompt Registry, aliases, promote and roll back) |
| 15:00–15:50 | **Lab 3**: Optimized serving: KServe/llm-d + MaaS vs. standard vLLM, aggregated vs. prefill/decode (teams) |
| 15:50–16:45 | **Lab 4**: Evaluation pipelines (llm_evaluation + KFP gate/promote, TrustyAI LMEval) + observability (Grafana, Prometheus, traces) |

## Repo map
| Path | What |
|---|---|
| `labs/` | Lab guides, exercise notebooks, a `solution/` and `check.py` per lab, shared code in `labs/common/` |
| `cluster-setup/cluster-a/` | Declarative setup for the lab cluster (kustomize + Helm, applied item by item with `scripts/apply.sh`). **Start with its README** |
| `docs/labs/conventions.md` | Names, URLs, env vars and interfaces shared by everything (the source of truth) |
| `docs/labs/cluster-facts.md` | Verified facts about clusters A and B, plus items still to verify |
| `docs/plans/agentic-part.md` | Parked plan for the agentic showcase (RHOAI 3.5 cluster B) |

## Clusters
- **A** (`api.ocp.paladinaura.com`, RHOAI 3.4, 6× A100): labs, shared models, MaaS, MLflow.
- **B** (`api.ocp.ktthc.sandbox1766.opentlc.com`, RHOAI 3.5 SNO): the agentic showcase (parked). Credentials stay local (git-ignored).
