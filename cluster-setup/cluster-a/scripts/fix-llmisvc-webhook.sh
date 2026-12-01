#!/usr/bin/env bash
# Work-around for the RHOAI 3.4 operator / 3.5 KServe mix on cluster A (found 2026-12-01):
# the operator-managed webhook config `mutating.odh-model-controller.opendatahub.io` contains the
# "connection-llmisvc-v1alpha1/v1alpha2" entries, but the deployed odh-model-controller does not
# serve those paths -> EVERY create/update/finalizer-removal of an LLMInferenceService fails with
# "failed calling webhook connection-llmisvc-...: the server could not find the requested resource".
# Setting failurePolicy=Ignore on just those two entries unblocks it (data-connection injection is
# still done by the operator's own `connection-llmisvc.opendatahub.io` webhook).
# The operator may revert this on reconcile: re-run this script if the error comes back.
# Usage: ./fix-llmisvc-webhook.sh [--check]
set -euo pipefail
W=mutating.odh-model-controller.opendatahub.io
for name in connection-llmisvc-v1alpha2 connection-llmisvc-v1alpha1; do
  idx=$(oc get mutatingwebhookconfiguration "$W" -o json | python3 -c "import json,sys; print([i for i,w in enumerate(json.load(sys.stdin)['webhooks']) if w['name'].startswith('$name')][0])")
  cur=$(oc get mutatingwebhookconfiguration "$W" -o jsonpath="{.webhooks[$idx].failurePolicy}")
  echo "$name (index $idx): failurePolicy=$cur"
  if [[ "${1:-}" != "--check" && "$cur" != "Ignore" ]]; then
    oc patch mutatingwebhookconfiguration "$W" --type=json -p "[{\"op\":\"test\",\"path\":\"/webhooks/$idx/name\",\"value\":\"$name.odh-model-controller.opendatahub.io\"},{\"op\":\"replace\",\"path\":\"/webhooks/$idx/failurePolicy\",\"value\":\"Ignore\"}]"
  fi
done
echo -n "LLMInferenceService update test: "
oc get llminferenceservice -A -o name | head -1 | xargs -r -I{} sh -c 'ns=$(oc get {} -A -o jsonpath="{.items[0].metadata.namespace}" 2>/dev/null); true'
oc annotate llminferenceservice --all -n poc-maas-lane2 workshop.redhat.com/probe=1 --overwrite --dry-run=server >/dev/null && echo OK || echo FAIL
