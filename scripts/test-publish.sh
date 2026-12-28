#!/usr/bin/env bash
# Exercise the release orchestration without any registry, GitHub or secret access.
set -euo pipefail

TEST_DIR="$(mktemp -d)"
export TEST_DIR
trap 'rm -rf "$TEST_DIR"' EXIT
mkdir "$TEST_DIR/bin"
export PATH="$TEST_DIR/bin:$PATH"
export GITHUB_REF=refs/heads/main GITHUB_EVENT_NAME=workflow_dispatch
export GITHUB_REPOSITORY=solarssk/mcp-satel-integra GITHUB_ACTOR=fixture
export GITHUB_RUN_ID=1 GITHUB_RUN_ATTEMPT=1 GH_TOKEN=synthetic-fixture
export GITHUB_SHA=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
export AMD_ID="sha256:$(printf '1%.0s' {1..64})"
export ARM_ID="sha256:$(printf '2%.0s' {1..64})"
export AMD_DIGEST="sha256:$(printf 'a%.0s' {1..64})"
export ARM_DIGEST="sha256:$(printf 'b%.0s' {1..64})"
export INDEX_DIGEST="sha256:$(printf 'c%.0s' {1..64})"

cat > "$TEST_DIR/bin/docker" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  load) cat "${@: -1}" > "$TEST_DIR/loaded" ;;
  image)
    arch="$(cat "$TEST_DIR/loaded")"
    id="$AMD_ID"
    if [[ "$arch" == arm64 ]]; then id="$ARM_ID"; fi
    jq -n --arg id "$id" --arg arch "$arch" --arg rev "$GITHUB_SHA"       '[{Id:$id,Architecture:$arch,Os:"linux",Config:{Labels:{"org.opencontainers.image.revision":$rev}}}]'
    ;;
  tag|logout) ;;
  login) cat >/dev/null ;;
  push)
    test "$2" = --platform
    printf 'pushed %s\n' "$4" >> "$TEST_DIR/pushes"
    digest="$AMD_DIGEST"
    if [[ "$3" == linux/arm64 ]]; then digest="$ARM_DIGEST"; fi
    printf 'fixture: digest: %s size: 123\n' "$digest"
    ;;
  buildx)
    case "$3" in
      create) touch "$TEST_DIR/index" ;;
      inspect)
        if [[ "$4" == --raw ]]; then
          case "$5" in
            *@"$AMD_DIGEST")
              id="$AMD_ID"
              if [[ "${BAD_MANIFEST:-0}" == 1 ]]; then id="$ARM_ID"; fi
              jq -n --arg id "$id" '{config:{digest:$id}}'
              ;;
            *@"$ARM_DIGEST") jq -n --arg id "$ARM_ID" '{config:{digest:$id}}' ;;
            *@"$INDEX_DIGEST")
              jq -n --arg amd "$AMD_DIGEST" --arg arm "$ARM_DIGEST"                 '{manifests:[{digest:$amd,platform:{architecture:"amd64",os:"linux"}},{digest:$arm,platform:{architecture:"arm64",os:"linux"}}]}'
              ;;
            *) exit 2 ;;
          esac
        else
          test -f "$TEST_DIR/index"
          printf 'Digest: %s\n' "$INDEX_DIGEST"
        fi
        ;;
      *) exit 2 ;;
    esac
    ;;
  *) exit 2 ;;
esac
STUB
cat > "$TEST_DIR/bin/git" <<'STUB'
#!/usr/bin/env bash
test "$1" = ls-remote
STUB
cat > "$TEST_DIR/bin/gh" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" = api ]]; then
  if [[ "${EXISTING_RELEASE:-0}" = 1 ]]; then printf 'v%s\n' "$(cat VERSION)"; fi
elif [[ "$1 $2" = "release create" ]]; then
  printf '%s\n' "$@" > "$TEST_DIR/release"
  for arg in "$@"; do
    if [[ "$arg" == */image-digests.txt ]]; then cp "$arg" "$TEST_DIR/digests"; fi
  done
else
  exit 2
fi
STUB
chmod +x "$TEST_DIR/bin/"*

for arch in amd64 arm64; do
  dir="$TEST_DIR/candidate-$arch"
  mkdir "$dir"
  id="$AMD_ID"
  if [[ "$arch" == arm64 ]]; then id="$ARM_ID"; fi
  printf '%s\n' "$id" > "$dir/image.id"
  printf '%s\n' "$arch" > "$dir/image.tar"
  printf '{"components":[{"name":"fixture"}],"vulnerabilities":[]}\n' > "$dir/sbom.json"
  (cd "$dir"; sha256sum image.id image.tar sbom.json > SHA256SUMS)
done

# An existing release is refused before any push.
if EXISTING_RELEASE=1 bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Existing version was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/pushes"
# A mismatch between scanned image ID and registry manifest prevents release creation.
if BAD_MANIFEST=1 bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Mismatched manifest was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/release"
test ! -e "$TEST_DIR/index"

bash scripts/publish-release.sh "$TEST_DIR"
grep -Fxq -- "--draft" "$TEST_DIR/release"
grep -Fxq "$GITHUB_SHA" "$TEST_DIR/release"
grep -Fxq "v$(cat VERSION)" "$TEST_DIR/release"
grep -Fxq "multi-platform ghcr.io/$GITHUB_REPOSITORY@$INDEX_DIGEST" "$TEST_DIR/digests"
