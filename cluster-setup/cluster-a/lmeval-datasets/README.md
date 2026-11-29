# lmeval-datasets: offline data for TrustyAI LMEvalJob (Lab 4, part C)

On cluster A, TrustyAI runs with `lmes-allow-online: "false"` (DSC `trustyai.eval.lmeval.permitOnline: deny`).
So `LMEvalJob` pods **can't download datasets or tokenizers**: the operator forces
`HF_HUB_OFFLINE`, `HF_DATASETS_OFFLINE`, `TRANSFORMERS_OFFLINE` and `HF_EVALUATE_OFFLINE`.
This component pre-stages everything into a PVC, which the job mounts with
`spec.offline.storage.pvcName: lmeval-data`. The mount point is `/opt/app-root/src/hf_home`, which is `HF_HOME` in the LMES image.

## What gets created (in every `userN` namespace)
| Resource | Purpose |
|---|---|
| PVC `lmeval-data` (5Gi, RWX, StorageClass `nfs`) | HF cache: task datasets, tokenizer, `nltk_data/` |
| ConfigMap `lmeval-data-prep` | `TASKS` (default `ifeval`), `TOKENIZER` (`Qwen/Qwen3-30B-A3B-Instruct-2507`), `prep.py` |
| Job `lmeval-data-prep` (re-run safe) | Runs `prep.py` in the **same LMES job image** the operator uses (digest pinned from cluster A's `trustyai-service-operator-config`). It's idempotent thanks to the marker file `.workshop-prep.json` |

The prep Job itself is a normal pod, not an LMEvalJob, so it can reach Hugging Face.

## Why per namespace
PVCs can't be shared across namespaces, and the LMEvalJob runs in the participant's own namespace.
The datasets are small (ifeval + one tokenizer is about 20 MB), so one copy per namespace is cheap and keeps namespaces isolated.

## Changing the number of users
```bash
./generate-namespaces.sh 15     # rewrites namespaces/* and kustomization.yaml
kustomize build . | oc apply --dry-run=server -f -
```
Namespaces must already exist; the `tenants` app (wave 3) creates them. This app is also wave 3, but the
The user namespaces must exist first: apply `tenants` before this item.

## Changing tasks
Edit `TASKS` in `base/prep-script.yaml` (comma-separated lm-eval task names). Keep it in sync with
`labs/04-eval-observability/lmeval/solution/lmevaljob.yaml`.
**Only generate-until tasks work** with the `local-chat-completions` model type that we point at MaaS.
Loglikelihood tasks such as `arc_easy` or `hellaswag` need a completions endpoint with logprobs.

## Not yet verified on the cluster
- Whether the LMES job image includes `nltk`, `langdetect` and `immutabledict` (the ifeval dependencies). If `nltk` is missing, the prep step skips it, and the LMEvalJob fails on punkt. In that case switch `TASKS` to `gsm8k` (generate-until, no extra dependencies).
- File permissions on the NFS subdir volumes for the random restricted-SCC UID. The nfs-subdir provisioner creates directories with mode 0777 by default.
