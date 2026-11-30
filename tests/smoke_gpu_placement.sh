#!/usr/bin/env bash
# GPU taint holds; workshop non-GPU pods never on GPU nodes; workshop GPU pods tolerate.
set -uo pipefail; cd "$(dirname "$0")"; source lib.sh
gpu=$(oct get nodes -l nvidia.com/gpu.present=true -o name | sed 's#node/##')
for n in $gpu; do check G-01 "$n tainted nvidia.com/gpu NoSchedule" bash -c "oc get node $n -o jsonpath='{.spec.taints}' | grep -q '\"key\":\"nvidia.com/gpu\"'"; done
bad=$(oct get pods -A -o json --field-selector status.phase=Running | python3 -c "
import json,sys
gpu=set('''$gpu'''.split())
ws=lambda ns: ns.startswith(('user','team-','workshop-'))
out=[]
for p in json.load(sys.stdin)['items']:
  ns=p['metadata']['namespace']; n=p['spec'].get('nodeName')
  if not ws(ns) or n not in gpu: continue
  wantsgpu=any('nvidia.com/gpu' in (c.get('resources',{}).get('limits') or {}) for c in p['spec']['containers'])
  if not wantsgpu and not p['metadata']['name'].startswith(('ds-pipeline','mariadb-dspa')): out.append(f'{ns}/{p[\"metadata\"][\"name\"]}@{n}')
print(' '.join(out))")
[ -z "$bad" ] && pass "G-02 no non-GPU workshop pods on GPU nodes" || fail "G-02 non-GPU workshop pods on GPU nodes: $bad"
dspa=$(oct get pods -A -o wide --no-headers 2>/dev/null | grep -E '^team-[0-9] ' | grep -E 'ocp-gpu-worker' | wc -l); [ "$dspa" -eq 0 ] && pass "G-03 no team pipeline pods on GPU nodes" || warn "G-03 $dspa team pipeline pods still on GPU nodes (DSPA has no placement field; pre-taint pods)"
for f in ../cluster-setup/cluster-a/shared-model ../labs/03-optimized-serving/manifests/plain-vllm ../labs/03-optimized-serving/overlays/teams/team-1/aggregated ../labs/03-optimized-serving/overlays/teams/team-1/pd; do check G-04 "manifest tolerates GPU taint: ${f#../}" bash -c "oc kustomize $f | grep -q 'key: nvidia.com/gpu'"; done
summary
