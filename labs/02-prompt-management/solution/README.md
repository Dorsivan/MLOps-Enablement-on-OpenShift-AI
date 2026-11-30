# Lab 2: full solution (integrated prompt management)

Everything here works as-is. Use it to check your own work or to catch up.

| File | Purpose |
|---|---|
| `lab2_solution.ipynb` | The exercise notebook (`../lab2.ipynb`) with every `# TODO` filled in |
| `promote.py` | Moves an alias to a version (promote or roll back) and optionally shows what arbiter now serves |
| `sample_best_prompts.json` | Stand-in "Lab 1 winners", used if you didn't save your own in Lab 1 |
| `arbiter-deploy/` | Overlay = `../arbiter-deploy` plus `staging.yaml`, a second arbiter (`arbiter-staging`) that serves `@staging` side by side |

Need the concepts first? Run `../example/lab2_example.ipynb` (toy prompt, about 2 min).

## Step by step, with expected results

**0. Prerequisites:** `00-setup` passes, and your MaaS key is in `~/.maas/api-key`.

**1. Register arbiter's 6 prompts** (notebook step 1, or `python ../register_prompts.py --message "Initial import from app/prompts.py"`):
```
  arbiter-analyze-system     v1   registered aliases=['staging', 'production']
  ...
  arbiter-review-user        v1   registered aliases=['staging', 'production']
```
In the MLflow UI, **Prompts** shows 6 `arbiter-*` prompts, each with `staging` and `production` on v1.

**2. Register the Lab 1 winners as v2 and point `staging` at them** (notebook step 3):
```
{'arbiter-analyze-system': 2, 'arbiter-review-system': 2}
```

**3. Deploy arbiter in your namespace** (notebook step 4, from a workbench terminal):
```bash
NS=$(oc project -q)
cd ~/MLOps-Enablement-on-OpenShift-AI/labs/02-prompt-management/solution/arbiter-deploy
sed -i "s/^namespace: .*/namespace: ${NS}/" kustomization.yaml
oc create secret generic maas-api-key -n "$NS" --from-file=api-key=$HOME/.maas/api-key   # once
oc apply -k .
oc rollout status deploy/arbiter deploy/arbiter-staging -n "$NS"
```
Expected:
- `Deployment/arbiter`, `Deployment/arbiter-staging`, `Service`s, a `Route` and `ServiceAccount/arbiter` are created.
- **No RoleBinding is created.** The tenants setup already grants SA `arbiter` MLflow access, so the overlay removes the base's RoleBinding to avoid RBAC escalation errors.
- The pods run on CPU workers (GPU nodes are excluded by affinity).

`curl -s $ARBITER_URL/prompts` returns all 6 prompts with `source: registry` and `alias: production` (still v1).

**4. Promote: move `production` to v2** (notebook step 5, or the CLI):
```bash
python promote.py --prompt arbiter-review-system --alias production --version 2 --show-arbiter
# arbiter-review-system@production: v1 -> v2
```
Within `ARBITER_PROMPT_CACHE_TTL` (30 s) arbiter serves v2, **with no redeploy**. The next `/generate` trace carries `arbiter.prompt_alias=production` and `arbiter.prompt.arbiter-review-system=2`.

**5. Roll back, then roll forward again** (notebook step 6):
```bash
python promote.py --prompt arbiter-review-system --alias production --version 1   # v2 -> v1
python promote.py --prompt arbiter-review-system --alias production --version 2   # v1 -> v2
```
Finish on the promoted version, because `check.py` expects `production` past v1.

**6. Check:**
```bash
python ../check.py
```
```
  [PASS] prompt arbiter-…-… is registered (latest v…)          ×6
  [PASS] production was promoted past v1 for at least one prompt
  [PASS] a trace served with alias 'production' used the promoted prompt version(s)
All checks passed.
```

## Troubleshooting
- **`/prompts` shows `source: code`:** arbiter can't reach MLflow. Check `MLFLOW_TRACKING_URI` in ConfigMap `arbiter-config`, and that SA `arbiter` has the `mlflow-integration` RoleBinding (`oc get rolebinding mlflow-integration -o yaml`).
- **The last check fails:** send one more `/generate` request **after** the final promotion (and after the 30 s cache), then re-run `check.py`.
- **`arbiter-staging` answers the same as production:** `staging` and `production` point at the same versions. Compare with `mlflow.genai.load_prompt("prompts:/<name>@staging").version`.

Verified offline against MLflow 3.10.1 (the RHOAI 3.4 server version): register, alias, promote and roll back, an arbiter trace with prompt tags, and `check.py` all passing.
