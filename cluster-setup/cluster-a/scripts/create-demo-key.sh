#!/usr/bin/env bash
# Creates a 30-day MaaS key (facilitator subscription) with the maas-smoke ServiceAccount and stores it as
# Secret maas-api-key (key api-key) in workshop-demo and team-1. The key is never printed.
set -euo pipefail
TOK=$(oc create token maas-smoke -n workshop-infra --duration=10m)
KEY=$(curl -sk --max-time 30 -X POST https://maas.apps.ocp.paladinaura.com/maas-api/v1/api-keys \
  -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
  -d '{"name":"workshop-demo","expiresIn":"30d","subscription":"workshop-facilitators"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["key"])')
for ns in workshop-demo team-1; do
  oc create secret generic maas-api-key -n "$ns" --from-literal=api-key="$KEY" --dry-run=client -o yaml | oc apply -f - >/dev/null
  echo "secret maas-api-key written in $ns"
done
