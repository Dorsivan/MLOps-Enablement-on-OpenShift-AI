# What you (the facilitator) must verify yourself

These checks need a human login, eyes or a decision. Automated checks live in `tests/` (see `test-plan.md`).

## Access and UX
| # | Verify | How | Expected |
|---|---|---|---|
| U-01 | Participant login | Private browser → `https://console-openshift-console.apps.ocp.paladinaura.com` → **keycloak** → `user1` + the password you chose | Logged in. Only project `user1` and `team-1` visible |
| U-02 | Spot-check 2–3 other users | Repeat for `user8`, `user15` | Same, with their own project and team |
| U-03 | Dashboard | `https://rh-ai.apps.ocp.paladinaura.com` as user1 | Loads reliably (refresh 10×, no 503). Data Science Projects lists user1 |
| U-04 | Workbench opens | user1 → project → Workbenches → Open | JupyterLab within ~1 min. Terminal `env \| grep -E 'MLFLOW\|OPENAI\|TEAM'` shows values |
| U-05 | MLflow UI | Dashboard → MLflow (workspace user1) | Experiments, Traces and Prompts tabs load. user1 can't open user2's workspace |
| U-06 | Grafana | `https://workshop-grafana.apps.ocp.paladinaura.com` | Folder "MLOps Workshop" with vLLM overview, llm-d P/D and MaaS usage, showing data once qwen3-30b serves traffic |
| U-07 | Pipelines UI | user1 → team-1 project → Pipelines | Pipeline server shown. Run list visible |

## Content
| # | Verify | How | Expected |
|---|---|---|---|
| U-08 | Lab instructions are clear | Read each `labs/NN-*/README.md` as a participant | Goal, expected result and steps are understandable without help. Screenshot placeholders replaced |
| U-09 | Timings | Do each lab yourself (exercise version) with a stopwatch | Lab 1 ≤ 45, Lab 2 ≤ 45, Lab 3 ≤ 50 (round ≤ 20), Lab 4 ≤ 55 min |
| U-10 | Solutions work | Run every `solution/` notebook/script on a fresh kernel | Each lab's `check.py` exits 0 |
| U-11 | Lab 3 story | Look at the analysis notebook output after both rounds | Decode/TPOT improvement visible. TTFT trade-off explained |

## Cluster and POC
| # | Verify | How | Expected |
|---|---|---|---|
| U-12 | POC unaffected | Call `maas-fairness-poc` the way you normally do | Works. lane2/lane3 intentionally **stopped** (`serving.kserve.io/stop=true`); remove the annotation to restore |
| U-13 | fairness-poc parked rollout | `oc get pods -n maas-fairness-poc` | 2 old pods Running + 1 Pending (toleration rollout). Decide: finish (delete one old pod) or leave |
| U-14 | Operator version conflict | `oc get dsc default-dsc` (Ready=False, "field is immutable") | Accept for the workshop, or plan the 3.4 cleanup after it |
| U-15 | Network fix holds | `tests/smoke_network.sh` after any node reboot or OVN restart | N-01..N-05 PASS (the manually added OVN routes may need re-adding if the node DB is rebuilt) |

## Decisions pending (yours)
| # | Decision | Notes |
|---|---|---|
| D-01 | Free workers 0/1 for Lab 3 **station-2** | Otherwise there's one station for 4 teams (2 rounds, shared roles) |
| D-02 | qwen3-30b at **2 replicas** on lab day | Needs the flex GPU. Scale to 1 during Lab 3 for plain-vLLM |
| D-03 | Password handover | Hand out user passwords in person or on a slide. They're no longer in the repo |
| D-04 | Merge `workshop` → `main` | In all three repos, when happy |
| D-05 | Clean up test data before the day | Delete smoke and dry-run experiments, prompts and keys |
| D-06 | Unused CPU reservations | `paperclip`, `first-ai-project`, `second-ai-project` reserve about 5 cores on the CPU workers |
