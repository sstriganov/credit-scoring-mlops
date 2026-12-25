#!/usr/bin/env bash
set -euo pipefail
tool=$(mktemp -d)
curl -fsSL --retry 4 https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz -o "$tool/trivy.tgz"
echo "c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6  $tool/trivy.tgz" | sha256sum -c
tar -xzf "$tool/trivy.tgz" -C "$tool" trivy
mkdir -p build/security
"$tool/trivy" fs --scanners secret --no-progress --exit-code 1 --skip-dirs .git .
"$tool/trivy" config --severity HIGH,CRITICAL --format json --output build/security/config.json infra/terraform
for target in frontend backend; do
  "$tool/trivy" image --scanners vuln --no-progress --image-src docker --severity HIGH,CRITICAL \
    --format json -o "build/security/$target.json" "scoring-$target"
  jq -r --arg name "$target" '[.Results[]?.Vulnerabilities[]?] | [$name, length, (map(select(.Severity=="CRITICAL"))|length)] | @tsv' "build/security/$target.json"
done
