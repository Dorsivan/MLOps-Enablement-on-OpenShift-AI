#!/usr/bin/env bash
# Read-only validation of the whole tree against the live API server (nothing is persisted).
# Usage: ./dry-run.sh            (uses current kubeconfig context — cluster A)
set -uo pipefail
cd "$(dirname "$0")/.."
rc=0
for d in namespaces identity dsc mlflow images maas-access shared-model grafana lmeval-datasets lab3-stations; do
  [[ -f "$d/kustomization.yaml" ]] || { echo "skip $d (no kustomization)"; continue; }
  echo "=== $d"
  if ! oc kustomize "$d" | oc apply --dry-run=server -f - ; then rc=1; fi
done
echo "=== tenants (helm)"
helm template workshop-tenants tenants -f tenants/values.yaml | oc apply --dry-run=server -f - || rc=1
exit $rc
