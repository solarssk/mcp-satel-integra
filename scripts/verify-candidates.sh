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
      ([.vulnerabilities[]? | .ratings[]? |
        select(.severity == "high" or .severity == "critical")] | length == 0)' sbom.json
  )
  expected="$(cat "$dir/config.digest")"
  [[ "$expected" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "Invalid expected configuration digest" >&2; exit 1; }
  actual="$(bash scripts/candidate-config.sh "$dir/image.tar" "$arch")"
  [[ "$actual" == "$expected" ]] || { echo "Candidate configuration digest mismatch" >&2; exit 1; }
  printf 'linux/%s config %s\n' "$arch" "$actual"
  image="mcp-satel-integra:candidate-$arch"
  docker load --platform "linux/$arch" -i "$dir/image.tar"
  docker image inspect --platform "linux/$arch" "$image" |
    jq -e --arg arch "$arch" --arg rev "${GITHUB_SHA:?}" '
      .[0] | .Architecture == $arch and .Os == "linux" and
      .Config.Labels["org.opencontainers.image.revision"] == $rev'
done
