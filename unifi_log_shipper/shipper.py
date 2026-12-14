#!/usr/bin/env python3
"""Stream UniFi AP and switch logs over SSH into VictoriaLogs.

For each configured device, keep one SSH session open running
``tail -n <history> -F /var/log/messages`` (UniFi APs and switches both keep
their syslog there), parse each line, and send it to VictoriaLogs' JSON-lines
API. Sessions reconnect on their own after a device reboots or the network
drops; a per-device ring of recently shipped lines stops the replayed history
from being stored twice, across reconnects and add-on restarts.

Options come from /data/options.json (Home Assistant). The SHIPPER_* variables
exist only so the script can be tested outside Home Assistant.
"""
from __future__ import annotations

import collections
import hashlib
import json
import logging
import os
import queue
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

OPTIONS_FILE = os.environ.get("SHIPPER_OPTIONS", "/data/options.json")
DATA_DIR = os.environ.get("SHIPPER_DATA", "/data")
SSH_DIR = os.path.join(DATA_DIR, "ssh")
KEY_FILE = os.environ.get("SHIPPER_KEY", os.path.join(SSH_DIR, "id_ed25519"))
KNOWN_HOSTS = os.path.join(SSH_DIR, "known_hosts")
STATE_FILE = os.path.join(DATA_DIR, "shipped.json")

BATCH_MAX = 500          # lines per POST
BATCH_WAIT = 2.0         # seconds to wait for a batch to fill
QUEUE_MAX = 100_000      # lines held while VictoriaLogs is unreachable
CLOCK_SLACK = timedelta(days=1)
# History read on first connect can be days old. A stamp older than this is
# taken as a clock that NTP had not set yet (1970, or "Jan  1" on switches,
# whose log lines carry no year).
HISTORY_WINDOW = timedelta(days=30)

log = logging.getLogger("shipper")
stop = threading.Event()

MONTHS = {m: i for i, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), start=1)}

# "Mon Dec 14 12:29:07 2026 kern.warn kernel: [95828.35] msg"     (APs)
# "Dec 14 12:36:57 BasementSwitch authpriv.notice dropbear[3725]: msg"  (switches)
LINE_RE = re.compile(
    r"^(?:[A-Z][a-z]{2} )?(?P<mon>[A-Z][a-z]{2}) +(?P<day>\d{1,2}) "
    r"(?P<time>\d{2}:\d{2}:\d{2})(?: (?P<year>\d{4}))?"
    r"(?: (?P<hostname>\S+))? (?P<facility>[a-z0-9]+)\.(?P<level>[a-z]+) (?P<rest>.*)$")
APP_RE = re.compile(r"^(?P<app>[^\s:\[]*)(?:\[(?P<pid>\d+)\])?: ?(?P<msg>.*)$")


def load_options() -> dict:
    with open(OPTIONS_FILE, encoding="utf-8") as f:
        return json.load(f)


# --------------------------------------------------------------------------
# SSH key: generated once on the device running the add-on, never copied in.
# --------------------------------------------------------------------------
def ensure_key() -> str:
    os.makedirs(SSH_DIR, mode=0o700, exist_ok=True)
    if not os.path.exists(KEY_FILE):
        log.info("generating this add-on's SSH key")
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "ha-unifi-log-shipper",
             "-f", KEY_FILE], check=True)
    with open(KEY_FILE + ".pub", encoding="utf-8") as f:
        return f.read().strip()


# --------------------------------------------------------------------------
# Dedupe ring, persisted so an add-on restart doesn't re-store the history.
# --------------------------------------------------------------------------
class Shipped:
    def __init__(self, size: int):
        self.size = size
        self.lock = threading.Lock()
        self.rings: dict[str, collections.deque] = {}
        self.sets: dict[str, set] = {}
        self.dirty = False
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                for dev, hashes in json.load(f).items():
                    self._init(dev)
                    for h in hashes[-size:]:
                        self._add(dev, h)
        except (OSError, ValueError):
            pass

    def _init(self, dev: str) -> None:
        if dev not in self.rings:
            self.rings[dev] = collections.deque()
            self.sets[dev] = set()

    def _add(self, dev: str, h: str) -> None:
        ring, seen = self.rings[dev], self.sets[dev]
        ring.append(h)
        seen.add(h)
        while len(ring) > self.size:
            seen.discard(ring.popleft())

    def check_and_add(self, dev: str, line: str) -> bool:
        """True if the line is new (and records it)."""
        h = hashlib.blake2b(line.encode("utf-8", "replace"), digest_size=10).hexdigest()
        with self.lock:
            self._init(dev)
            if h in self.sets[dev]:
                return False
            self._add(dev, h)
            self.dirty = True
            return True

    def save(self) -> None:
        with self.lock:
            if not self.dirty:
                return
            data = {d: list(r) for d, r in self.rings.items()}
            self.dirty = False
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, STATE_FILE)


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
def parse(line: str, device: str, ip: str, tz: ZoneInfo) -> dict:
    now = datetime.now(timezone.utc)
    rec = {"device": device, "device_ip": ip, "source": "ssh"}
    m = LINE_RE.match(line)
    if not m:
        rec["_time"] = now.isoformat()
        rec["_msg"] = line
        return rec

    stamp = None
    try:
        mon = MONTHS[m["mon"]]
        hh, mm, ss = (int(x) for x in m["time"].split(":"))
        year = int(m["year"]) if m["year"] else now.astimezone(tz).year
        stamp = datetime(year, mon, int(m["day"]), hh, mm, ss, tzinfo=tz)
        if not m["year"] and stamp - now > CLOCK_SLACK:
            stamp = stamp.replace(year=year - 1)   # a December line read in January
    except (KeyError, ValueError):
        stamp = None

    if stamp is not None:
        rec["device_time"] = stamp.isoformat()
    # Trust the device clock unless it is clearly wrong: in the future, or
    # older than HISTORY_WINDOW (boot lines written before NTP set the clock).
    # History lines read on first connect keep their real time.
    if stamp is not None and -HISTORY_WINDOW <= stamp - now <= CLOCK_SLACK:
        rec["_time"] = stamp.isoformat()
    else:
        rec["_time"] = now.isoformat()
        if stamp is not None:
            rec["clock_suspect"] = "true"

    if m["hostname"]:
        rec["hostname"] = m["hostname"]
    rec["facility"] = m["facility"]
    rec["level"] = m["level"]
    a = APP_RE.match(m["rest"])
    if a:
        if a["app"]:
            rec["app"] = a["app"]
        if a["pid"]:
            rec["pid"] = a["pid"]
        rec["_msg"] = a["msg"] or m["rest"]
    else:
        rec["_msg"] = m["rest"]
    return rec


# --------------------------------------------------------------------------
# One thread per device
# --------------------------------------------------------------------------
class DeviceStream(threading.Thread):
    def __init__(self, name, host, user, history, out_q, shipped, drop, tz, stats):
        super().__init__(name=f"dev-{name}", daemon=True)
        self.dev, self.host, self.user = name, host, user
        self.history, self.q, self.shipped = history, out_q, shipped
        self.drop, self.tz, self.stats = drop, tz, stats
        self.proc: subprocess.Popen | None = None

    def ssh_cmd(self) -> list[str]:
        remote = f"exec tail -n {int(self.history)} -F /var/log/messages"
        return [
            "ssh", "-i", KEY_FILE, "-T",
            "-o", "BatchMode=yes",
            "-o", f"UserKnownHostsFile={KNOWN_HOSTS}",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
            "-o", "LogLevel=ERROR",
            f"{self.user}@{self.host}", remote,
        ]

    def run(self) -> None:
        delay = 5
        while not stop.is_set():
            started = time.monotonic()
            err_lines: collections.deque = collections.deque(maxlen=5)
            try:
                self.proc = subprocess.Popen(
                    self.ssh_cmd(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                    bufsize=1)
                threading.Thread(target=self._drain_err, args=(err_lines,), daemon=True).start()
                connected = False
                for raw in self.proc.stdout:
                    if not connected:
                        log.info("%s: streaming %s", self.dev, self.host)
                        connected, delay = True, 5
                        self.stats.set_state(self.dev, "streaming")
                    line = raw.rstrip("\n")
                    if not line or (self.drop and self.drop.search(line)):
                        continue
                    if not self.shipped.check_and_add(self.dev, line):
                        continue
                    self._put(parse(line, self.dev, self.host, self.tz))
                rc = self.proc.wait()
            except OSError as e:
                rc, err_lines = -1, collections.deque([str(e)])
            if stop.is_set():
                return
            err = " | ".join(err_lines) or f"exit code {rc}"
            self.stats.set_state(self.dev, f"disconnected: {err}")
            if "Permission denied" in err:
                log.error("%s: SSH key not accepted by %s. Add this add-on's public key "
                          "in UniFi (see the top of this log); retrying in 60 s", self.dev, self.host)
                delay = 60
            elif "REMOTE HOST IDENTIFICATION HAS CHANGED" in err or "Host key verification failed" in err:
                log.error("%s: %s presented a different SSH host key than before (factory reset or "
                          "replaced device?). Turn on 'forget_host_keys' once to accept it; "
                          "retrying in 5 min", self.dev, self.host)
                delay = 300
            else:
                log.warning("%s: session to %s ended (%s); reconnecting in %d s",
                            self.dev, self.host, err, delay)
            if time.monotonic() - started > 300:
                delay = 5
            stop.wait(delay)
            delay = min(delay * 2, 120)

    def _drain_err(self, sink: collections.deque) -> None:
        assert self.proc is not None and self.proc.stderr is not None
        for line in self.proc.stderr:
            line = line.strip()
            if line:
                sink.append(line)
                log.debug("%s ssh: %s", self.dev, line)

    def _put(self, rec: dict) -> None:
        try:
            self.q.put_nowait(rec)
            self.stats.add(self.dev)
        except queue.Full:
            self.stats.dropped(self.dev)

    def terminate(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


# --------------------------------------------------------------------------
# Sender: batches lines into VictoriaLogs
# --------------------------------------------------------------------------
class Sender(threading.Thread):
    def __init__(self, url, user, password, out_q, shipped):
        super().__init__(name="sender", daemon=True)
        params = urllib.parse.urlencode({
            "_stream_fields": "device", "_time_field": "_time", "_msg_field": "_msg"})
        self.endpoint = url.rstrip("/") + "/insert/jsonline?" + params
        self.headers = {"Content-Type": "application/stream+json"}
        if user and password:
            import base64
            token = base64.b64encode(f"{user}:{password}".encode()).decode()
            self.headers["Authorization"] = "Basic " + token
        self.q, self.shipped = out_q, shipped
        self.healthy = True

    def run(self) -> None:
        last_save = time.monotonic()
        pending: list[dict] = []
        while not (stop.is_set() and self.q.empty() and not pending):
            deadline = time.monotonic() + BATCH_WAIT
            while len(pending) < BATCH_MAX:
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    break
                try:
                    pending.append(self.q.get(timeout=timeout))
                except queue.Empty:
                    break
            if pending and self._post(pending):
                pending = []
            elif pending:
                stop.wait(5)
            if time.monotonic() - last_save > 30:
                try:
                    self.shipped.save()
                except OSError as e:
                    log.warning("could not save dedupe state: %s", e)
                last_save = time.monotonic()

    def _post(self, recs: list[dict]) -> bool:
        body = "\n".join(json.dumps(r, ensure_ascii=False) for r in recs).encode("utf-8")
        req = urllib.request.Request(self.endpoint, data=body, headers=self.headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp.read()
            if not self.healthy:
                log.info("VictoriaLogs reachable again")
            self.healthy = True
            return True
        except (urllib.error.URLError, OSError) as e:
            if self.healthy:
                log.error("cannot send to VictoriaLogs at %s: %s (holding lines and retrying)",
                          self.endpoint.split("?")[0], e)
            self.healthy = False
            return False


class Stats:
    def __init__(self):
        self.lock = threading.Lock()
        self.count: collections.Counter = collections.Counter()
        self.drops: collections.Counter = collections.Counter()
        self.state: dict[str, str] = {}

    def add(self, dev):
        with self.lock:
            self.count[dev] += 1

    def dropped(self, dev):
        with self.lock:
            self.drops[dev] += 1

    def set_state(self, dev, s):
        with self.lock:
            self.state[dev] = s

    def report(self):
        with self.lock:
            parts = [f"{d}: {self.count[d]} lines, {self.state.get(d, 'starting')}"
                     + (f", {self.drops[d]} dropped (queue full)" if self.drops[d] else "")
                     for d in sorted(self.state)]
            self.count.clear()
            self.drops.clear()
        log.info("last 10 min — %s", "; ".join(parts) or "no devices")


def main() -> int:
    opts = load_options()
    logging.basicConfig(
        level=getattr(logging, str(opts.get("log_level", "info")).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout)

    pub = ensure_key()
    log.info("This add-on's public SSH key — add it in UniFi Network under "
             "Settings → System → Advanced → Device Authentication → SSH Keys:")
    log.info("    %s", pub)

    if opts.get("forget_host_keys"):
        try:
            os.remove(KNOWN_HOSTS)
            log.warning("forgot all saved device host keys (turn 'forget_host_keys' off again)")
        except FileNotFoundError:
            pass

    user = (opts.get("ssh_user") or "").strip()
    devices = opts.get("devices") or []
    if not user or not devices:
        log.error("Set 'ssh_user' (the Device SSH username in UniFi) and at least one entry in "
                  "'devices', then restart. Waiting.")
        stop.wait()
        return 1

    tz_name = (opts.get("timezone") or os.environ.get("TZ") or "UTC").strip()
    try:
        tz = ZoneInfo(tz_name)
    except Exception:  # noqa: BLE001 - any bad name falls back
        log.warning("unknown time zone %r; using UTC", tz_name)
        tz = ZoneInfo("UTC")

    patterns = [p for p in (opts.get("drop_patterns") or []) if p]
    drop = re.compile("|".join(f"(?:{p})" for p in patterns)) if patterns else None
    history = int(opts.get("history_lines", 1000))

    shipped = Shipped(size=max(5000, 2 * history))
    out_q: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
    stats = Stats()
    sender = Sender(opts["victorialogs_url"], opts.get("victorialogs_username"),
                    opts.get("victorialogs_password"), out_q, shipped)
    sender.start()

    streams = []
    for d in devices:
        s = DeviceStream(d["name"], d["host"], user, history, out_q, shipped, drop, tz, stats)
        stats.set_state(d["name"], "connecting")
        s.start()
        streams.append(s)
    log.info("following %d devices as %s; device clocks read as %s; sending to %s",
             len(streams), user, tz.key, opts["victorialogs_url"])

    def shutdown(*_):
        stop.set()
        for s in streams:
            s.terminate()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    next_report = time.monotonic() + 600
    while not stop.wait(5):
        if time.monotonic() >= next_report:
            stats.report()
            next_report = time.monotonic() + 600
    sender.join(timeout=20)
    shipped.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
