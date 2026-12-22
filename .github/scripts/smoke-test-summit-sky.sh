#!/bin/sh
# Build the summit_sky add-on image and test it the way Home Assistant runs
# it: server.py as the main process, options from /data/options.json. Passes
# when the golden-chart checks in summit_sky/tests/check.py pass (charts,
# badge, daylight handling, the panel page), the add-on refuses to start
# without a location, and it stops promptly on SIGTERM.
set -eu

ADDON_DIR="${ADDON_DIR:-summit_sky}"
IMAGE=addon-smoke-test-summit-sky
NAME=addon-smoke-test-summit-sky
PORT=18099

work="$(mktemp -d)"
cleanup() {
  docker rm -f "$NAME" "$NAME-noloc" >/dev/null 2>&1 || true
  rm -rf "$work" || true
}
trap cleanup EXIT

fail() {
  echo "SMOKE TEST FAILED: $*" >&2
  echo "--- container logs ---" >&2
  docker logs "$NAME" >&2 2>&1 || true
  exit 1
}

docker build -t "$IMAGE" "$ADDON_DIR"

# A fixed public location (Mount Washington, NH) and time zone, as the golden
# charts were drawn for.
jq -n '{latitude: 44.2706, longitude: -71.3033, timezone: "America/New_York",
        deck_bearing: 337.5, log_level: "info"}' > "$work/options.json"
chmod 755 "$work"

docker run -d --name "$NAME" -p "127.0.0.1:$PORT:8099" \
  -v "$work:/data:ro" -v "$PWD/$ADDON_DIR/tests:/tests:ro" "$IMAGE" >/dev/null

i=0
until curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; do
  i=$((i + 1))
  [ "$i" -lt 60 ] || fail "the server never answered /health"
  docker inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null | grep -q true || fail "the container exited"
  sleep 1
done

docker exec "$NAME" python3 /tests/check.py || fail "golden chart checks"

# Stops on SIGTERM within a few seconds (server.py is PID 1).
start="$(date +%s)"
docker stop -t 20 "$NAME" >/dev/null
took=$(( $(date +%s) - start ))
[ "$took" -le 5 ] || fail "took ${took}s to stop on SIGTERM"

# No location in the options and no Home Assistant to ask: a clear error.
echo '{"deck_bearing": 337.5, "log_level": "info"}' > "$work/options.json"
if docker run --name "$NAME-noloc" -v "$work:/data:ro" "$IMAGE" >"$work/noloc.log" 2>&1; then
  fail "started without a location"
fi
grep -q "No location" "$work/noloc.log" || { cat "$work/noloc.log" >&2; fail "no clear message without a location"; }

echo "summit_sky smoke test passed"
