#!/usr/bin/env bash
# Labels the GPU nodes with their workshop role (see docs/labs/conventions.md).
# Run ONLY after the POC lanes on those nodes are scaled down. Usage: ./label-gpu-nodes.sh [--dry-run]
set -euo pipefail
DRY=""; [[ "${1:-}" == "--dry-run" ]] && DRY="--dry-run=server"
declare -A ROLE=(
  [ocp-gpu-worker-0]=shared
  [ocp-gpu-worker-1]=flex
  [ocp-gpu-worker-2]=station-1
  [ocp-gpu-worker-3]=station-1
  [ocp-gpu-worker-4]=station-2
  [ocp-gpu-worker-5]=station-2
)
for n in "${!ROLE[@]}"; do
  oc label node "$n" "workshop.redhat.com/gpu-role=${ROLE[$n]}" --overwrite $DRY
done
oc get nodes -L workshop.redhat.com/gpu-role -l nvidia.com/gpu.present=true
