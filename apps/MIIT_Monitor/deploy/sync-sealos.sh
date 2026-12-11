#!/bin/sh
# Run on the data host after MIIT pilot or TIPMIX matching assets update.
set -eu
cd "$(dirname "$0")/../../.."

: "${MARKET_MONITOR_KUBE_CONTEXT:?Set the Sealos Kubernetes context}"
: "${MARKET_MONITOR_NAMESPACE:?Set the Sealos application namespace}"
snapshot_dir="${MARKET_MONITOR_SNAPSHOT_DIR:-apps/MIIT_Monitor/var}"
python="${MARKET_MONITOR_PYTHON:-.venv/bin/python}"
workload="${MARKET_MONITOR_WORKLOAD:-deployment/market-monitor}"

case "${1:-all}" in
  all|miit) set -- miit ;;
  *) printf '%s\n' 'Usage: sync-sealos.sh [all|miit]' >&2; exit 2 ;;
esac

status=0
for source do
  if "$python" -m apps.MIIT_Monitor.backend refresh --source "$source"; then
    if [ "$source" = miit ]; then
      photo_index="$snapshot_dir/miit-photo-index.json"
      if ! kubectl --context "$MARKET_MONITOR_KUBE_CONTEXT" -n "$MARKET_MONITOR_NAMESPACE" \
        exec "$workload" -c snapshot-writer -- \
        python -m apps.MIIT_Monitor.backend export-photo-index > "$photo_index"; then
        status=1
        continue
      fi
      if ! "$python" -m apps.MIIT_Monitor.backend package-photos \
        --installed-index "$photo_index"; then
        status=1
        continue
      fi
      if ! kubectl --context "$MARKET_MONITOR_KUBE_CONTEXT" -n "$MARKET_MONITOR_NAMESPACE" \
        exec -i "$workload" -c snapshot-writer -- \
        python -m apps.MIIT_Monitor.backend import-photos \
        < "$snapshot_dir/miit-photos.tar"; then
        status=1
        continue
      fi
    fi
    kubectl --context "$MARKET_MONITOR_KUBE_CONTEXT" -n "$MARKET_MONITOR_NAMESPACE" \
      exec -i "$workload" -c snapshot-writer -- \
      python -m apps.MIIT_Monitor.backend import-snapshot --source "$source" \
      < "$snapshot_dir/$source.json" || status=1
  else
    status=1
  fi
done
exit "$status"
