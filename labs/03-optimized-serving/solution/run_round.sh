#!/usr/bin/env bash
# Lab 3 reference: deploy a serving config for a team, wait until Ready, benchmark it with
# guidellm, and log the results to MLflow (experiment "serving-benchmarks", workspace = team ns).
#
# Usage:
#   solution/run_round.sh --team team-1 --config aggregated [--streams '[1,4,8,16]'] [--k6] [--keep]
#   solution/run_round.sh --team team-2 --config pd
#   solution/run_round.sh --team team-1 --config plain      # facilitator baseline, benchmarks only
#
# Requires: oc (logged in as a team member or facilitator), Secret maas-api-key in the team ns.
# Re-runnable: it deletes the OTHER config of the same team first, because both share the
# station's 2 GPUs (ResourceQuota requests.nvidia.com/gpu=2).
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEAM=""; CONFIG=""; STREAMS="[1,4,8,16]"; RUN_K6=false; KEEP=true; MLFLOW_WS=""
MAAS_URL="${MAAS_URL:-https://maas.apps.ocp.paladinaura.com}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --team) TEAM="$2"; shift 2 ;;
    --config) CONFIG="$2"; shift 2 ;;
    --streams) STREAMS="$2"; shift 2 ;;
    --mlflow-workspace) MLFLOW_WS="$2"; shift 2 ;;   # default: the team namespace
    --k6) RUN_K6=true; shift ;;
    --no-keep) KEEP=false; shift ;;
    --keep) KEEP=true; shift ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "unknown arg $1" >&2; exit 2 ;;
  esac
done
[[ "$TEAM" =~ ^team-[1-4]$ ]] || { echo "--team must be team-1..team-4" >&2; exit 2; }
MLFLOW_WS="${MLFLOW_WS:-$TEAM}"
case "$TEAM" in team-1|team-2) STATION=station-1 ;; *) STATION=station-2 ;; esac
case "$TEAM" in team-1) PARTNER=team-2 ;; team-2) PARTNER=team-1 ;; team-3) PARTNER=team-4 ;; team-4) PARTNER=team-3 ;; esac

case "$CONFIG" in
  aggregated) NAME=gemma-agg; OTHER=gemma-pd;  RUN_NAME=aggregated; LLMISVC=gemma-agg ;;
  pd|pd-split) NAME=gemma-pd; OTHER=gemma-agg; RUN_NAME=pd-split;   LLMISVC=gemma-pd ;;
  plain|plain-vllm) NAME=gemma-plain-vllm; RUN_NAME=plain-vllm; LLMISVC="" ;;   # no llm-d labels -> no Thanos split
  *) echo "--config must be aggregated|pd|plain" >&2; exit 2 ;;
esac

render() {  # substitute ${VAR} placeholders without needing envsubst
  sed -e "s|\${TEAM}|${TEAM}|g" -e "s|\${CONFIG}|${RUN_NAME}|g" -e "s|\${STATION}|${STATION}|g" \
      -e "s|\${LLMISVC}|${LLMISVC}|g" -e "s|\${TARGET}|${TARGET}|g" -e "s|\${STREAMS}|${STREAMS}|g" -e "s|\${MLFLOW_WS}|${MLFLOW_WS}|g" "$1"
}

echo "==> team=${TEAM} station=${STATION} config=${RUN_NAME} (A100)"

if [[ "$RUN_NAME" == "plain-vllm" ]]; then
  TARGET="http://gemma-plain-vllm.workshop-models.svc:8000"
  oc -n workshop-models rollout status deploy/gemma-plain-vllm --timeout=20m
else
  TARGET="https://maas-gateway-${TEAM}.apps.ocp.paladinaura.com/${TEAM}/${NAME}"   # team gateway (POC pattern)
  oc -n "$TEAM" get secret maas-api-key >/dev/null 2>&1 || {
    echo "Secret maas-api-key missing in ${TEAM}. Create it first (README step 0)." >&2; exit 1; }

  echo "==> freeing ${STATION}: deleting ${OTHER} in ${TEAM} and any Lab 3 model in partner ${PARTNER}"
  oc -n "$TEAM" delete llminferenceservice "$OTHER" --ignore-not-found --wait=true
  oc -n "$TEAM" delete maasmodelref "$OTHER" --ignore-not-found
  # Role lab3-station-handover (cluster-setup/cluster-a/lab3-stations) lets station partners do this.
  if oc -n "$PARTNER" auth can-i delete llminferenceservices >/dev/null 2>&1; then
    oc -n "$PARTNER" delete llminferenceservice -l workshop.redhat.com/lab=3 --ignore-not-found --wait=true
  else
    echo "    WARNING: cannot delete in ${PARTNER}; make sure its gemma-* model is gone or pods will stay Pending"
  fi

  OVERLAY="${LAB_DIR}/overlays/teams/${TEAM}/$([[ $NAME == gemma-agg ]] && echo aggregated || echo pd)"
  echo "==> applying ${OVERLAY}"
  oc apply -k "$OVERLAY"

  echo "==> waiting for ${NAME} to become Ready (weights load from the gemma-cache PVC; ~5-12 min)"
  oc -n "$TEAM" wait llminferenceservice/"$NAME" --for=condition=Ready --timeout=25m
  oc -n "$TEAM" get pods -l app.kubernetes.io/name="$NAME" -o wide

  echo "==> waiting for MaaS to enforce auth on the model route (generated AuthPolicy maas-auth-${NAME})"
  # Under the per-namespace gateway pattern MaaSModelRef reports Failed, but the maas-controller
  # still generates and enforces the AuthPolicy/TokenRateLimitPolicy - wait for those instead.
  for i in $(seq 1 60); do
    oc -n "$TEAM" get authpolicy "maas-auth-${NAME}" >/dev/null 2>&1 && break; sleep 5
  done
  echo "    AuthPolicy: $(oc -n "$TEAM" get authpolicy "maas-auth-${NAME}" -o jsonpath='{.status.conditions[?(@.type=="Enforced")].status}' 2>/dev/null || echo missing)"

  echo "==> smoke test through MaaS"
  KEY=$(oc -n "$TEAM" get secret maas-api-key -o jsonpath='{.data.api-key}' | base64 -d)
  curl -sk "${TARGET}/v1/chat/completions" -H "Authorization: Bearer ${KEY}" -H 'Content-Type: application/json' \
    -d '{"model":"gemma-4-31b","messages":[{"role":"user","content":"Say OK"}],"max_tokens":5}' | head -c 400; echo
fi

echo "==> (re)creating benchmark script ConfigMap"
oc -n "$TEAM" create configmap lab3-benchmark-scripts \
  --from-file="${LAB_DIR}/benchmark/log_to_mlflow.py" --dry-run=client -o yaml | oc apply -f -

JOB=$(render "${LAB_DIR}/benchmark/job.yaml" | oc create -f - -o name)
echo "==> started ${JOB}; decode-heavy guidellm sweep ${STREAMS} (~15 min)"
oc -n "$TEAM" wait "$JOB" --for=condition=Complete --timeout=40m || {
  echo "Benchmark job failed:"; oc -n "$TEAM" logs "$JOB" -c guidellm --tail=50 || true
  oc -n "$TEAM" logs "$JOB" -c log-to-mlflow --tail=50 || true; exit 1; }
oc -n "$TEAM" logs "$JOB" -c log-to-mlflow

if $RUN_K6 && [[ "$RUN_NAME" != "plain-vllm" ]]; then
  echo "==> k6 end-to-end through arbiter"
  render "${LAB_DIR}/benchmark/k6/arbiter-team.yaml" | oc apply -f -
  oc -n "$TEAM" rollout status deploy/arbiter --timeout=5m
  oc -n "$TEAM" create configmap lab3-k6-script --from-file="${LAB_DIR}/benchmark/k6/load_test.js" \
    --dry-run=client -o yaml | oc apply -f -
  K6=$(render "${LAB_DIR}/benchmark/k6/k6-job.yaml" | oc create -f - -o name)
  oc -n "$TEAM" wait "$K6" --for=condition=Complete --timeout=10m || true
  oc -n "$TEAM" logs "$K6" | tail -30
fi

if ! $KEEP && [[ "$RUN_NAME" != "plain-vllm" ]]; then
  oc -n "$TEAM" delete llminferenceservice "$NAME" --wait=false
fi
echo "==> done. Compare runs in MLflow: workspace ${MLFLOW_WS}, experiment serving-benchmarks"
