#!/usr/bin/env bash
# Read-only platform smoke test for cluster A (workshop items 1-11).
set -uo pipefail; cd "$(dirname "$0")"; source lib.sh
oct whoami >/dev/null || { echo "not logged in"; exit 2; }
for ns in workshop-infra workshop-models workshop-images; do check P-01 "namespace $ns" oct get ns $ns; done
for s in workshop-infra/mlflow-db workshop-infra/minio-admin workshop-infra/grafana-admin redhat-ods-applications/mlflow-backend redhat-ods-applications/mlflow-s3; do check P-02 "secret $s exists" oct get secret -n ${s%/*} ${s#*/}; done
for g in workshop-participants workshop-facilitators workshop-team-1 workshop-team-2 workshop-team-3 workshop-team-4; do check P-03 "group $g" oct get group $g; done
n=$(oct get group workshop-participants -o jsonpath='{.users}' | tr ',' '\n' | grep -c user); [ "$n" -ge 15 ] && pass "P-03 participants has $n users" || fail "P-03 participants has $n users"
[ "$(oct get dsc default-dsc -o jsonpath='{.spec.components.dashboard.managementState}')" = Managed ] && pass "P-04 dashboard Managed" || fail "P-04 dashboard Managed"
check P-05 "MLflow CR Available" bash -c "oc get mlflow mlflow -o jsonpath='{.status.conditions[?(@.type==\"Available\")].status}' | grep -q True"
check P-06 "mlflow-db ssl on" bash -c "timeout 30 oc exec -n workshop-infra deploy/mlflow-db -- psql -tAc 'show ssl' | grep -q on"
for i in arbiter:workshop lab-runtime:latest; do check P-07 "image $i" oct get istag $i -n workshop-images; done
check P-08 "workshop-gateway Programmed" bash -c "oc get gateway workshop-gateway -n workshop-models -o jsonpath='{.status.conditions[?(@.type==\"Programmed\")].status}' | grep -q True"
check P-08 "route maas-api" oct get route maas-api -n openshift-ingress
check P-08 "netpol payload-processing fix" oct get networkpolicy workshop-allow-maas-gateway-payload-processing -n openshift-ingress
for i in $(seq 1 15); do check P-09 "user$i ns + workshop-env" oct get cm workshop-env -n user$i; done
wb=$(oct get pods -A --no-headers 2>/dev/null | grep -cE '^user[0-9]+ +workbench-0 +2/2 +Running'); [ "$wb" -eq 15 ] && pass "P-10 15/15 workbenches Running" || fail "P-10 $wb/15 workbenches Running"
for t in 1 2 3 4; do check P-11 "team-$t DSPA Ready" bash -c "oc get dspa dspa -n team-$t -o jsonpath='{.status.conditions[?(@.type==\"Ready\")].status}' | grep -q True"; done
if oct get deploy grafana -n workshop-infra >/dev/null 2>&1; then check P-12 "grafana ready" bash -c "oc get deploy grafana -n workshop-infra -o jsonpath='{.status.readyReplicas}' | grep -q 1"; code=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 15 https://workshop-grafana.$APPS/api/health); [ "$code" = 200 ] && pass "P-12 grafana route 200" || fail "P-12 grafana route $code"; else warn "P-12 grafana not deployed yet"; fi
lm=$(oct get pvc -A --no-headers 2>/dev/null | grep -c ' lmeval-data '); [ "$lm" -ge 15 ] && pass "P-13 lmeval-data PVCs: $lm" || warn "P-13 lmeval-data PVCs: $lm (expected 15 after item 11)"
summary
