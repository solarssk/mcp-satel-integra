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
  image="mcp-satel-integra:candidate-$arch"
  docker load --platform "linux/$arch" -i "$dir/image.tar"
  docker image inspect --platform "linux/$arch" "$image" |
    jq -c '.[0] | {Id,Architecture,Os,revision:.Config.Labels["org.opencontainers.image.revision"]}'
  docker image inspect --platform "linux/$arch" "$image" |
    jq -e --arg id "$id" --arg arch "$arch" --arg rev "${GITHUB_SHA:?}"       '.[0] | .Id == $id and .Architecture == $arch and .Os == "linux" and
      .Config.Labels["org.opencontainers.image.revision"] == $rev'
done
