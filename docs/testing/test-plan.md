# Workshop test plan (cluster A)

**Automated smoke tests:** `tests/run_all.sh`, which wraps `smoke_platform.sh`, `smoke_network.sh`, `smoke_gpu_placement.sh`, `smoke_maas.sh` and `smoke_mlflow.py`.
- Set `MAAS_KEY=sk-oai-…` to enable the model tests. The key is never printed.
- `smoke_mlflow.py` needs `mlflow[kubernetes]>=3.10,<3.11`.
- All scripts are read-only or clean up after themselves, and every call has a timeout.

**Conventions:** names come from `docs/labs/conventions.md`.
- `$MAAS_URL=https://maas.apps.ocp.paladinaura.com`
- `$MODEL=https://maas-gateway-workshop-models.apps.ocp.paladinaura.com/workshop-models/qwen3-30b/v1`
- `$MLFLOW=https://rh-ai.apps.ocp.paladinaura.com/mlflow`

**Column legend:** "Auto" names the script that covers the case. "manual" means a human runs it; see `docs/testing/user-verification.md`.

## 1. Platform (items 1–11)
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| P-01 | Workshop namespaces | `oc get ns workshop-infra workshop-models workshop-images` | Active | smoke_platform |
| P-02 | Secrets present (names only) | `oc get secret -n workshop-infra mlflow-db minio-admin grafana-admin`; `oc get secret -n redhat-ods-applications mlflow-backend mlflow-s3` | exist | smoke_platform |
| P-03 | Groups | `oc get groups \| grep workshop` | 6 groups, participants = user1..15 | smoke_platform |
| P-04 | Dashboard enabled | `oc get dsc default-dsc -o jsonpath='{.spec.components.dashboard.managementState}'` | Managed; `rhods-dashboard` pods Running | smoke_platform |
| P-05 | MLflow CR | `oc get mlflow mlflow -o yaml` | Available=True | smoke_platform |
| P-06 | MLflow DB TLS | `oc exec -n workshop-infra deploy/mlflow-db -- psql -tAc 'show ssl'` | on | smoke_platform |
| P-07 | Images | `oc get istag -n workshop-images` | `arbiter:workshop`, `lab-runtime:latest` | smoke_platform |
| P-07b | lab-runtime contents | `oc run lr-check --rm -i --restart=Never --image=…/lab-runtime:latest -- python -c "import common.workshop_env, app.pipeline, llm_evaluation"` | imports OK, mlflow 3.10.1 | manual |
| P-08 | MaaS access objects | `oc get gateway workshop-gateway -n workshop-models; oc get route maas-api -n openshift-ingress; oc get netpol workshop-allow-maas-gateway-payload-processing -n openshift-ingress` | Programmed / exist | smoke_platform |
| P-09 | Tenant namespaces and env | `oc get cm workshop-env -n userN -o yaml` | MLFLOW_WORKSPACE=userN, TEAM, PIPELINE_NAMESPACE, OPENAI_API_BASE = `$MODEL` | smoke_platform |
| P-10 | Workbenches | `oc get pods -A \| grep workbench-0` | 15 × 2/2 Running, on CPU nodes | smoke_platform |
| P-11 | Team pipeline servers | `oc get dspa -n team-N` | Ready=True ×4 | smoke_platform |
| P-12 | Grafana | `curl -k https://workshop-grafana.apps.ocp.paladinaura.com/api/health` | 200; 3 dashboards in folder "MLOps Workshop" | smoke_platform + manual |
| P-13 | LMEval datasets | `oc get pvc lmeval-data -A`; prep Job Completed per userN | 15 PVCs, Jobs Complete | smoke_platform |
| P-14 | Keycloak login | Log in to the console as `user1` (password from the facilitator) | Lands in project `user1` | manual |

## 2. MLflow
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| ML-01 | Server version | `curl -k -H "Authorization: Bearer $(oc whoami -t)" $MLFLOW/version` | `3.10.1+rhaiv.3` | smoke_mlflow |
| ML-02 | Run + artifact through the server to MinIO | `MLFLOW_WORKSPACE=user1 python tests/smoke_mlflow.py` | Artifact listed. Object appears in bucket `mlflow-artifacts` | smoke_mlflow |
| ML-03 | Tracing | same | ≥1 trace | smoke_mlflow |
| ML-04 | Prompt registry | same | register, alias and load work | smoke_mlflow |
| ML-05 | Workspace isolation (API) | same (`OTHER_WORKSPACE=user2`) | Experiment not visible from user2 | smoke_mlflow |
| ML-06 | Isolation as a real user | Log in as user2 and open the MLflow UI, workspace user1 | Denied, or user1's experiments not listed | manual |
| ML-07 | UI | Open the dashboard's MLflow link as user1 | Experiments, traces and the prompts tab load | manual |

## 3. MaaS
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| M-01 | Key API reachable | `curl -k -H "Authorization: Bearer $(oc whoami -t)" $MAAS_URL/maas-api/v1/models` | 200 | smoke_maas |
| M-02 | Key API without token | same without the header | 401 | smoke_maas |
| M-03 | Model without key | `curl -k -X POST $MODEL/chat/completions …` | 401 | smoke_maas |
| M-04 | Key creation as a participant | In user1's workbench: run `labs/00-setup/check_env.ipynb` (ensure_maas_key) | `sk-oai-…` saved to `~/.maas/api-key`, bound to subscription `workshop-participants` | manual (lab0 check.py) |
| M-05 | Chat with key | `MAAS_KEY=… tests/smoke_maas.sh` | 200 with `choices` | smoke_maas |
| M-06 | Tool calling | same | Response contains `tool_calls` | smoke_maas |
| M-07 | OpenShift-token auth | same (user token) | 200 if the user is in a subscribed group, else 403 | smoke_maas |
| M-08 | Token rate limit | `RATE=1 MAAS_KEY=… tests/smoke_maas.sh` | 429 once over the participants limit (150k tokens/min) | smoke_maas (opt-in) |
| M-09 | Generated policies enforced | `oc get authpolicy,tokenratelimitpolicy -n workshop-models` | `maas-auth-qwen3-30b`, `maas-trlp-qwen3-30b` Enforced=True | manual |
| M-10 | Limitador metrics | Prometheus: `limitador_counter_hits` or `authorized_hits` after M-05 | Non-zero series | manual (Grafana maas-usage) |

## 4. Tenants and RBAC
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| T-01 | Workbench via dashboard | user1: Data Science Projects → user1 → Workbench → Open | JupyterLab opens, env vars present (`env \| grep MLFLOW`) | manual |
| T-02 | Users can't see others | As user1: `oc get pods -n user2` | Forbidden | manual (or `oc auth can-i get pods -n user2 --as=user1` → no) |
| T-03 | Team DSPA access | `oc auth can-i create datasciencepipelinesapplications/api -n team-1 --as=system:serviceaccount:user3:workbench` | yes | manual |
| T-04 | Pipeline logs to the user's workspace | user3 runs `labs/04-eval-observability/solution/run_pipeline.py --wait` | Run in team-1's pipelines UI. MLflow runs `kfp-*` in workspace user3 | manual (lab4 check.py --pipeline) |
| T-05 | Quota enforced | `oc describe quota workshop -n user1` | No GPU requests allowed in user namespaces | manual |

## 5. GPU placement
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| G-01 | Taint holds | `oc get nodes -l nvidia.com/gpu.present=true -o jsonpath='{..taints}'` | `nvidia.com/gpu=present:NoSchedule` on all 6 | smoke_gpu_placement |
| G-02 | No non-GPU workshop pods on GPU nodes | script | none | smoke_gpu_placement |
| G-03 | Team pipeline pods off GPU nodes | script | WARN until the pre-taint pods restart (DSPA has no placement field) | smoke_gpu_placement |
| G-04 | GPU manifests tolerate the taint | `oc kustomize …` | Toleration present (shared model, plain-vLLM, aggregated, P/D prefill + decode) | smoke_gpu_placement |
| G-05 | Node roles | `oc get nodes -L workshop.redhat.com/gpu-role` | shared/flex/station-1(/station-2) as planned | manual |

## 6. Shared model (qwen3-30b)
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| S-01 | Ready | `oc get llminferenceservice qwen3-30b -n workshop-models` | Ready=True, pods on shared/flex nodes | manual |
| S-02 | Chat, tool calling | M-05, M-06 | ok | smoke_maas |
| S-03 | Judge works | `labs/04` `llm_scorers()` on 1 record | Scores returned (no `base_url` errors on MLflow 3.10) | manual (lab4) |
| S-04 | Throughput under 15 users | k6: `labs/03-optimized-serving/benchmark/k6` against arbiter (or the shared model) with 15 VUs, 5 min | p95 < 30 s per arbiter request. No 5xx. 429 only if over the limit | manual |

## 7. Lab 3: serving
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| L3-01 | Gemma cache ready | `oc get pvc gemma-cache -n team-N`; download Job Complete | weights present | manual |
| L3-02 | Aggregated deploy | `oc apply -k labs/03-optimized-serving/overlays/teams/team-1/aggregated` | 2 pods on station-1, Ready < 15 min | manual |
| L3-03 | P/D deploy | `team-2/pd` after handover (`solution/run_round.sh`) | prefill + decode pods Ready. NIXL sidecar up | manual |
| L3-04 | Station handover | run_round.sh deletes the partner's models (Role `lab3-station-handover`) | Partner models gone, GPUs freed | manual |
| L3-05 | Benchmark → MLflow | `benchmark/job.yaml` per round | Runs `aggregated`, `pd-split` with `tpot_ms_*`, `decode_time_s_*`, `prefill_time_s_*`, `ttft_ms_*` | lab3 check.py |
| L3-06 | Per-role metrics | Prometheus: `vllm:request_decode_time_seconds_bucket{llm_isvc_role="decode"}` | Series exist for prefill and decode roles | manual |
| L3-07 | Plain vLLM baseline | `oc apply -k labs/03-optimized-serving/manifests/plain-vllm` | Ready on the flex node, answers in-cluster | manual |
| L3-08 | MaaS on team models | `curl https://maas-gateway-team-N…/team-N/gemma-agg/v1/models` with and without the team key | 200 / 401 | manual |

## 8. Labs end to end (run as user1 / team-1, then solutions)
| ID | Lab | How | Expected | Auto |
|---|---|---|---|---|
| LAB-0 | Setup | Run `check_env.ipynb`, then `python labs/00-setup/check.py` | exit 0 | check.py |
| LAB-1 | Prompt crafting | `lab1.ipynb` (and the solution), then `labs/01-prompt-engineering/check.py` | ≥2 runs tagged lab=1 with quick-scorer metrics | check.py |
| LAB-2 | Prompt management | `lab2.ipynb`, deploy arbiter, promote and roll back, then `labs/02-prompt-management/check.py` | 6 prompts, both aliases, trace tags match production | check.py |
| LAB-3 | Serving | Both rounds, then `labs/03-optimized-serving/check.py --team team-1` | Both runs with metrics | check.py |
| LAB-4 | Eval + observability | `lab4_eval.ipynb`, pipeline, LMEvalJob, then `labs/04-eval-observability/check.py --pipeline` | Staging and production eval runs with xlsx, a kfp-gate run, an LMEval run | check.py |
| LAB-X | Every `solution/` | Run each solution notebook/script start to finish on a fresh kernel | Same checks pass | manual |

## 9. Networking regression
| ID | What | How | Expected | Auto |
|---|---|---|---|---|
| N-01 | Both routers → data-science-gateway | `oc exec -n openshift-ingress <router> -- curl -sk https://<gw-pod-ip>/mlflow/version` | 302/200 from both | smoke_network |
| N-02 | Public MLflow stable | 20 × `curl $MLFLOW/version` | 20/20 = 200 | smoke_network |
| N-03/04 | Fixed OVN routes | `ovn-nbctl lr-route-list ovn_cluster_router` (nbdb container, worker-0/1) | `10.128.2.0/23` and `10.130.2.0/23` dst-ip, no src-ip | smoke_network |
| N-05 | No stale routes anywhere | script over all ovnkube-node pods | No `/23 via 100.88.* src-ip` | smoke_network |
| N-06 | Registry from a GPU node | `oc start-build lab-runtime` with a GPU toleration (one-off), or `oc debug node/ocp-gpu-worker-1 -- curl -k https://image-registry.openshift-image-registry.svc:5000/v2/` | 200/401, no timeout | manual |

## 10. Load
| ID | What | How | Expected |
|---|---|---|---|
| LD-01 | Control-plane baseline | Prometheus: `sum(rate(apiserver_flowcontrol_dispatched_requests_total{flow_schema="service-accounts"}[10m]))`, `oc adm top nodes` | Note values (≈360 req/s, masters ≈70%) |
| LD-02 | 15 concurrent users | k6 (15 VUs, 5 min) on arbiter + shared model | No 5xx. Masters < 90%. CPU workers not throttling pods |
| LD-03 | CPU headroom | `oc describe node ocp-worker-N \| grep -A4 Allocated` | CPU requested < 90% after Lab 2 arbiters (15 × 100m) |

## 11. Negative tests
| ID | What | Expected |
|---|---|---|
| NEG-01 | Model call with an invalid key | 401 |
| NEG-02 | User key against a team model (no team subscription) | 403 |
| NEG-03 | user1 creates a pod requesting a GPU in user1 | Rejected by quota |
| NEG-04 | Non-GPU pod without a toleration, nodeSelector'd to a GPU node | Pending (taint) |
| NEG-05 | user1 reads `team-2` pipelines | Forbidden |
| NEG-06 | Prompt alias that doesn't exist (`ARBITER_PROMPT_ALIAS=nope`) | arbiter falls back to the code prompts with a warning |
| NEG-07 | Second team deploys while the station is busy | Pending until handover; run_round.sh clears it |

## 12. Lab-day dry run timeline (T = workshop day)
| When | Action |
|---|---|
| T-3d | `tests/run_all.sh` green. Full LAB-0..4 as user1/team-1. LD-02 load test. Fix issues |
| T-2d | Free workers 0/1 (station-2) if planned. Label nodes. Deploy lab3-stations (cache download). L3-01..L3-08 on both stations |
| T-1d | Re-run run_all.sh. Pre-create the team `maas-api-key` Secrets. Confirm qwen3-30b at 2 replicas. Reset MLflow test data (delete smoke and dry-run experiments) |
| T-0 08:00 | run_all.sh. Check the 15 workbenches. Grafana up. Hand out passwords |
| T-0 lab 3 | Scale qwen3-30b to 1. Sync plain-vLLM. Teams run rounds |
| T-0 after | Scale down Lab 3 models. Restore qwen3-30b replicas if needed |
