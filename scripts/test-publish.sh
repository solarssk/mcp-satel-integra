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
export AMD_DIGEST ARM_DIGEST INDEX_DIGEST
AMD_DIGEST="sha256:$(printf 'a%.0s' {1..64})"
ARM_DIGEST="sha256:$(printf 'b%.0s' {1..64})"
INDEX_DIGEST="sha256:$(printf 'c%.0s' {1..64})"
export ACCEPTED_INDEX="$INDEX_DIGEST"

cat > "$TEST_DIR/bin/docker" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  load)
    archive="${@: -1}"
    config="$(tar -xOf "$archive" manifest.json | jq -er '.[0].Config')"
    tar -xOf "$archive" -- "$config" | jq -er '.architecture' > "$TEST_DIR/loaded"
    ;;
  image)
    arch="$(cat "$TEST_DIR/loaded")"
    jq -n --arg arch "$arch" --arg rev "$GITHUB_SHA" \
      '[{Architecture:$arch,Os:"linux",Config:{Labels:{"org.opencontainers.image.revision":$rev}}}]'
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
      create)
        test "$4" = --tag
        printf '%s\n' "$5" > "$TEST_DIR/index"
        printf '%s\n' "${@:6}" > "$TEST_DIR/index-sources"
        ;;
      inspect)
        if [[ "$4" == --raw ]]; then
          case "$5" in
            *@"$AMD_DIGEST")
              id="$AMD_ID"
              if [[ "${BAD_MANIFEST:-0}" == 1 ]]; then id="$ALT_AMD_ID"; fi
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
          digest="$INDEX_DIGEST"
          if [[ "${BAD_PROMOTION:-0}" == 1 ]]; then digest="$AMD_DIGEST"; fi
          printf 'Digest: %s\n' "$digest"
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
set -eu
test "$1" = ls-remote
touch "$TEST_DIR/git-called"
STUB
cat > "$TEST_DIR/bin/gh" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
touch "$TEST_DIR/gh-called"
if [[ "$1" = api ]]; then
  if [[ "${EXISTING_RELEASE:-0}" = 1 ]]; then printf 'v%s\n' "$(cat VERSION)"; fi
elif [[ "$1 $2" = "release create" ]]; then
  printf '%s\n' "$@" > "$TEST_DIR/release"
  for arg in "$@"; do
    if [[ "$arg" == */notes.md ]]; then cp "$arg" "$TEST_DIR/notes.md"; fi
    if [[ "$arg" == */image-digests.txt ]]; then cp "$arg" "$TEST_DIR/digests"; fi
  done
else
  exit 2
fi
STUB
chmod +x "$TEST_DIR/bin/"*
# A noexec temporary directory can make PATH silently skip the fixtures.
# Stop before invoking any release script if a real client would be reached.
for client in docker git gh; do
  stub="$TEST_DIR/bin/$client"
  if [[ ! -x "$stub" || "$(command -v "$client")" != "$stub" ]]; then
    echo "Cannot execute the $client fixture. Use an executable TMPDIR." >&2
    exit 1
  fi
done

for arch in amd64 arm64; do
  dir="$TEST_DIR/candidate-$arch"
  mkdir "$dir"
  scratch="$TEST_DIR/archive-$arch"
  mkdir -p "$scratch/blobs/sha256"
  jq -n --arg arch "$arch" --arg rev "$GITHUB_SHA" \
    '{architecture:$arch,os:"linux",config:{Labels:{"org.opencontainers.image.revision":$rev}}}' > "$scratch/config.json"
  sum="$(sha256sum "$scratch/config.json")"
  digest="${sum%% *}"
  if [[ "$arch" == amd64 ]]; then
    config="$digest.json"
    export AMD_ID="sha256:$digest"
  else
    config="blobs/sha256/$digest"
    export ARM_ID="sha256:$digest"
  fi
  mv "$scratch/config.json" "$scratch/$config"
  jq -n --arg config "$config" --arg tag "mcp-satel-integra:candidate-$arch" \
    '[{Config:$config,RepoTags:[$tag],Layers:[]}]' > "$scratch/manifest.json"
  tar -cf "$dir/image.tar" -C "$scratch" manifest.json "$config"
  printf 'sha256:%s\n' "$digest" > "$dir/config.digest"
  printf '{"components":[{"name":"fixture"}],"vulnerabilities":[]}\n' > "$dir/sbom.json"
  (cd "$dir"; sha256sum config.digest image.tar sbom.json > SHA256SUMS)
done

# A different amd64 configuration with the same revision models a rebuilt image.
alternate="$(jq -cn --arg rev "$GITHUB_SHA"   '{architecture:"amd64",os:"linux",config:{Labels:{"org.opencontainers.image.revision":$rev,"fixture":"rebuilt"}}}' | sha256sum)"
export ALT_AMD_ID="sha256:${alternate%% *}"

# The wrong platform or a substituted configuration digest must be rejected.
if bash scripts/candidate-config.sh "$TEST_DIR/candidate-amd64/image.tar" arm64; then
  echo "Wrong platform was accepted" >&2
  exit 1
fi
dir="$TEST_DIR/candidate-amd64"
printf '%s\n' "$ARM_ID" > "$dir/config.digest"
(cd "$dir"; sha256sum config.digest image.tar sbom.json > SHA256SUMS)
if bash scripts/verify-candidates.sh "$TEST_DIR"; then
  echo "Mismatched config digest was accepted" >&2
  exit 1
fi
printf '%s\n' "$AMD_ID" > "$dir/config.digest"
(cd "$dir"; sha256sum config.digest image.tar sbom.json > SHA256SUMS)

# Test the source links independently of the current changelog wording.
notes_script="$PWD/scripts/release-notes.sh"
(
  mkdir "$TEST_DIR/notes"
  cd "$TEST_DIR/notes"
  printf '1.2.3\n' > VERSION
  printf '%s\n' '## [1.2.3]' '[Start](README.pl.md) [Next](docs/setup.md#docker) [External](https://example.org/a.md)' > CHANGELOG.md
  short_sha="${GITHUB_SHA:0:40}"
  base="https://github.com/$GITHUB_REPOSITORY/blob/$short_sha"
  GITHUB_SHA="$short_sha" bash "$notes_script" > rendered
  grep -Fxq "[Start]($base/README.pl.md) [Next]($base/docs/setup.md#docker) [External](https://example.org/a.md)" rendered
  GITHUB_SHA="" bash "$notes_script" > rendered
  grep -Fq '[Start](README.pl.md)' rendered
  if GITHUB_SHA=invalid bash "$notes_script"; then
    echo "Invalid revision was accepted in release notes" >&2
    exit 1
  fi
)

# A stable release requires an explicit accepted digest, not a tag or omitted input.
for accepted in "" "candidate-floating" "$AMD_DIGEST"; do
  if ACCEPTED_INDEX="$accepted" bash scripts/publish-release.sh "$TEST_DIR"; then
    echo "Missing or invalid accepted index was accepted" >&2
    exit 1
  fi
  test ! -e "$TEST_DIR/index"
  test ! -e "$TEST_DIR/pushes"
  test ! -e "$TEST_DIR/release"
done

# An existing release is refused before any push.
if EXISTING_RELEASE=1 bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Existing version was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/pushes"
# A different image configuration at the same revision cannot substitute for the accepted index.
if BAD_MANIFEST=1 bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Mismatched manifest was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/release"
test ! -e "$TEST_DIR/index"
test ! -e "$TEST_DIR/pushes"

# A registry response reporting a different promoted index must not create a release.
if BAD_PROMOTION=1 bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Different promoted index was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/release"
test ! -e "$TEST_DIR/pushes"
rm -f "$TEST_DIR/index" "$TEST_DIR/index-sources"

bash scripts/publish-release.sh "$TEST_DIR"
test ! -e "$TEST_DIR/pushes"
test "$(cat "$TEST_DIR/index-sources")" = "ghcr.io/$GITHUB_REPOSITORY@$ACCEPTED_INDEX"
grep -Fxq -- "--draft" "$TEST_DIR/release"
grep -Fq "ghcr.io/$GITHUB_REPOSITORY@$INDEX_DIGEST" "$TEST_DIR/notes.md"
if grep -Eq '\]\([A-Za-z0-9_./-]+\.md([#)]|$)' "$TEST_DIR/notes.md"; then
  echo "Release guide links must target the tested revision" >&2
  exit 1
fi
grep -Fxq "$GITHUB_SHA" "$TEST_DIR/release"
grep -Fxq "v$(cat VERSION)" "$TEST_DIR/release"
grep -Fxq "multi-platform ghcr.io/$GITHUB_REPOSITORY@$INDEX_DIGEST" "$TEST_DIR/digests"

if grep -Fq 'acceptance.md' "$TEST_DIR/release"; then
  echo "Staging checklist leaked into the release" >&2
  exit 1
fi

# A main push may publish immutable staging evidence, never a stable release.
rm -f "$TEST_DIR/index" "$TEST_DIR/pushes" "$TEST_DIR/release" "$TEST_DIR/gh-called" "$TEST_DIR/git-called"
if GITHUB_EVENT_NAME=push GITHUB_RUN_ATTEMPT=bad bash scripts/publish-release.sh "$TEST_DIR" candidate "$TEST_DIR/staging"; then
  echo "Invalid run attempt was accepted" >&2
  exit 1
fi
if GITHUB_EVENT_NAME=push GITHUB_REPOSITORY=someone/mcp-satel-integra bash scripts/publish-release.sh "$TEST_DIR" candidate "$TEST_DIR/staging"; then
  echo "Fork candidate publication was accepted" >&2
  exit 1
fi
if GITHUB_REPOSITORY=someone/mcp-satel-integra bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Fork stable publication was accepted" >&2
  exit 1
fi
if GITHUB_EVENT_NAME=pull_request bash scripts/publish-release.sh "$TEST_DIR" candidate "$TEST_DIR/staging"; then
  echo "PR candidate publication was accepted" >&2
  exit 1
fi
if GITHUB_EVENT_NAME=push GITHUB_REF=refs/heads/feature bash scripts/publish-release.sh "$TEST_DIR" candidate "$TEST_DIR/staging"; then
  echo "Non-main candidate publication was accepted" >&2
  exit 1
fi
if GITHUB_EVENT_NAME=push bash scripts/publish-release.sh "$TEST_DIR"; then
  echo "Implicit stable release was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/pushes"
GITHUB_EVENT_NAME=push bash scripts/publish-release.sh "$TEST_DIR" candidate "$TEST_DIR/staging"
grep -Fxq "ghcr.io/$GITHUB_REPOSITORY:candidate-$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" "$TEST_DIR/index"
grep -Fxq "ghcr.io/$GITHUB_REPOSITORY@$AMD_DIGEST" "$TEST_DIR/index-sources"
grep -Fxq "ghcr.io/$GITHUB_REPOSITORY@$ARM_DIGEST" "$TEST_DIR/index-sources"
test ! -e "$TEST_DIR/release"
test ! -e "$TEST_DIR/gh-called"
test ! -e "$TEST_DIR/git-called"
grep -Fxq "multi-platform ghcr.io/$GITHUB_REPOSITORY@$INDEX_DIGEST" "$TEST_DIR/staging/image-digests.txt"
(
  cd "$TEST_DIR/staging"
  sha256sum --check --strict SHA256SUMS
  repo="https://github.com/$GITHUB_REPOSITORY"
  grep -Fq "$repo/commit/$GITHUB_SHA" acceptance.md
  grep -Fq "$repo/actions/runs/$GITHUB_RUN_ID/attempts/$GITHUB_RUN_ATTEMPT" acceptance.md
  grep -Fq "$repo/blob/$GITHUB_SHA/RELEASE.md#compare-reads-on-the-bench" acceptance.md
  grep -Fxq "export SATEL_IMAGE='ghcr.io/$GITHUB_REPOSITORY@$INDEX_DIGEST'" acceptance.md
  grep -Fq 'up -d --no-build' acceptance.md
  if grep -Eq '@[A-Z]+@' acceptance.md || grep -Fq "$GH_TOKEN" acceptance.md; then
    echo "Invalid staging checklist" >&2
    exit 1
  fi
  printf 'modified\n' >> acceptance.md
  if sha256sum --check --strict SHA256SUMS >/dev/null 2>&1; then
    echo "Modified checklist passed verification" >&2
    exit 1
  fi
)
rm -f "$TEST_DIR/pushes"
if GITHUB_EVENT_NAME=push bash scripts/publish-release.sh "$TEST_DIR" candidate "$TEST_DIR/second-staging"; then
  echo "Existing candidate tag was accepted" >&2
  exit 1
fi
test ! -e "$TEST_DIR/pushes"
test ! -e "$TEST_DIR/second-staging"
