#!/usr/bin/env bash
# Verify candidate identity without running containers or contacting a registry.
set -euo pipefail

root="${1:?candidate directory required}"
for arch in amd64 arm64; do
  dir="$root/candidate-$arch"
  (
    cd "$dir"
    sha256sum --check --strict SHA256SUMS
    jq -e '(.components | length) > 0 and
      ((.vulnerabilities // []) | type == "array") and
      ([(.vulnerabilities // [])[] | .ratings[]? |
        select(.severity == "high" or .severity == "critical")] | length == 0)' sbom.json
  )
  id="$(cat "$dir/image.id")"
  [[ "$id" =~ ^sha256:[0-9a-f]{64}$ ]]
  docker load -i "$dir/image.tar"
  docker image inspect mcp-satel-integra:ci |
    jq -e --arg id "$id" --arg arch "$arch" --arg rev "${GITHUB_SHA:?}"       '.[0] | .Id == $id and .Architecture == $arch and .Os == "linux" and
      .Config.Labels["org.opencontainers.image.revision"] == $rev'
  docker tag "$id" "mcp-satel-integra:candidate-$arch"
done
