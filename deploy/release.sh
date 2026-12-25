#!/usr/bin/env bash
set -euo pipefail
[[ "$TARGET" == staging || "$TARGET" == production ]]
ns="scoring-$TARGET"
export KUBECONFIG
KUBECONFIG=$(mktemp)
cleanup() {
  if [[ -n ${forward_pid:-} ]]; then kill "$forward_pid" 2>/dev/null || true; fi
  rm -f -- "$KUBECONFIG"
}
trap cleanup EXIT
printf '%s' "${KUBECONFIG_B64:?}" | base64 --decode > "$KUBECONFIG"
unset KUBECONFIG_B64
kubectl -n "$ns" get secret scoring-credentials scoring-tls -o name
before=$(helm list --all -n "$ns" --filter '^scoring$' -o json)
if ! jq -e 'length == 0 or .[0].status == "deployed"' <<< "$before" >/dev/null; then
  echo "Resolve the previous Helm release before deploying" >&2
  exit 1
fi
last=$(jq -r '.[0].revision // empty' <<< "$before")
helm upgrade --install scoring deploy/chart -n "$ns" --atomic --wait --timeout 7m \
  -f "deploy/$TARGET.yaml" --set-string "host=${INGRESS_HOST:?}" \
  --set-string "registry=ghcr.io/${GITHUB_REPOSITORY,,}" --set-string "tag=$GITHUB_SHA" \
  --set-string "bucket=${STORE_BUCKET:-}" --set-string "pullSecret=${PULL_SECRET:-}"
rollback() {
  echo "Release check failed in $ns" >&2
  if [[ -n "$last" ]]; then
    helm rollback scoring "$last" -n "$ns" --wait --timeout 6m
  else
    helm uninstall scoring -n "$ns" --wait --timeout 3m
  fi
  exit 1
}
python3 scripts/smoke.py --url "https://$INGRESS_HOST" || rollback
kubectl -n monitoring port-forward service/metrics-prometheus 19090:9090 >/dev/null &
forward_pid=$!
query="up{namespace=\"$ns\",service=\"backend\"} == 1"
for attempt in {1..18}; do
  sleep 5
  pods=$(kubectl -n "$ns" get pods -l app.kubernetes.io/name=backend -o json |
    jq -c --arg tag ":$GITHUB_SHA" '[.items[] | select(.metadata.deletionTimestamp==null and (.spec.containers[0].image|endswith($tag))) | .metadata.name]') || continue
  if curl -fsSG --max-time 4 --data-urlencode "query=$query" http://127.0.0.1:19090/api/v1/query |
      jq -e --argjson pods "$pods" '($pods|length)>0 and (($pods - [.data.result[].metric.pod])|length)==0' >/dev/null; then
    python3 scripts/smoke.py --url "https://$INGRESS_HOST" || rollback
    exit 0
  fi
done
rollback
