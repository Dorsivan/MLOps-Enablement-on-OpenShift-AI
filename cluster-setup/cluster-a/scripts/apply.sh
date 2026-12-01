#!/usr/bin/env bash
# Direct apply (no Argo CD), one item at a time. Every item is idempotent.
#   ./apply.sh <item> [--dry-run]
# Items, in rollout order:
#   namespaces secrets keycloak-users identity dsc mlflow images maas-access tenants grafana
#   lmeval-datasets demo | GPU (later): gpu-labels shared-model lab3-stations plain-vllm
set -euo pipefail
cd "$(dirname "$0")/.."
ITEM=${1:?item required}; DRY=""; [[ "${2:-}" == "--dry-run" ]] && DRY="--dry-run=server"
k() { oc kustomize "$1" | oc apply $DRY --server-side --force-conflicts --field-manager=mlops-workshop -f -; }
case "$ITEM" in
  namespaces|identity|dsc|mlflow|images|maas-access|grafana|lmeval-datasets|shared-model|lab3-stations|demo) k "$ITEM" ;;
  secrets)        scripts/create-secrets.sh ${2:-} ;;
  keycloak-users) scripts/create-keycloak-users.sh ${2:-} ;;
  tenants)        helm template workshop-tenants tenants -f tenants/values.yaml ${TENANT_ARGS:-} \
                    | oc apply $DRY --server-side --field-manager=mlops-workshop -f - ;;
  gpu-labels)     scripts/label-gpu-nodes.sh ${2:-} ;;
  plain-vllm)     k ../../labs/03-optimized-serving/manifests/plain-vllm ;;
  *) echo "unknown item: $ITEM"; exit 1 ;;
esac
