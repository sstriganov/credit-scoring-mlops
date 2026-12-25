#!/usr/bin/env bash
set -euo pipefail
ns=${1:?namespace}
[[ "$ns" == scoring-staging || "$ns" == scoring-production ]]
[[ ${API_KEY:-} =~ ^[A-Za-z0-9_-]{32,128}$ ]] || { echo "Invalid API_KEY" >&2; exit 1; }
{
  printf 'API_KEY=%s\n' "$API_KEY"
  if [[ -n ${STORE_BUCKET:-} ]]; then
    printf 'AWS_ACCESS_KEY_ID=%s\n' "${AWS_ACCESS_KEY_ID:?}"
    printf 'AWS_SECRET_ACCESS_KEY=%s\n' "${AWS_SECRET_ACCESS_KEY:?}"
  fi
} | kubectl -n "$ns" create secret generic scoring-credentials \
  --from-env-file=/dev/stdin --dry-run=client -o yaml | kubectl apply --server-side -f -
