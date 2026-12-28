#!/usr/bin/env bash
# Publish verified main-branch candidates; stable publication still requires dispatch.
set -euo pipefail

root="${1:?candidate directory required}"
[[ "${GITHUB_REF:?}" == refs/heads/main ]]
[[ "${GITHUB_SHA:?}" =~ ^([0-9a-f]{40}|[0-9a-f]{64})$ ]]
[[ "${GITHUB_REPOSITORY:?}" == solarssk/mcp-satel-integra ]]
[[ "${GITHUB_RUN_ID:?}" =~ ^[0-9]+$ && "${GITHUB_RUN_ATTEMPT:?}" =~ ^[0-9]+$ ]]
mode="${2:-release}"
case "$mode" in
  release)
    [[ "${GITHUB_EVENT_NAME:?}" == workflow_dispatch ]]
    [[ "${ACCEPTED_INDEX:?bench-accepted staging index required}" =~ ^sha256:[0-9a-f]{64}$ ]]
    tag="v$(cat VERSION)"
    [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
    ;;
  candidate)
    [[ "${GITHUB_EVENT_NAME:?}" == push ]]
    destination="${3:?candidate evidence destination required}"
    test ! -e "$destination"
    tag="candidate-${GITHUB_SHA}-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
    ;;
  *) echo "Unsupported publish mode" >&2; exit 1 ;;
esac
image="ghcr.io/$GITHUB_REPOSITORY"
out="$(mktemp -d)"
trap 'rm -rf "$out"; docker logout ghcr.io >/dev/null 2>&1 || true' EXIT

bash scripts/verify-candidates.sh "$root"

if [[ "$mode" == release ]]; then
  bash scripts/release-notes.sh > "$out/notes.md"

  # Don't replace a published version or its existing draft.
  gh api --paginate "repos/$GITHUB_REPOSITORY/releases?per_page=100" --jq '.[].tag_name' > "$out/releases"
  if grep -Fxq "$tag" "$out/releases"; then
    echo "Release $tag already exists" >&2
    exit 1
  fi
  git ls-remote --tags origin "refs/tags/$tag" > "$out/tags"
  test ! -s "$out/tags"
fi
printf '%s' "${GH_TOKEN:?}" | docker login ghcr.io --username "${GITHUB_ACTOR:?}" --password-stdin
if docker buildx imagetools inspect "$image:$tag" >/dev/null 2>&1; then
  echo "Image tag $tag already exists" >&2
  exit 1
fi

refs=()
if [[ "$mode" == release ]]; then
  # Read the accepted index by digest, never a mutable staging tag.
  docker buildx imagetools inspect --raw "$image@$ACCEPTED_INDEX" > "$out/accepted-index.json"
  jq -e '(.manifests | length) == 2' "$out/accepted-index.json"
fi
for arch in amd64 arm64; do
  if [[ "$mode" == release ]]; then
    digest="$(jq -er --arg arch "$arch" '
      [.manifests[] | select(.platform.os == "linux" and .platform.architecture == $arch)] |
      if length == 1 then .[0].digest else error("Expected one platform") end' "$out/accepted-index.json")"
  else
    ref="$image:run-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}-$arch"
    docker tag "mcp-satel-integra:candidate-$arch" "$ref"
    docker push --platform "linux/$arch" "$ref" | tee "$out/push-$arch.log"
    digest="$(sed -nE 's/^.*digest: (sha256:[0-9a-f]{64}) size: [0-9]+[[:space:]]*$/\1/p' "$out/push-$arch.log")"
  fi
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
  config="$(cat "$root/candidate-$arch/config.digest")"
  # The registry manifest must reference the same image configuration scanned by CI.
  docker buildx imagetools inspect --raw "$image@$digest" |
    jq -e --arg config "$config" '.config.digest == $config'
  refs+=("$image@$digest")
  printf 'linux/%s %s\n' "$arch" "$image@$digest" >> "$out/image-digests.txt"
  cp "$root/candidate-$arch/sbom.json" "$out/sbom-$arch.json"
done

if [[ "$mode" == release ]]; then
  # Copy the accepted index verbatim; rebuilding an index can change its digest.
  docker buildx imagetools create --tag "$image:$tag" "$image@$ACCEPTED_INDEX"
else
  docker buildx imagetools create --tag "$image:$tag" "${refs[@]}"
fi
index="$(docker buildx imagetools inspect "$image:$tag" | awk '/^Digest:/ { print $2 }')"
[[ "$index" =~ ^sha256:[0-9a-f]{64}$ ]]
if [[ "$mode" == release ]]; then
  [[ "$index" == "$ACCEPTED_INDEX" ]]
fi
docker buildx imagetools inspect --raw "$image@$index" |
  jq -e --arg amd "${refs[0]#*@}" --arg arm "${refs[1]#*@}" '
    (.manifests | length) == 2 and
    ([.manifests[] | select(.digest == $amd and .platform.os == "linux" and .platform.architecture == "amd64")] | length) == 1 and
    ([.manifests[] | select(.digest == $arm and .platform.os == "linux" and .platform.architecture == "arm64")] | length) == 1'
printf 'multi-platform %s\n' "$image@$index" >> "$out/image-digests.txt"
(
  cd "$out"
  sha256sum sbom-amd64.json sbom-arm64.json image-digests.txt > SHA256SUMS
)
if [[ "$mode" == candidate ]]; then
  mkdir -- "$destination"
  cp "$out"/sbom-*.json "$out/image-digests.txt" "$out/SHA256SUMS" "$destination/"
  printf 'Staging candidate: %s:%s\nPin %s@%s\n' "$image" "$tag" "$image" "$index"
  exit 0
fi
{
  printf '\n## Container images\n\n'
  printf 'Pull `%s:%s` or pin the verified index digest `%s@%s`.\n' "$image" "$tag" "$image" "$index"
  printf 'Per-platform digests, SBOMs and checksums are attached.\n'
} >> "$out/notes.md"

gh release create "$tag" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA"   --draft --title "$tag" --notes-file "$out/notes.md"   "$out/sbom-amd64.json" "$out/sbom-arm64.json" "$out/image-digests.txt" "$out/SHA256SUMS"
