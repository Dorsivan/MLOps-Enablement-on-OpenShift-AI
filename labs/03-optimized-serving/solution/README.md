# Lab 3: reference solution

| File | Use |
|---|---|
| `../manifests/llmisvc-aggregated/llmisvc.yaml` | complete round-1 manifest (`gemma-agg`, 2 replicas, llm-d EPP, maas-default-gateway) |
| `../manifests/llmisvc-pd/llmisvc.yaml` | complete round-2 manifest (`gemma-pd`: `spec.prefill` 1 + decode 1, NixlConnector `kv_producer`/`kv_consumer`) |
| `../overlays/teams/team-N/{aggregated,pd}` | the same manifests, rendered for a team (namespace + station + `a100` component) |
| `run_round.sh` | free the station → deploy → wait Ready → MaaS smoke test → decode-heavy guidellm sweep → Thanos prefill/decode times → log to MLflow (`--k6` adds the arbiter end-to-end run) |
| `analysis_solution.ipynb` | finished analysis across both station workspaces: per-concurrency curves, ratios, and a `comparison` run |

Full reference flow for station-1:
```bash
solution/run_round.sh --team team-1 --config aggregated   # round 1, logs run "aggregated" in workspace team-1
solution/run_round.sh --team team-2 --config pd           # round 2, deletes team-1's gemma-agg, logs "pd-split" in team-2
python check.py --team team-1 && python check.py --team team-2
```

How the station handover works:
- Both teams of a station use their own namespace (`team-1` / `team-2`), but the **same 2 GPU nodes**.
- `run_round.sh` deletes the other config in its own namespace and any Lab 3 model in the **partner** namespace. The Role `lab3-station-handover` from `cluster-setup/cluster-a/lab3-stations` makes that allowed.
- Without that step, the new pods stay `Pending`, because no GPU is free on the station.
- `check.py` and the analysis notebook look in the partner's workspace for the config the team didn't run. Partners get MLflow view access on each other's namespace through the same setup.
