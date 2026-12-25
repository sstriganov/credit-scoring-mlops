#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
mode=${1:-install}

release() {
  local name=$1 chart=$2 version=$3 repo=$4 values=$5
  local options=(--namespace monitoring --repo "$repo" --version "$version" --values "$values")
  if [[ $mode == --render ]]; then
    helm template "$name" "$chart" "${options[@]}" --kube-version 1.32.0 \
      --api-versions monitoring.coreos.com/v1 >/dev/null
    printf '%s %s OK\n' "$chart" "$version"
  else
    helm upgrade --install "$name" "$chart" "${options[@]}" --atomic --timeout 12m
  fi
}

case "$mode" in
  install)
    if [[ ${ALERT_WEBHOOK_URL:-} != https://?* ]]; then
      echo 'Нужен HTTPS-адрес ALERT_WEBHOOK_URL' >&2
      exit 1
    fi
    kubectl get namespace scoring-production scoring-staging >/dev/null
    kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
    printf '%s' "$ALERT_WEBHOOK_URL" |
      kubectl -n monitoring create secret generic scoring-receiver \
        --from-file=url=/dev/stdin --dry-run=client -o yaml |
      kubectl apply --server-side --field-manager=scoring-monitoring -f -
    unset ALERT_WEBHOOK_URL
    kubectl apply -f logs.yaml
    ;;
  --render) ;;
  *) echo 'bash monitoring/install.sh [--render]' >&2; exit 2 ;;
esac

release metrics kube-prometheus-stack 96.9.5 https://prometheus-community.github.io/helm-charts stack.yaml
release loki loki 22.6.1 https://grafana-community.github.io/helm-charts loki.yaml
release alloy alloy 1.17.0 https://grafana.github.io/helm-charts alloy.yaml

if [[ $mode == install ]]; then
  kubectl apply -f scoring.yaml
  kubectl -n monitoring create configmap scoring-dashboards \
    --from-file=dashboards --dry-run=client -o yaml |
    kubectl label --local -f - grafana_dashboard=1 -o yaml |
    kubectl apply -f -
  kubectl -n monitoring rollout status statefulset/prometheus-metrics-prometheus --timeout=5m
  kubectl -n monitoring rollout status statefulset/alertmanager-metrics-alertmanager --timeout=5m
fi
