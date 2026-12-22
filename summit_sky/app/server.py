"""Night sky from the deck: an HTTP service around the design kit's sky.py.

The e-paper frame fetches finished pixel rows from here, so the star catalog,
ephemeris and fonts stay off the device.

  GET /sky.bin      tonight's chart now: 536 rows x 140 bytes, MSB first, 1 = ink
                    (204 No Content in daylight: leave the page out of the rotation)
  GET /preview.bin  for a button press: the chart now at night, else tonight's
                    preview (9 PM or the first half hour 30 min after civil dusk)
  GET /badge.bin    clear-night header badge: 112 rows x 14 bytes (204 in daylight)
  GET /sky.png, /preview.png, /sky.json, /preview.json   the same, for people
  GET /             a page showing the current chart (the add-on's sidebar panel)
  GET /health       "ok"

?at=2026-12-18T23:00:00-05:00 renders another moment (tests, previews).
Responses carry X-Sky-Time (the moment drawn) and X-Sky-Preview (true / false).
"""
import html
import json
import logging
import os
import signal
import threading
import time
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from urllib.parse import parse_qs, urlparse

OPTIONS = "/data/options.json"
PORT = int(os.getenv("SKY_PORT", "8099"))
SLOT = 600  # charts are drawn for the start of each 10-minute slot
log = logging.getLogger("summit_sky")


def load_options():
    try:
        with open(OPTIONS, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def ha_config():
    """latitude / longitude / time_zone from Home Assistant (needs homeassistant_api)."""
    token = os.getenv("SUPERVISOR_TOKEN")
    if not token:
        return {}
    req = urllib.request.Request("http://supervisor/core/api/config",
                                 headers={"Authorization": "Bearer " + token})
    for attempt in range(30):  # Core may still be starting
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            log.warning("Home Assistant config not available yet (%s); retrying", e)
            time.sleep(10)
    return {}


def configure():
    opts = load_options()
    logging.basicConfig(level=getattr(logging, str(opts.get("log_level", "info")).upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("PIL").setLevel(logging.INFO)
    lat, lon, tz = opts.get("latitude"), opts.get("longitude"), opts.get("timezone") or ""
    if lat in (None, "") or lon in (None, "") or not tz:
        cfg = ha_config()
        if lat in (None, ""):
            lat = cfg.get("latitude")
        if lon in (None, ""):
            lon = cfg.get("longitude")
        tz = tz or cfg.get("time_zone") or ""
    if lat in (None, "") or lon in (None, ""):
        raise SystemExit("No location: set latitude and longitude in the add-on options "
                         "(or give Home Assistant a home location).")
    os.environ["SUMMIT_LAT"] = str(float(lat))
    os.environ["SUMMIT_LON"] = str(float(lon))
    os.environ["DECK_AZ"] = str(float(opts.get("deck_bearing", 337.5)))
    os.environ["SKY_TZ"] = tz or "America/New_York"
    # The location itself is not logged.
    log.info("Deck bearing %s°, time zone %s", os.environ["DECK_AZ"], os.environ["SKY_TZ"])


configure()
import sky  # noqa: E402  (reads SUMMIT_LAT / LON, DECK_AZ and SKY_TZ at import)

_lock = threading.Lock()
_cache = {}


def _pack(img):
    """1-bit PIL image -> rows of ink bits (1 = black), as sky.py writes .bin files."""
    return bytes(v ^ 255 for v in img.tobytes())


def render(kind, at=None):
    """kind: 'sky' (automatic) or 'preview' (button). Returns None in daylight for 'sky'."""
    now = at or datetime.now(sky.ZONE)
    button = kind == "preview"
    if at is None:
        # one chart per 10-minute slot; a daytime preview is the same all day
        ts = int(now.timestamp())
        now = datetime.fromtimestamp(ts - ts % SLOT, sky.ZONE)
    key = (kind, now.isoformat())
    with _lock:
        if key in _cache:
            return _cache[key]
        data = sky.compute(now, button)
        if data is None:
            result = None
        else:
            if data["preview"]:
                key = (kind, "preview", data["time"])  # all of today's previews are one chart
                if key in _cache:
                    return _cache[key]
            panel, items = sky.render(data)
            png = BytesIO()
            panel.save(png, "PNG")
            result = {
                "time": data["time"],
                "preview": data["preview"],
                "bin": _pack(panel),
                "png": png.getvalue(),
                "json": json.dumps(items, ensure_ascii=False).encode(),
                "badge": None if data["preview"] else _pack(sky.clear_badge(data["moon"])),
                "moon": data["moon"],
            }
        if at is None:
            if len(_cache) > 16:
                _cache.clear()
            _cache[key] = result
        return result


def warm():
    """Draw each slot's chart ahead of the frame's wake, so its request is instant."""
    while True:
        try:
            render("sky")
            render("preview")
        except Exception:  # noqa: BLE001
            log.exception("Render failed")
        time.sleep(60 - time.time() % 60 + 1)


PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Night sky</title>
<style>body{{font:16px system-ui,sans-serif;margin:24px;color:#222;background:#fff}}
img{{max-width:100%;border:1px solid #ccc}}p{{color:#555}}</style>
<h2>Night sky from the deck</h2><p>{caption}</p><img src="{src}" alt="Night sky chart">
<p>The frame reads <code>/sky.bin</code>, <code>/preview.bin</code> and <code>/badge.bin</code> from this add-on.</p>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "summit-sky"

    def log_message(self, fmt, *args):
        log.debug("%s " + fmt, self.address_string(), *args)

    def send(self, code, body=b"", ctype="application/octet-stream", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path.rstrip("/").rsplit("/", 1)[-1] or ""
        at = None
        q = parse_qs(url.query)
        if "at" in q:
            try:
                at = datetime.fromisoformat(q["at"][0].replace(" ", "+"))
                if at.tzinfo is None:
                    raise ValueError("needs a UTC offset")
            except ValueError as e:
                return self.send(400, f"bad at: {e}\n".encode(), "text/plain")
        try:
            if path == "health":
                return self.send(200, b"ok\n", "text/plain")
            if path == "":
                r = render("preview", at)
                caption = ("Tonight's preview" if r["preview"] else "Now") + " · " + html.escape(
                    datetime.fromisoformat(r["time"]).strftime("%a %b %d, %I:%M %p %Z"))
                src = "preview.png" + (f"?at={at.isoformat()}" if at else "")
                return self.send(200, PAGE.format(caption=caption, src=html.escape(src)).encode(),
                                 "text/html; charset=utf-8")
            name, _, ext = path.partition(".")
            if name not in ("sky", "preview", "badge") or ext not in ("bin", "png", "json"):
                return self.send(404, b"not found\n", "text/plain")
            if name == "badge" and ext != "bin":
                return self.send(404, b"not found\n", "text/plain")
            r = render("sky" if name in ("sky", "badge") else "preview", at)
            if r is None or (name == "badge" and r["badge"] is None):
                return self.send(204)  # daylight
            meta = {"X-Sky-Time": r["time"], "X-Sky-Preview": str(r["preview"]).lower()}
            if name == "badge":
                return self.send(200, r["badge"], headers=meta)
            body = r[ext]
            ctype = {"bin": "application/octet-stream", "png": "image/png",
                     "json": "application/json"}[ext]
            return self.send(200, body, ctype, meta)
        except Exception as e:  # noqa: BLE001
            log.exception("Request %s failed", self.path)
            return self.send(500, f"render failed: {e}\n".encode(), "text/plain")


def main():
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))  # PID 1: stop promptly
    threading.Thread(target=warm, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    log.info("Serving on port %d", PORT)
    srv.serve_forever()


if __name__ == "__main__":
    main()
