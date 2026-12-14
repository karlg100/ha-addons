#!/bin/sh
# End-to-end test of the unifi_log_shipper add-on: a fake UniFi device (sshd
# plus a /var/log/messages in AP and switch formats), the VictoriaLogs add-on,
# and the shipper, all on one Docker network. Passes when the device's
# existing lines and a line written after connecting are all stored with the
# right fields and time, and a shipper restart stores nothing twice.
set -eu

NET=shipper-smoke
VL=shipper-smoke-vl
DEV=shipper-smoke-device
SH=shipper-smoke-shipper
VL_PORT=19438

work="$(mktemp -d)"
cleanup() {
  docker rm -f "$SH" "$DEV" "$VL" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  # The containers wrote under $work as root; clear it from inside one.
  docker run --rm -v "$work:/w" alpine:3.21 sh -c 'rm -rf /w/vl /w/shipper' >/dev/null 2>&1 || true
  rm -rf "${work:?}" || true
}
trap cleanup EXIT

fail() {
  echo "SMOKE TEST FAILED: $*" >&2
  for c in "$SH" "$DEV" "$VL"; do
    echo "--- $c logs ---" >&2
    docker logs "$c" >&2 2>&1 || true
  done
  exit 1
}

docker network create "$NET" >/dev/null

# --- VictoriaLogs (the add-on from this repo) ---
docker build -q -t shipper-smoke-vl-img victoria_logs >/dev/null
mkdir -p "$work/vl"
jq -n '{retention_period:"30d", max_disk_usage:"1GiB", use_receive_time:true, timezone:"",
        http_username:"", http_password:"", log_level:"INFO", extra_args:[]}' > "$work/vl/options.json"
docker run -d --name "$VL" --network "$NET" --network-alias vl \
  -p "127.0.0.1:$VL_PORT:9428" -v "$work/vl:/data" shipper-smoke-vl-img >/dev/null

# --- Fake UniFi device: sshd and a log in both AP and switch formats ---
ap_stamp() { TZ=America/New_York date '+%a %b %e %H:%M:%S %Y' | sed 's/  / /'; }
now_ap="$(ap_stamp)"
now_sw="$(TZ=America/New_York date '+%b %e %H:%M:%S')"
docker build -q -t shipper-smoke-device-img - >/dev/null <<'DOCKERFILE'
FROM alpine:3.21
RUN apk add --no-cache openssh-server \
 && ssh-keygen -A \
 && adduser -D tester && echo 'tester:*' | chpasswd -e \
 && mkdir -p /home/tester/.ssh && chown tester /home/tester/.ssh && chmod 700 /home/tester/.ssh \
 && mkdir -p /var/log && touch /var/log/messages && chmod 644 /var/log/messages
CMD ["/usr/sbin/sshd", "-D", "-e"]
DOCKERFILE
docker run -d --name "$DEV" --network "$NET" --network-alias fakeap shipper-smoke-device-img >/dev/null
docker exec -i "$DEV" sh -c 'cat >> /var/log/messages' <<EOF
$now_ap kern.warn kernel: [3192158.031857] BcnCheck: nobcn still occur within 772920 sec for band 0 (rai0)!!
$now_ap daemon.info hostapd[5234]: ra3: STA 70:b8:f6:a1:6c:a0 IEEE 802.11: disassociated
$now_sw FakeSwitch daemon.notice switch: TRAPMGR: Link Down: 0/4
$now_ap daemon.err blebrd: WS | handle_connect error: Connection refused
EOF

# --- The shipper, with its key made ahead so the device can trust it ---
docker build -q -t shipper-smoke-img unifi_log_shipper >/dev/null
mkdir -p "$work/shipper/ssh"
ssh-keygen -q -t ed25519 -N '' -C smoke -f "$work/shipper/ssh/id_ed25519"
docker exec -i "$DEV" sh -c 'cat > /home/tester/.ssh/authorized_keys && chown tester /home/tester/.ssh/authorized_keys && chmod 600 /home/tester/.ssh/authorized_keys' \
  < "$work/shipper/ssh/id_ed25519.pub"
jq -n '{victorialogs_url:"http://vl:9428", victorialogs_username:"", victorialogs_password:"",
        ssh_user:"tester", devices:[{name:"fake-ap", host:"fakeap"}], history_lines:100,
        timezone:"America/New_York", drop_patterns:["blebrd"], forget_host_keys:false,
        log_level:"info"}' > "$work/shipper/options.json"

start_shipper() {
  docker rm -f "$SH" >/dev/null 2>&1 || true
  docker run -d --name "$SH" --network "$NET" -e TZ=America/New_York \
    -v "$work/shipper:/data" shipper-smoke-img >/dev/null
}
start_shipper

base="http://127.0.0.1:$VL_PORT"
q() { curl -fsS "$base/select/logsql/query" --data-urlencode "query=$1"; }
count() { q "_time:1h device:fake-ap $1 | stats count() n" | jq -r '.n // "0"'; }

i=0
until [ "$(count '' 2>/dev/null || echo 0)" -ge 3 ]; do
  i=$((i + 1))
  [ "$i" -lt 40 ] || fail "existing device lines never reached VictoriaLogs"
  sleep 3
done
echo "ok: existing lines shipped"

[ "$(count 'blebrd')" = "0" ] || fail "a drop_patterns line was stored"
echo "ok: drop_patterns skipped the noise line"

q '_time:1h device:fake-ap BcnCheck' | jq -e '
  .app == "kernel" and .facility == "kern" and .level == "warn" and .source == "ssh"
  and .device_ip == "fakeap" and (.device_time | test("-0[45]:00$"))' >/dev/null \
  || fail "AP-format line missing fields: $(q '_time:1h device:fake-ap BcnCheck')"
q '_time:1h device:fake-ap TRAPMGR' | jq -e '.hostname == "FakeSwitch" and .app == "switch"' >/dev/null \
  || fail "switch-format line missing fields: $(q '_time:1h device:fake-ap TRAPMGR')"
echo "ok: AP and switch formats parsed, device time read as Eastern"

# A line written after connecting must arrive (tail -F is following).
live="$(ap_stamp) kern.err kernel: smoke-live-line"
docker exec "$DEV" sh -c "echo '$live' >> /var/log/messages"
i=0
until [ "$(count 'smoke-live-line')" = "1" ]; do
  i=$((i + 1))
  [ "$i" -lt 20 ] || fail "a line written after connecting never arrived"
  sleep 2
done
echo "ok: live lines followed"

# Restart: the replayed history must not be stored again.
before="$(count '')"
docker stop -t 20 "$SH" >/dev/null
start_shipper
sleep 15
after="$(count '')"
[ "$after" = "$before" ] || fail "restart stored duplicates ($before -> $after lines)"
echo "ok: restart skipped lines already sent ($after lines)"

docker logs "$SH" 2>&1 | grep -q "fake-ap: streaming fakeap" || fail "no 'streaming' line in the add-on log"
echo "Smoke test passed."
