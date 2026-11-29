# PARKED: Agentic part (A = RHOAI 3.4 GPU cluster, B = RHOAI 3.5 SNO)

**Status:** parked by request on 2026-11-24. Decisions so far:
- Hybrid stack: the OGX Responses API in the showcase notebook, plus a LangGraph agentic-starter-kits app as the deployed agent.
- Supported registry pieces only, no Kagenti.
- Keycloak per-tool access control from **B's Keycloak, new realm**.
- **Postgres on B.** A's MetalLB pool `10.241.0.200-210` is private and unreachable from B (AWS), so only A's public `*.apps` routes cross between the clusters.

**Cluster B facts:**
- OCP 4.20.46 SNO on a g6.8xlarge: 32 vCPU / 124 GiB, about 4% CPU and 25% memory in use, 1× L4, which serves `llama-32-3b-instruct` in `my-first-model`.
- RHOAI 3.5.3. `ogx`, `mlflowoperator`, `mcplifecycleoperator` and `aigateway` are not enabled.
- Authorino 1.4.4 standalone, RHBK 26.4 with a running Keycloak. No RHCL and no Service Mesh 3.
- Catalog: `rhcl-operator` stable-1.5 = v1.5.0, `mcp-gateway` preview = v0.7.1 (`mcp.kuadrant.io/v1alpha1`, field `prefix`), `servicemeshoperator3` v3.5.0. Storage class `gp3-csi`.
- Credentials are in the repo file `cluster-b-credentials` (add it to `.gitignore`). Kubeconfig: `/tmp/kubeconfig-cluster-b`.

**Research findings:**
- **OGX** = renamed Llama Stack. DSC component `ogx`, CR `OGXServer` (`ogx.io/v1beta1`), needs PostgreSQL. Clients use the `openai` SDK at `/v1`. The Responses API is GA in 3.5, everything else in OGX is Tech Preview. Safety/FMS is deprecated in favor of NeMo Guardrails.
- **MCP Gateway** = Red Hat Connectivity Link / Kuadrant: `MCPGatewayExtension`, `MCPServerRegistration`, AuthPolicy CEL over `x-mcp-toolname`, `RateLimitPolicy`.
- **MaaS:** `MaaSModelRef` / `MaaSAuthPolicy` / `MaaSSubscription`.
- **MLflow:** workspace = namespace, `mlflow-integration` ClusterRole, URI ends in `/mlflow`.
- **EvalHub** (GA in 3.5) + IBM CLEAR.

**Placement:**
- **A:** Qwen3-30B-A3B ×2 via MaaS (edge Route `maas.apps.ocp.paladinaura.com` → `maas-default-gateway`), MaaS subscriptions `workshop-ops` (high) and `workshop-viewers` (low), MinIO bucket for MLflow artifacts, Model Registry.
- **B:** enable `ogx`, `mlflowoperator` and `mcplifecycleoperator`; Service Mesh 3 + RHCL 1.5 + mcp-gateway 0.7.1; Keycloak realm `workshop`; Postgres + pgvector (DBs `ogx`, `vectors`, `incidents`, `mlflow`); MLflow (artifacts → MinIO on A); EvalHub; OGXServer (inference → MaaS on A, inline embeddings); MCP servers (OpenShift MCP from the catalog, PG Airman → incidents, custom FastMCP `ops-api` + mock ticket API + Model Registry on A); the LangGraph agent; and the scenario (an InferenceService requesting 2 GPUs stays Pending). Fallback LLM is the L4 llama-3.2-3b.

**Demo: "MLOps Platform Assistant"**
- **Showcase notebook levels:**
  1. function tool round trip
  2. RAG with `file_search`
  3. MCP gateway tools
  4. autonomous triage that opens an incident
  5. governance (bob: tool hidden, 403, MaaS 429)
  6. MLflow traces
- **Deployed agent:** LangGraph + `langchain-mcp-adapters` + OGX vector search, with MLflow autolog / LoggedModel / prompt registry. Lifecycle v1 → evals (`ToolCallCorrectness`, `RetrievalGroundedness`, `Guidelines`; optional EvalHub CLEAR) → v2 → promote and roll back through Git and ArgoCD.

**Phases:**
0. Facts and pinning
1. A: model + MaaS + MinIO
2. B: operators, DSC, MLflow, EvalHub, Postgres, Keycloak
3. MCP servers + gateway
4. OGX + knowledge + scenario
5. Showcase notebook
6. Deployed agent + lifecycle

**Risks:**
- Tech Preview APIs.
- RHCL 1.5 vs. Authorino 1.4.4 on B.
- Cross-cloud dependency (fallback: L4 model + recorded video).
- Only scale down the POC lanes you agree to.
