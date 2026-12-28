#!/usr/bin/env bash
# Read the exact image configuration from a Docker archive without unpacking it.
set -euo pipefail

archive="${1:?image archive required}"
arch="${2:?architecture required}"
[[ "$arch" == amd64 || "$arch" == arm64 ]] || { echo "Unsupported architecture" >&2; exit 1; }
tag="mcp-satel-integra:candidate-$arch"
config="$(tar -xOf "$archive" manifest.json | jq -er --arg tag "$tag" '
  [.[] | select((.RepoTags // []) | index($tag))] |
  if length == 1 then .[0].Config else error("Expected one tagged image") end')"
# Docker's classic store uses <config digest>.json; its OCI store uses blobs/sha256/.
[[ "$config" =~ ^([0-9a-f]{64}\.json|blobs/sha256/[0-9a-f]{64})$ ]] || { echo "Unexpected configuration path" >&2; exit 1; }
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
tar -xOf "$archive" -- "$config" > "$tmp"
jq -e --arg arch "$arch" --arg revision "${GITHUB_SHA:?}" '
  .architecture == $arch and .os == "linux" and
  .config.Labels["org.opencontainers.image.revision"] == $revision' "$tmp" >/dev/null
sum="$(sha256sum "$tmp")"
digest="${sum%% *}"
[[ "$config" == "$digest.json" || "$config" == "blobs/sha256/$digest" ]] || { echo "Image configuration checksum mismatch" >&2; exit 1; }
printf 'sha256:%s\n' "$digest"
