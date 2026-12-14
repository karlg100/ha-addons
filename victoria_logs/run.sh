#!/bin/sh
# Start VictoriaLogs with the add-on options from /data/options.json.
# The VL_* environment variables exist only so the script can be tested
# outside Home Assistant; the add-on never sets them.
set -eu

OPTS="${OPTIONS_FILE:-/data/options.json}"
BIN="${VL_BIN:-/usr/local/bin/victoria-logs-prod}"
DATA="${VL_DATA:-/data/victoria-logs}"
HTTP_ADDR="${VL_HTTP_ADDR:-:9428}"
SYSLOG_ADDR="${VL_SYSLOG_ADDR:-:514}"

opt() { jq -r --arg k "$1" 'if .[$k] == null then empty else .[$k] end' "$OPTS"; }
log() { echo "[victoria-logs add-on] $*"; }
fail() { echo "[victoria-logs add-on] ERROR: $*" >&2; exit 1; }

RETENTION="$(opt retention_period)"
MAX_DISK="$(opt max_disk_usage)"
LEVEL="$(opt log_level)"
SYSLOG_TZ="$(opt timezone)"
# The Supervisor passes Home Assistant's time zone in TZ.
[ -n "$SYSLOG_TZ" ] || SYSLOG_TZ="${TZ:-UTC}"
[ -f "/usr/share/zoneinfo/$SYSLOG_TZ" ] || [ "$SYSLOG_TZ" = "UTC" ] \
  || log "warning: time zone '$SYSLOG_TZ' not found in tzdata; VictoriaLogs may reject it"

mkdir -p "$DATA"

set -- \
  -storageDataPath="$DATA" \
  -httpListenAddr="$HTTP_ADDR" \
  -retentionPeriod="${RETENTION:-30d}" \
  -loggerLevel="${LEVEL:-INFO}" \
  -syslog.listenAddr.udp="$SYSLOG_ADDR" \
  -syslog.listenAddr.tcp="$SYSLOG_ADDR" \
  -syslog.timezone="$SYSLOG_TZ" \
  -syslog.useRemoteIP.udp=true \
  -syslog.useRemoteIP.tcp=true

# Senders disagree about time zones (a UniFi console sends UTC, the APs local
# time) and RFC 3164 timestamps don't say which. On a LAN the receive time is
# accurate to milliseconds, so use it unless told otherwise.
RECEIVE_TIME="$(opt use_receive_time)"
if [ "$RECEIVE_TIME" != "false" ]; then
  set -- "$@" -syslog.useLocalTimestamp.udp=true -syslog.useLocalTimestamp.tcp=true
  TS_NOTE="receive time"
else
  TS_NOTE="sender's clock, read as $SYSLOG_TZ"
fi

if [ -n "$MAX_DISK" ] && [ "$MAX_DISK" != "0" ]; then
  set -- "$@" -retention.maxDiskSpaceUsageBytes="$MAX_DISK"
fi

# --- Optional HTTP basic auth (password passed as a file, not on the command line) ---
USER_NAME="$(opt http_username)"
PASS="$(opt http_password)"
if [ -n "$USER_NAME" ] || [ -n "$PASS" ]; then
  [ -n "$USER_NAME" ] && [ -n "$PASS" ] || fail "set both http_username and http_password, or neither"
  umask 077
  mkdir -p /tmp/secrets
  printf '%s' "$PASS" > /tmp/secrets/http_password
  set -- "$@" -httpAuth.username="$USER_NAME" -httpAuth.password=file:///tmp/secrets/http_password
  log "HTTP basic auth is on for the web UI and API"
fi
unset PASS

# --- Extra flags, one per list entry ---
EXTRA="$(jq -r '(.extra_args // [])[]' "$OPTS")"
if [ -n "$EXTRA" ]; then
  while IFS= read -r arg; do
    [ -n "$arg" ] && set -- "$@" "$arg"
  done <<EOF
$EXTRA
EOF
fi

log "retention ${RETENTION:-30d}, disk cap ${MAX_DISK:-none}, timestamps from $TS_NOTE"
log "syslog on UDP/TCP $SYSLOG_ADDR, web UI and API on $HTTP_ADDR"
exec "$BIN" "$@"
