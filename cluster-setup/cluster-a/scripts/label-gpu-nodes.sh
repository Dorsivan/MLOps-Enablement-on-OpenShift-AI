#!/usr/bin/env bash
# Labels the GPU nodes with their workshop role (see docs/labs/conventions.md).
# Current reality (2026-11-30): ocp-gpu-worker-0/1 still run maas-fairness-poc, so they stay
# unlabeled. station-2 = ocp-gpu-worker-0/1 on lab day, once maas-fairness-poc is stopped
# (uncomment the two lines below then). Usage: ./label-gpu-nodes.sh [--dry-run]
set -euo pipefail
DRY=""; [[ "${1:-}" == "--dry-run" ]] && DRY="--dry-run=server"
declare -A ROLE=(
  [ocp-gpu-worker-2]=shared
  [ocp-gpu-worker-3]=flex
  [ocp-gpu-worker-4]=station-1
  [ocp-gpu-worker-5]=station-1
  # [ocp-gpu-worker-0]=station-2
  # [ocp-gpu-worker-1]=station-2
)
for n in "${!ROLE[@]}"; do
  oc label node "$n" "workshop.redhat.com/gpu-role=${ROLE[$n]}" --overwrite $DRY
done
oc get nodes -L workshop.redhat.com/gpu-role -l nvidia.com/gpu.present=true
