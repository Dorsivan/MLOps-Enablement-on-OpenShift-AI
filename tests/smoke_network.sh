#!/usr/bin/env bash
# Regression test for the OVN route fix (2026-11-29): both routers reach data-science-gateway,
# gpu-worker-1 path to registry works (via route state), the two fixed routes are dst-ip.
set -uo pipefail; cd "$(dirname "$0")"; source lib.sh
IP=$(oct get pod -n openshift-ingress -l gateway.networking.k8s.io/gateway-name=data-science-gateway -o jsonpath='{.items[0].status.podIP}')
for r in $(oct get pods -n openshift-ingress -o name | grep router-default); do
  code=$(timeout 30 oc exec -n openshift-ingress ${r#pod/} -- curl -sk -o /dev/null -w '%{http_code}' --max-time 8 https://$IP:443/mlflow/version 2>/dev/null)
  [[ "$code" =~ ^(200|302|401)$ ]] && pass "N-01 ${r#pod/} -> data-science-gateway ($code)" || fail "N-01 ${r#pod/} -> data-science-gateway ($code)"
done
TOK=$(oc whoami -t 2>/dev/null || true); [ -n "$TOK" ] || TOK=$(oc create token default -n user1 --duration=15m); ok=0; for i in $(seq 20); do c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 10 -H "Authorization: Bearer $TOK" $MLFLOW_URL/version); [ "$c" = 200 ] && ok=$((ok+1)); done
[ $ok -eq 20 ] && pass "N-02 public MLflow 20/20" || fail "N-02 public MLflow $ok/20"
route() { local n=$1 pfx=$2; P=$(oct get pods -n openshift-ovn-kubernetes -o name --field-selector spec.nodeName=$n | grep ovnkube-node); timeout 30 oc exec -n openshift-ovn-kubernetes $P -c nbdb -- ovn-nbctl --no-leader-only lr-route-list ovn_cluster_router 2>/dev/null | grep " $pfx "; }
r0=$(route ocp-gpu-worker-0 10.128.2.0/23); echo "$r0" | grep -q dst-ip && ! echo "$r0" | grep -q src-ip && pass "N-03 worker-0 route 10.128.2.0/23 dst-ip" || fail "N-03 worker-0 route: '$r0'"
r1=$(route ocp-gpu-worker-1 10.130.2.0/23); echo "$r1" | grep -q dst-ip && ! echo "$r1" | grep -q src-ip && pass "N-04 worker-1 route 10.130.2.0/23 dst-ip" || fail "N-04 worker-1 route: '$r1'"
# All nodes: any remote /23 route with src-ip via 100.88.* is the bug pattern
for P in $(oct get pods -n openshift-ovn-kubernetes -o name | grep ovnkube-node); do
  b=$(timeout 30 oc exec -n openshift-ovn-kubernetes ${P#pod/} -c nbdb -- ovn-nbctl --no-leader-only lr-route-list ovn_cluster_router 2>/dev/null | grep -E '/23 +100\.88\.[0-9.]+ +src-ip' || true)
  [ -n "$b" ] && fail "N-05 stale src-ip route on ${P#pod/}: $b"
done; [ $FAIL -eq 0 ] && pass "N-05 no stale src-ip inter-node routes"
summary
