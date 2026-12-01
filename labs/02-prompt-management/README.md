# Lab 2: Integrated prompt management (45 min)

## Goal
Treat prompts as versioned, governed assets instead of code constants:
- find arbiter's 6 prompts in the **MLflow Prompt Registry** of your workspace (arbiter registers v1 automatically, with a `production` alias, the first time it runs), then manage their **versions and lifecycle**,
- create a new version from your Lab 1 winner and manage it with the aliases **`staging`** and **`production`**,
- deploy arbiter so it serves `prompts:/arbiter-…@production`,
- **promote** and **roll back** by moving an alias, with no rebuild and no redeploy,
- prove with trace tags which prompt version produced each answer.

## Expected result
- MLflow → **Prompts**: `arbiter-analyze-system`, `arbiter-analyze-user`, `arbiter-generate-system`, `arbiter-generate-user`,
  `arbiter-review-system`, `arbiter-review-user`. Each has v1 (registered automatically by arbiter). At least one has a v2 tagged
  `source=lab1`. Both aliases are set, and `production` points past v1 for at least one prompt.
- `oc get deploy,svc,route arbiter` in your namespace shows a running arbiter. `GET /prompts` returns the resolved versions.
- Experiment **arbiter** → **Traces**: requests served by the deployment carry tags such as
  `arbiter.prompt_alias=production` and `arbiter.prompt.arbiter-review-system=2`, and the tag changes after you promote or roll back.

![Prompt registry with aliases](../../docs/img/lab2-prompts.png)

## Steps
1. Open `lab2.ipynb`. **Step 1:** check that arbiter already registered v1 of its 6 prompts (it does this on startup/first use and points `production` at v1), then add the `staging` alias. `register_all` is idempotent: if the template text is unchanged it creates **no** new version, it only sets the aliases. Terminal equivalent: `python register_prompts.py -m "Initial import from app/prompts.py"`.
2. **Step 2:** register a new version from `~/lab1_best_prompts.json` (or the sample) and point `staging` at it.
3. **Step 3:** run arbiter in-process with `ARBITER_PROMPT_ALIAS=staging` and look at the trace tags.
4. **Step 4:** deploy arbiter from a terminal:
   ```bash
   cd labs/02-prompt-management/arbiter-deploy
   NS=$(oc project -q)
   sed -i "s/^namespace: .*/namespace: ${NS}/" kustomization.yaml
   oc create secret generic maas-api-key -n ${NS} --from-file=api-key=$HOME/.maas/api-key   # once
   oc apply -k .
   oc rollout status deploy/arbiter -n ${NS}
   ```
   The overlay uses the base at `github.com/Dorsivan/arbiter//manifests?ref=workshop` (ServiceAccount, RoleBinding to
   `mlflow-operator-mlflow-integration`, ConfigMap, Deployment, Service, Route) and the image built in the cluster,
   `workshop-images/arbiter:workshop`.
5. **Step 5:** promote by moving `production` to your new version. Wait about 30 s (cache TTL) and send a request.
6. **Step 6:** roll back to v1 (`solution/promote.py --prompt arbiter-review-system --alias production --version 1`), check, then promote again.

## Check
```bash
python labs/02-prompt-management/check.py
```

## Reference solution
- `solution/lab2_solution.ipynb`: the filled-in notebook.
- `solution/promote.py`: moves any alias (`--prompt --alias --version [--show-arbiter]`).
- `solution/sample_best_prompts.json`: a Lab 1 winner, in case you skipped Lab 1.
- `solution/arbiter-deploy/`: the overlay plus an `arbiter-staging` Deployment that serves `@staging` next to production.

## Worked example (facilitator demo)
Before starting, the facilitator walks through [`example/`](example/README.md), a short, fully worked demo of the same technique on a different case. A complete reference answer for this lab is in [`solution/`](solution/README.md).
