#!/usr/bin/env bash
# Live side-by-side load on gemma-agg and gemma-pd in workshop-demo (watch Grafana meanwhile).
# Usage: ./run-load.sh start|stop|status      (re-runnable; start replaces a previous run)
set -euo pipefail
cd "$(dirname "$0")"
NS=workshop-demo
case "${1:-status}" in
  start)
    oc -n $NS create configmap lab3-loadgen --from-file=loadgen.py --dry-run=client -o yaml | oc apply -f - >/dev/null
    oc -n $NS delete job load-gemma-agg load-gemma-pd --ignore-not-found --wait=true >/dev/null
    oc apply -f loadtest.yaml
    echo "started at $(date -u +%Y-%m-%dT%H:%M:%SZ) (phases: conc 8 x5min, 16 x5min, 4 x5min)";;
  stop)
    oc -n $NS delete job load-gemma-agg load-gemma-pd --ignore-not-found;;
  status)
    oc -n $NS get jobs -l workshop.redhat.com/loadtest=true
    for j in load-gemma-agg load-gemma-pd; do echo "== $j"; oc -n $NS logs job/$j --tail=3 2>/dev/null || true; done;;
  *) echo "usage: $0 start|stop|status"; exit 1;;
esac
