#!/bin/sh
# Bump the victoria_logs add-on to the latest VictoriaLogs release.
#
# Updates, together:
#   - the pinned version in the Dockerfile (what gets downloaded)
#   - version: in config.yaml (what Home Assistant watches for updates)
#   - CHANGELOG.md (what HA shows in the update dialog)
#
# A version counts only once its release assets exist, so a tag pushed
# before the release is published is skipped until the next run.
#
# Writes changed / current / latest / bump to $GITHUB_OUTPUT when it is set.
# LATEST_VERSION overrides the lookup (for testing).
set -eu

ADDON_DIR="${ADDON_DIR:-victoria_logs}"
REPO=https://github.com/VictoriaMetrics/VictoriaLogs
DOCKERFILE="$ADDON_DIR/Dockerfile"
CONFIG="$ADDON_DIR/config.yaml"
CHANGELOG="$ADDON_DIR/CHANGELOG.md"

out() {
  echo "$1=$2"
  if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "$1=$2" >> "$GITHUB_OUTPUT"; fi
}

current="$(sed -n 's/^ARG VICTORIALOGS_VERSION=//p' "$DOCKERFILE")"
[ -n "$current" ] || { echo "Could not find the pinned version in $DOCKERFILE" >&2; exit 1; }

released() {
  for a in amd64 arm64; do
    curl -fsSIL -o /dev/null "$REPO/releases/download/v$1/victoria-logs-linux-$a-v$1.tar.gz" || return 1
  done
}

if [ -n "${LATEST_VERSION:-}" ]; then
  latest="$LATEST_VERSION"
else
  # Stable tags only (vX.Y.Z), newest first; take the first one with assets.
  latest=""
  for v in $(git ls-remote --tags "$REPO" \
      | sed -n 's#.*refs/tags/v\([0-9]*\.[0-9]*\.[0-9]*\)$#\1#p' | sort -V -r | head -5); do
    if released "$v"; then latest="$v"; break; fi
  done
  [ -n "$latest" ] || { echo "No released version found" >&2; exit 1; }
fi

out current "$current"
out latest "$latest"

newest="$(printf '%s\n%s\n' "$current" "$latest" | sort -V | tail -1)"
if [ "$latest" = "$current" ] || [ "$newest" = "$current" ]; then
  echo "Already on the latest release ($current)."
  out changed false
  exit 0
fi

cur_major="${current%%.*}"; rest="${current#*.}"; cur_minor="${rest%%.*}"
new_major="${latest%%.*}";  rest="${latest#*.}";  new_minor="${rest%%.*}"
if [ "$cur_major" != "$new_major" ]; then bump="major"
elif [ "$cur_minor" != "$new_minor" ]; then bump="minor"
else bump="patch"
fi
out bump "$bump"

sed -i "s/^ARG VICTORIALOGS_VERSION=.*/ARG VICTORIALOGS_VERSION=$latest/" "$DOCKERFILE"
sed -i "s/^version: .*/version: \"$latest\"/" "$CONFIG"

tmp="$(mktemp)"
{
  echo "# Changelog"
  echo
  echo "## $latest"
  echo
  echo "- Update VictoriaLogs from $current to $latest."
  echo "  See the [release notes]($REPO/releases/tag/v$latest)."
  sed '1{/^# Changelog$/d}' "$CHANGELOG"
} > "$tmp"
mv "$tmp" "$CHANGELOG"

out changed true
echo "Bumped $current -> $latest ($bump)."
