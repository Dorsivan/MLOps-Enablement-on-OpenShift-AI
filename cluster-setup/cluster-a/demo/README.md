# `workshop-demo`: reference workspace with every lab executed

A Data Science Project (and so an MLflow workspace) holding the **real results** of each lab's
`example/` and `solution/`, produced by running the notebooks headless against the live cluster.
Use it to show participants the expected end state of each lab, and as a regression check.

MLflow UI: `https://rh-ai.apps.ocp.paladinaura.com/mlflow`, workspace `workshop-demo`.

## What's in it
| MLflow experiment | Produced by |
|---|---|
| `workshop-setup` | Lab 0 solution (`check_env.ipynb`) |
| `arbiter` | Lab 1 example (runs tagged `lab=1-example`) and solution (`lab=1`), Lab 2 solution, and arbiter's own traces |
| `prompt-registry-demo` | Lab 2 example (`demo-greeting` prompt v1/v2, aliases, traces per version) |
| Prompt Registry | `arbiter-{analyze,generate,review}-{system,user}` (v1 auto-registered by arbiter, `production`/`staging` aliases) and `demo-greeting` |
| `lab3-example-synthetic` | Lab 3 example: `example/log_sample_to_mlflow.py` (tag `synthetic=true`) |
| `serving-benchmarks` | Lab 3 real benchmark runs (`run_round.sh --mlflow-workspace workshop-demo`) |
| `lab4-example`, `arbiter-eval` | Lab 4 example and solution evaluations (Excel artifacts), pipeline runs, LMEval results |
| Datasets | `arbiter_k8s_manifests_v1` |

## How it was produced
1. `scripts/apply.sh demo` creates the namespace, RBAC, env ConfigMap, PVCs and the LMEval dataset Job.
2. `scripts/create-demo-key.sh` creates a 30-day MaaS key, stored as the Secret `maas-api-key` in `workshop-demo` and `team-1`.
3. `oc apply -f demo/run/runner.yaml` starts a runner pod (lab-runtime image, `demo-runner` SA).
4. In the runner, clone the repo to `/work/repo`, install papermill to `/work/pylib`, and run
   `/work/run_nb.sh <notebook> <name>` for each lab. Executed notebooks are copied to `labs/*/*/executed/`.
5. Deploy arbiter with the Lab 2 solution overlay (namespace `workshop-demo`).
6. Lab 3: `solution/run_round.sh --team team-1 --config <aggregated|pd|plain> --mlflow-workspace workshop-demo`.
7. Lab 4: `solution/run_pipeline.py` from the runner (submits to team-1's pipeline server, logs to `workshop-demo`),
   then `oc apply -n workshop-demo -f lmeval/solution/lmevaljob.yaml` and `lmeval_to_mlflow.py --job arbiter-model-ifeval`.

Inventory at any time: `MLFLOW_WORKSPACE=workshop-demo python tests/mlflow_inventory.py`, run from a pod with MLflow access.

## Lab 3 solution running in `workshop-demo` (`lab3/`)
`oc apply -k cluster-setup/cluster-a/demo/lab3` deploys the Lab 3 **solution** next to the other demo results:

| Object | What |
|---|---|
| PV `workshop-demo-gemma-cache` + PVC `gemma-cache` | Read-only view of team-1's already-downloaded Gemma cache (same NFS export), so no second download |
| Gateway `demo-gateway` | In-cluster model gateway (no public Route, no MaaS, no key); pod kept off GPU nodes |
| `gemma-agg` | Gemma-4-31B FP8, 2 aggregated replicas (llm-d scheduler, prefix caching), no nodeSelector |
| `gemma-pd` | Same model, 1 prefill + 1 decode (NIXL over TCP: `UCX_TLS=tcp,cuda_copy` on A100) |
| SA `benchmark` + ConfigMap `lab3-benchmark-scripts` | For the benchmark Job (MLflow workspace `workshop-demo`, Thanos `view`) |

Endpoints (from any pod): `http://demo-gateway-data-science-gateway-class.workshop-demo.svc.cluster.local/workshop-demo/gemma-agg/v1` and `.../gemma-pd/v1`.
Benchmark results: MLflow workspace `workshop-demo`, experiment `serving-benchmarks` (runs `aggregated`, `pd-split`, `plain-vllm`, `comparison`).

**Live side-by-side load (watch Grafana):** `cluster-setup/cluster-a/demo/lab3/run-load.sh start|stop|status` runs an identical
decode-heavy workload (≈1500 in / 1500 out tokens) against both models: concurrency 8 for 5 min, 16 for 5 min, 4 for 5 min.
Grafana: https://workshop-grafana.apps.ocp.paladinaura.com, dashboards "vLLM overview" and "llm-d prefill/decode", namespace `workshop-demo`.
