#!/bin/sh
# Build and push the add-on image for every architecture in config.yaml,
# tagged with the add-on version, to the image name config.yaml points at.
#
# Version tags are immutable: a tag that already exists is never rebuilt or
# overwritten, so every published version stays exactly as it was released
# and remains available for rollback.
#
# Each image is labeled with the git tree hash of the add-on folder. If a tag
# already exists but was built from different add-on files (e.g. a PR's images
# were published before a fix landed on main), this fails instead of silently
# keeping the stale image: bump the 4th version number and push again.
set -eu

ADDON_DIR="${ADDON_DIR:-unifi_network_mcp}"
CONFIG="$ADDON_DIR/config.yaml"

version="$(sed -n 's/^version: *"\{0,1\}\([^"]*\)"\{0,1\} *$/\1/p' "$CONFIG")"
image_tpl="$(sed -n 's/^image: *"\{0,1\}\([^"]*\)"\{0,1\} *$/\1/p' "$CONFIG")"
archs="$(sed -n '/^arch:/,/^[^ -]/s/^ *- *//p' "$CONFIG")"

[ -n "$version" ] || { echo "No version in $CONFIG" >&2; exit 1; }
[ -n "$image_tpl" ] || { echo "No image: in $CONFIG; nothing to publish" >&2; exit 1; }
[ -n "$archs" ] || { echo "No arch list in $CONFIG" >&2; exit 1; }

source_url="${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-karlg100/ha-addons}"
tree="$(git rev-parse "HEAD:$ADDON_DIR")"
TREE_LABEL=io.karlg100.addon-tree

# Print the add-on tree label of an already-published image (empty if none).
# Uses the registry API directly; the images are public, so no login is needed.
published_tree() {
  repo="${1#ghcr.io/}"; tag="$2"
  token="$(curl -fsS "https://ghcr.io/token?scope=repository:$repo:pull" | jq -r '.token // empty')" || return 0
  accept='application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'
  manifest="$(curl -fsS -H "Authorization: Bearer $token" -H "Accept: $accept" "https://ghcr.io/v2/$repo/manifests/$tag")" || return 0
  if printf '%s' "$manifest" | jq -e '.manifests' >/dev/null 2>&1; then
    digest="$(printf '%s' "$manifest" | jq -r '[.manifests[] | select(.platform.os == "linux" and .platform.architecture != "unknown")][0].digest')"
    manifest="$(curl -fsS -H "Authorization: Bearer $token" -H "Accept: $accept" "https://ghcr.io/v2/$repo/manifests/$digest")" || return 0
  fi
  config="$(printf '%s' "$manifest" | jq -r '.config.digest')"
  curl -fsSL -H "Authorization: Bearer $token" "https://ghcr.io/v2/$repo/blobs/$config" \
    | jq -r --arg l "$TREE_LABEL" '.config.Labels[$l] // empty'
}

for arch in $archs; do
  case "$arch" in
    amd64)   platform=linux/amd64 ;;
    aarch64) platform=linux/arm64 ;;
    armv7)   platform=linux/arm/v7 ;;
    *) echo "Unsupported arch: $arch" >&2; exit 1 ;;
  esac
  image="$(printf '%s' "$image_tpl" | sed "s/{arch}/$arch/")"
  ref="$image:$version"

  if docker manifest inspect "$ref" >/dev/null 2>&1; then
    existing="$(published_tree "$image" "$version")"
    if [ "$existing" = "$tree" ]; then
      echo "$ref already published from these exact add-on files; leaving it untouched."
      continue
    elif [ -z "$existing" ]; then
      echo "::warning::$ref already exists but predates add-on tree labels, so it can't be checked against this commit. Leaving it untouched."
      continue
    fi
    echo "::error title=Stale image for $version::$ref was published from different add-on files (published tree ${existing}, this commit ${tree}). Published versions are never overwritten. Bump the 4th number of version: in $CONFIG (e.g. ${version}.1) and push again."
    exit 1
  fi

  echo "Building and pushing $ref ($platform)"
  docker buildx build \
    --platform "$platform" \
    --label "io.hass.type=addon" \
    --label "io.hass.version=$version" \
    --label "io.hass.arch=$arch" \
    --label "$TREE_LABEL=$tree" \
    --label "org.opencontainers.image.source=$source_url" \
    --label "org.opencontainers.image.version=$version" \
    --tag "$ref" \
    --push \
    "$ADDON_DIR"
done

if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "version=$version" >> "$GITHUB_OUTPUT"; fi
