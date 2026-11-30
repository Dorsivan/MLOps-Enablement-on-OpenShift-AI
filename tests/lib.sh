# Shared helpers for smoke tests. Source me.
T=${OC_TIMEOUT:-30}
PASS=0; FAIL=0; WARN=0
oct() { timeout "$T" oc "$@"; }
pass() { echo "PASS  $*"; PASS=$((PASS+1)); }
fail() { echo "FAIL  $*"; FAIL=$((FAIL+1)); }
warn() { echo "WARN  $*"; WARN=$((WARN+1)); }
check() { local id=$1; shift; local desc=$1; shift; if "$@" >/dev/null 2>&1; then pass "$id $desc"; else fail "$id $desc"; fi; }
summary() { echo "---- $(basename "$0"): PASS=$PASS FAIL=$FAIL WARN=$WARN"; [ "$FAIL" -eq 0 ]; }
APPS=apps.ocp.paladinaura.com
MAAS_URL=${MAAS_URL:-https://maas.$APPS}
MODEL_BASE=${MODEL_BASE:-https://maas-gateway-workshop-models.$APPS/workshop-models/qwen3-30b/v1}
MLFLOW_URL=${MLFLOW_URL:-https://rh-ai.$APPS/mlflow}
