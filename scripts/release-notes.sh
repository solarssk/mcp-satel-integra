#!/usr/bin/env bash
set -euo pipefail

version="$(cat VERSION)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Invalid release version" >&2; exit 1; }
notes="$(awk -v version="$version" '
  $0 == "## [" version "]" { found = 1; next }
  found && /^## / { exit }
  found { print }
' CHANGELOG.md)"
test -n "$notes"
# GitHub Releases render outside the source tree. Point readers to the
# documentation shipped with this revision even after main has advanced.
if [[ -n "${GITHUB_SHA:-}" ]]; then
  [[ "$GITHUB_SHA" =~ ^([0-9a-f]{40}|[0-9a-f]{64})$ ]] || { echo "Invalid release revision" >&2; exit 1; }
  base="https://github.com/solarssk/mcp-satel-integra/blob/$GITHUB_SHA"
  printf '%s\n' "$notes" |
    sed -E "s|\\]\\(([A-Za-z0-9_./-]+\\.md)(#[A-Za-z0-9_-]+)?\\)|]($base/\\1\\2)|g"
else
  printf '%s\n' "$notes"
fi
