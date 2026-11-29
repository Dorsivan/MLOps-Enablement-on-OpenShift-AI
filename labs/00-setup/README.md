# Lab 0: Environment check (10 min)

## Goal
Confirm your workbench can reach everything the labs need: the shared model through **MaaS** with your own API key,
and **MLflow** in your workspace.

## Expected result
- `~/.maas/api-key` holds a key that starts with `sk-oai-`.
- The shared model `qwen3-30b` answers a chat completion through `https://maas-gateway-workshop-models.apps.ocp.paladinaura.com/workshop-models/qwen3-30b/v1`.
- MLflow (`https://rh-ai.apps.ocp.paladinaura.com/mlflow`) has an experiment **workshop-setup** in your workspace
  (`userN`). Its **Traces** tab shows a `setup_check` trace with a nested `Completions` span (model, messages, token usage).

![MLflow trace view](../../docs/img/lab0-trace.png)

## Steps
1. Open `check_env.ipynb` and run all cells.
2. If the ServiceAccount isn't allowed to create a MaaS key, paste your OpenShift token when asked
   (console → user menu → **Copy login command** → **Display token**).
3. Optional (needed in Lab 2): store the key as a Secret in your namespace:
   ```bash
   oc create secret generic maas-api-key -n $(oc project -q) --from-file=api-key=$HOME/.maas/api-key
   ```

## Check
```bash
python labs/00-setup/check.py
```
It prints `All checks passed.` when you're ready. The notebook also prints the **MLflow server version**. Facilitators use it
to pin `mlflow` in `labs/requirements.txt`.

## Troubleshooting
| Symptom | Likely cause |
|---|---|
| `401/403` from MaaS | no key or an expired key: `workshop_env.ensure_maas_key(force=True)`; is your user in `workshop-participants`? |
| `429` from MaaS | your subscription's token limit; wait a minute |
| MLflow `403` / `workspace` errors | the workbench ServiceAccount needs a RoleBinding to `mlflow-operator-mlflow-integration` (ask a facilitator) |
| "remote server does not support workspaces" | `MLFLOW_TRACKING_URI` must end with `/mlflow` |
