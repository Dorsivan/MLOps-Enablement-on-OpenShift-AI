#!/usr/bin/env bash
# Idempotently creates every Secret the GitOps tree references (none are committed).
# Usage: ./create-secrets.sh [--dry-run]     (reads ./secrets.env)
set -euo pipefail
cd "$(dirname "$0")"
DRY=""; [[ "${1:-}" == "--dry-run" ]] && DRY="--dry-run=server"
[[ -f secrets.env ]] || { echo "secrets.env missing (copy secrets.env.example)"; exit 1; }
set -a; source secrets.env; set +a
USERS=${USERS:-15}; TEAMS=${TEAMS:-4}

apply_secret() { # ns name key=value...   (skips namespaces that don't exist yet)
  local ns=$1 name=$2; shift 2
  if ! oc get namespace "$ns" >/dev/null 2>&1; then echo "skip $ns/$name (namespace not found yet)"; return 0; fi
  local args=(); for kv in "$@"; do args+=(--from-literal="$kv"); done
  oc create secret generic "$name" -n "$ns" "${args[@]}" --dry-run=client -o yaml | oc apply $DRY -f -
}

# MLflow backend + artifacts (namespace where the operator runs the MLflow server)
apply_secret workshop-infra mlflow-db POSTGRESQL_USER=mlflow POSTGRESQL_PASSWORD="$MLFLOW_DB_PASSWORD" POSTGRESQL_DATABASE=mlflow
apply_secret redhat-ods-applications mlflow-backend uri="postgresql://mlflow:${MLFLOW_DB_PASSWORD}@mlflow-db.workshop-infra.svc:5432/mlflow"
apply_secret redhat-ods-applications mlflow-s3 AWS_ACCESS_KEY_ID="$MINIO_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$MINIO_SECRET_KEY"
apply_secret workshop-infra minio-admin MINIO_ACCESS_KEY="$MINIO_ACCESS_KEY" MINIO_SECRET_KEY="$MINIO_SECRET_KEY"
apply_secret workshop-infra grafana-admin password="$GRAFANA_ADMIN_PASSWORD"

# Pipeline server object-storage credentials in every tenant namespace
for i in $(seq 1 "$USERS"); do
  apply_secret "user$i" dspa-minio AWS_ACCESS_KEY_ID="$MINIO_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$MINIO_SECRET_KEY"
done
for t in $(seq 1 "$TEAMS"); do
  apply_secret "team-$t" dspa-minio AWS_ACCESS_KEY_ID="$MINIO_ACCESS_KEY" AWS_SECRET_ACCESS_KEY="$MINIO_SECRET_KEY"
done

if [[ -n "${HF_TOKEN:-}" ]]; then
  for ns in workshop-models $(seq -f "team-%g" 1 "$TEAMS"); do apply_secret "$ns" hf-token HF_TOKEN="$HF_TOKEN"; done
fi
echo "done${DRY:+ (dry-run)}"
