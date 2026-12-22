"""Golden-image test for the summit_sky add-on, run inside its container
against the running server (see .github/scripts/smoke-test-summit-sky.sh).

Each case renders a fixed moment for a fixed public location (the summit of
Mount Washington, NH) and compares it with tests/golden/:
  - the 1-bit chart may differ in at most MAX_PIXELS of its pixels (a library
    update can nudge a label or a star by a pixel),
  - the Moon's altitude, azimuth and illuminated fraction within a small
    tolerance, rise and set within two minutes, the same planets up.
`python3 check.py --update` rewrites the golden files after an intended change.
"""
import io
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops

BASE = sys.argv[sys.argv.index("--url") + 1] if "--url" in sys.argv else "http://127.0.0.1:8099"
GOLDEN = Path(__file__).resolve().parent / "golden"
UPDATE = "--update" in sys.argv
MAX_PIXELS = 0.01   # share of the 1120 x 536 panel
DEG = 0.05          # degrees, Moon and planet positions
CASES = {
    "winter-night": ("sky", "2026-12-18T23:00:00-05:00"),
    "summer-dusk": ("sky", "2026-07-04T22:30:00-04:00"),
    "autumn-dawn": ("sky", "2026-10-10T05:30:00-04:00"),
    "daytime-preview": ("preview", "2026-12-18T12:00:00-05:00"),
    # special events: meteor shower peaks (radiant drawn), lunar eclipses
    "ursids-peak": ("sky", "2026-12-21T23:00:00-05:00"),
    "perseids-peak": ("sky", "2026-08-12T23:30:00-04:00"),
    "total-lunar-eclipse": ("sky", "2026-03-03T05:30:00-05:00"),
    "partial-lunar-eclipse": ("sky", "2026-08-28T00:10:00-04:00"),
}
failures = []


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return r.status, dict(r.headers), r.read()


def expect(cond, msg):
    if not cond:
        failures.append(msg)
        print("FAIL", msg)


def sky_map(items):
    return next(i for i in items if i.get("kind") == "sky-map")


def compare(name, kind, at):
    q = "?at=" + at.replace("+", "%2B")
    st, hdr, binary = get(f"/{kind}.bin{q}")
    expect(st == 200 and len(binary) == 75040, f"{name}: {kind}.bin status {st}, {len(binary)} bytes")
    _, _, png = get(f"/{kind}.png{q}")
    _, _, js = get(f"/{kind}.json{q}")
    img = Image.open(io.BytesIO(png)).convert("1")
    expect(img.size == (1120, 536), f"{name}: panel size {img.size}")
    # the .bin is the same picture, one bit per pixel, 1 = ink
    expect(binary == bytes(v ^ 255 for v in img.tobytes()), f"{name}: .bin does not match the PNG")
    items = json.loads(js)
    m = sky_map(items)
    if UPDATE:
        img.save(GOLDEN / f"{name}.png")
        (GOLDEN / f"{name}.json").write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
        print("updated", name)
        return
    ref_img = Image.open(GOLDEN / f"{name}.png").convert("1")
    diff = ImageChops.logical_xor(img, ref_img)
    changed = sum(diff.convert("L").histogram()[1:])
    share = changed / (img.width * img.height)
    print(f"{name}: {changed} pixels differ ({share:.3%})")
    expect(share <= MAX_PIXELS, f"{name}: {share:.2%} of pixels differ from the golden chart")
    ref = json.loads((GOLDEN / f"{name}.json").read_text())
    expect(m["time"] == ref["time"] and m["preview"] == ref["preview"],
           f"{name}: drew {m['time']} preview={m['preview']}, expected {ref['time']} preview={ref['preview']}")
    mo, ro = m["moon"], ref["moon"]
    for k in ("alt", "az"):
        expect(abs(mo[k] - ro[k]) <= DEG, f"{name}: Moon {k} {mo[k]} vs {ro[k]}")
    expect(abs(mo["fraction"] - ro["fraction"]) <= 0.002, f"{name}: Moon fraction {mo['fraction']} vs {ro['fraction']}")
    expect(mo["phase"] == ro["phase"], f"{name}: Moon phase {mo['phase']} vs {ro['phase']}")
    for k in ("rise", "set"):
        if mo[k] and ro[k]:
            dt = abs((datetime.fromisoformat(mo[k]) - datetime.fromisoformat(ro[k])).total_seconds())
            expect(dt <= 120, f"{name}: moon{k} {mo[k]} vs {ro[k]}")
        else:
            expect(mo[k] == ro[k], f"{name}: moon{k} {mo[k]} vs {ro[k]}")
    planets = {p["name"]: p for p in m["planets"]}
    ref_planets = {p["name"]: p for p in ref["planets"]}
    expect(set(planets) == set(ref_planets), f"{name}: planets {sorted(planets)} vs {sorted(ref_planets)}")
    for p in set(planets) & set(ref_planets):
        for k in ("alt", "az"):
            expect(abs(planets[p][k] - ref_planets[p][k]) <= DEG, f"{name}: {p} {k} {planets[p][k]} vs {ref_planets[p][k]}")
    expect(m["labels"] == ref["labels"], f"{name}: labels {m['labels']} vs {ref['labels']}")
    got = [(e["type"], e["text"]) for e in m.get("events", [])]
    want = [(e["type"], e["text"]) for e in ref.get("events", [])]
    expect(got == want, f"{name}: events {got} vs {want}")


def main():
    st, _, body = get("/health")
    expect(st == 200 and body.strip() == b"ok", "health check")
    for name, (kind, at) in CASES.items():
        compare(name, kind, at)
    if not UPDATE:
        # daylight: no automatic chart and no badge; the button still gets tonight
        st, _, body = get("/sky.bin?at=2026-12-18T12:00:00-05:00")
        expect(st == 204 and not body, f"daylight sky.bin gave {st}")
        st, _, body = get("/badge.bin?at=2026-12-18T12:00:00-05:00")
        expect(st == 204, f"daylight badge.bin gave {st}")
        st, hdr, body = get("/badge.bin?at=2026-12-18T23:00:00-05:00")
        expect(st == 200 and len(body) == 1568, f"night badge.bin gave {st}, {len(body)} bytes")
        st, hdr, body = get("/preview.bin?at=2026-12-18T12:00:00-05:00")
        expect(hdr.get("X-Sky-Preview") == "true" and hdr.get("X-Sky-Time", "").startswith("2026-12-18T21:00"),
               f"daytime preview headers {hdr.get('X-Sky-Time')} {hdr.get('X-Sky-Preview')}")
        st, _, body = get("/sky.bin")  # the current slot renders (whatever the hour)
        expect(st in (200, 204), f"current sky.bin gave {st}")
        st, _, body = get("/")
        expect(st == 200 and b"Night sky" in body, "panel page")
    if failures:
        print(f"{len(failures)} check(s) failed")
        sys.exit(1)
    print("all checks passed")


if __name__ == "__main__":
    main()
