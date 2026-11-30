#!/usr/bin/env bash
# Runs every smoke test and prints a PASS/FAIL summary. MAAS_KEY optional (enables model tests).
cd "$(dirname "$0")"; rc=0; declare -A R
for t in smoke_platform.sh smoke_network.sh smoke_gpu_placement.sh smoke_maas.sh; do echo "===== $t"; if timeout 900 bash $t; then R[$t]=PASS; else R[$t]=FAIL; rc=1; fi; done
echo "===== smoke_mlflow.py"; if python3 -c "import mlflow" 2>/dev/null; then if timeout 300 python3 smoke_mlflow.py; then R[smoke_mlflow.py]=PASS; else R[smoke_mlflow.py]=FAIL; rc=1; fi; else R[smoke_mlflow.py]=SKIP; echo "mlflow not installed"; fi
echo; echo "================ SUMMARY"; for k in smoke_platform.sh smoke_network.sh smoke_gpu_placement.sh smoke_maas.sh smoke_mlflow.py; do printf "%-26s %s\n" "$k" "${R[$k]}"; done
exit $rc
