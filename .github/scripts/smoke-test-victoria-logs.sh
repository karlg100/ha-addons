#!/bin/sh
# Build the victoria_logs add-on image and check it works the way Home
# Assistant runs it: run.sh as the main process, options from
# /data/options.json, data written under /data. Passes when a syslog line
# sent over UDP and one sent over TCP can both be found with a query, and the
# web UI answers.
set -eu

ADDON_DIR="${ADDON_DIR:-victoria_logs}"
IMAGE=addon-smoke-test-victoria-logs
NAME=addon-smoke-test-victoria-logs
HTTP_PORT=19428
SYSLOG_PORT=15514

work="$(mktemp -d)"
cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  # The container wrote the database as root; remove it the same way.
  docker run --rm -v "$work:/w" alpine:3.21 rm -rf /w/victoria-logs >/dev/null 2>&1 || true
  rm -rf "$work" || true
}
trap cleanup EXIT

docker build -t "$IMAGE" "$ADDON_DIR"

jq -n '{
  retention_period: "30d", max_disk_usage: "1GiB", use_receive_time: true, timezone: "America/New_York",
  http_username: "", http_password: "", log_level: "INFO", extra_args: []
}' > "$work/options.json"
chmod 777 "$work"

docker run -d --name "$NAME" \
  -p "127.0.0.1:$HTTP_PORT:9428" \
  -p "127.0.0.1:$SYSLOG_PORT:514/udp" \
  -p "127.0.0.1:$SYSLOG_PORT:514/tcp" \
  -v "$work:/data" "$IMAGE" >/dev/null

fail() {
  echo "SMOKE TEST FAILED: $*" >&2
  echo "--- container logs ---" >&2
  docker logs "$NAME" >&2 2>&1 || true
  exit 1
}

base="http://127.0.0.1:$HTTP_PORT"
i=0
until curl -fsS "$base/health" >/dev/null 2>&1; do
  i=$((i + 1))
  if [ "$(docker inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null)" != "true" ]; then
    fail "container exited during startup"
  fi
  [ "$i" -lt 30 ] || fail "HTTP endpoint never came up"
  sleep 2
done
echo "ok: HTTP up"

# A UTC timestamp, the way a UniFi console sends one. With use_receive_time on
# it must still land at "now", which the _time:5m queries below require.
stamp="$(TZ=UTC date '+%b %e %H:%M:%S')"
printf '<4>%s smoketest kernel: smoke-udp BcnCheck nobcn\n' "$stamp" \
  | nc -u -w1 127.0.0.1 "$SYSLOG_PORT" || true
printf '<30>%s smoketest switch: smoke-tcp TRAPMGR Link Down\n' "$stamp" \
  | nc -w1 127.0.0.1 "$SYSLOG_PORT" || true

found() {
  curl -fsS "$base/select/logsql/query" --data-urlencode "query=_time:5m $1" | grep -q "$1"
}
i=0
until found smoke-udp && found smoke-tcp; do
  i=$((i + 1))
  [ "$i" -lt 15 ] || fail "syslog lines were not found by a query"
  sleep 2
done
echo "ok: syslog over UDP and TCP is stored and searchable"

curl -fsS "$base/select/logsql/query" --data-urlencode 'query=_time:5m smoke-udp' \
  | jq -e '.hostname == "smoketest" and (.remote_ip | length > 0)' >/dev/null \
  || fail "hostname or remote_ip missing from the stored line"
echo "ok: hostname and remote_ip recorded"

code="$(curl -s -o /dev/null -w '%{http_code}' "$base/select/vmui/")"
[ "$code" = "200" ] || fail "web UI returned $code"
echo "ok: web UI"

[ -d "$work/victoria-logs" ] || fail "no data directory under /data"
echo "ok: data stored under /data/victoria-logs"

i=0
until [ "$(docker inspect -f '{{.State.Health.Status}}' "$NAME")" = "healthy" ]; do
  i=$((i + 1))
  [ "$i" -lt 40 ] || fail "container never reported healthy"
  sleep 3
done
echo "ok: health check"

echo "Smoke test passed."
