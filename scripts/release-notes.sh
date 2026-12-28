#!/usr/bin/env bash
set -euo pipefail

version="$(cat VERSION)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
notes="$(awk -v version="$version" '
  $0 == "## [" version "]" { found = 1; next }
  found && /^## / { exit }
  found { print }
' CHANGELOG.md)"
test -n "$notes"
printf '%s\n' "$notes"
