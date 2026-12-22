"""Special sky events for the night panel: lunar eclipses, meteor showers and
close pairings of the Moon and planets. Pure functions of time and place, so
the golden tests can pin them to known dates.

Meteor showers follow the International Meteor Organization's working list:
the peak and activity window are given as the Sun's ecliptic longitude
(J2000), which repeats each year to within a few hours, so no yearly table
needs updating. Rates are ideal zenithal hourly rates (ZHR); what a guest
sees from the deck is lower, especially in moonlight.
"""
from datetime import timedelta, timezone
from math import acos, cos, degrees, radians, sin

import astronomy as ax

UTC = timezone.utc

# name, short name, peak solar longitude, active from, active to (degrees),
# ZHR, radiant RA, Dec (degrees, J2000)
SHOWERS = [
    ("Quadrantid", "Quadrantids", 283.15, 277.0, 291.0, 80, 230.0, 49.0),
    ("Lyrid", "Lyrids", 32.32, 24.0, 40.0, 18, 271.0, 34.0),
    ("Eta Aquariid", "Eta Aquariids", 45.5, 29.0, 67.0, 50, 338.0, -1.0),
    ("Southern Delta Aquariid", "Delta Aquariids", 127.0, 110.0, 150.0, 25, 340.0, -16.0),
    ("Perseid", "Perseids", 140.0, 115.0, 152.0, 100, 48.0, 58.0),
    ("Draconid", "Draconids", 195.4, 193.0, 197.0, 10, 262.0, 54.0),
    ("Orionid", "Orionids", 208.0, 189.0, 225.0, 20, 95.0, 16.0),
    ("Leonid", "Leonids", 235.27, 224.0, 248.0, 15, 152.0, 22.0),
    ("Geminid", "Geminids", 262.2, 252.0, 268.0, 150, 112.0, 33.0),
    ("Ursid", "Ursids", 270.7, 265.0, 275.0, 10, 217.0, 76.0),
]
PEAK_DEG = 0.75      # within about 18 hours of the peak: "peaks tonight"
NEAR_DEG = 2.2       # within about two days: "near its peak"
ACTIVE_ZHR = 40      # outside the peak days, only strong showers are worth a line
PAIR_DEG = 3.0       # Moon / planets closer than this make a pairing


def _at(t):
    t = t.astimezone(UTC)
    return ax.Time.Make(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)


def _local(t, zone):
    return t.Utc().replace(tzinfo=UTC).astimezone(zone)


def _hm(t):
    return t.strftime("%I:%M %p").lstrip("0")


def _ddeg(a, b):
    return (a - b + 180) % 360 - 180


def separation(a, b):
    """Angle in degrees between two alt/az positions (dicts with alt, az)."""
    a1, a2 = radians(a["alt"]), radians(b["alt"])
    c = sin(a1) * sin(a2) + cos(a1) * cos(a2) * cos(radians(a["az"] - b["az"]))
    return degrees(acos(max(-1.0, min(1.0, c))))


def lunar_eclipse(date, obs, zone):
    """A lunar eclipse whose peak is within 12 hours of `date` and some part of
    which happens with the Moon up in a dark-enough sky. Returns a dict or None."""
    start = _at(date - timedelta(days=1))
    e = ax.SearchLunarEclipse(start)
    peak = _local(e.peak, zone)
    if abs((peak - date).total_seconds()) > 12 * 3600:
        return None
    sd = e.sd_partial if e.sd_partial > 0 else e.sd_penum

    def up(minutes):
        t = e.peak.AddDays(minutes / 1440.0)
        eq = ax.Equator(ax.Body.Moon, t, obs, True, True)
        h = ax.Horizon(t, obs, eq.ra, eq.dec, ax.Refraction.Normal)
        seq = ax.Equator(ax.Body.Sun, t, obs, True, True)
        sh = ax.Horizon(t, obs, seq.ra, seq.dec, ax.Refraction.Normal)
        return h.altitude > 0 and sh.altitude < -0.8

    samples = [-sd + k * sd / 8 for k in range(17)]
    if not any(up(m) for m in samples):
        return None
    kind = {ax.EclipseKind.Total: "Total", ax.EclipseKind.Partial: "Partial",
            ax.EclipseKind.Penumbral: "Penumbral"}[e.kind]
    out = {"type": "lunar-eclipse", "kind": kind.lower(), "peak": peak.isoformat()}
    if e.sd_total > 0:
        t0 = _local(e.peak.AddDays(-e.sd_total / 1440.0), zone)
        t1 = _local(e.peak.AddDays(e.sd_total / 1440.0), zone)
        out["text"] = f"Total lunar eclipse: Moon red {_hm(t0)} to {_hm(t1)}"
        out["totality"] = [t0.isoformat(), t1.isoformat()]
    elif kind == "Partial":
        out["text"] = f"Partial lunar eclipse, deepest at {_hm(peak)}"
    else:
        out["text"] = f"Penumbral lunar eclipse (faint shading), {_hm(peak)}"
    return out


def meteor_shower(date, moon):
    """The most notable meteor shower for this night, or None."""
    lon = ax.SunPosition(_at(date)).elon
    best = None
    for name, short, peak, a, b, zhr, ra, dec in SHOWERS:
        d = _ddeg(lon, peak)
        if abs(d) <= PEAK_DEG:
            stage, rank = "peak tonight", 3
        elif abs(d) <= NEAR_DEG:
            stage, rank = ("peak in a night or two" if d < 0 else "just past their peak"), 2
        elif _ddeg(lon, a) >= 0 and _ddeg(b, lon) >= 0 and zhr >= ACTIVE_ZHR:
            stage, rank = "active", 1
        else:
            continue
        score = (rank, zhr)
        if best is None or score > best[0]:
            best = (score, dict(type="meteor-shower", name=name, short=short, stage=stage, zhr=zhr,
                                radiant=[ra, dec], solar_longitude=round(lon, 3)))
    if best is None:
        return None
    s = best[1]
    if s["stage"] == "active":
        text = f"{s['name']} meteor shower active, a few an hour"
    else:
        text = f"{s['name']} meteors {s['stage']}, up to {s['zhr']}/hour"
    if moon.get("xy") and moon.get("fraction", 0) > 0.6:
        text += " (bright Moon)"
    s["text"] = text
    return s


def pairings(moon, planets):
    """The Moon and planets, or two planets, within PAIR_DEG of each other and up."""
    bodies = ([dict(moon, name="Moon")] if moon.get("xy") else []) + [p for p in planets if p.get("xy")]
    out = []
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            sep = separation(bodies[i], bodies[j])
            if sep < PAIR_DEG:
                a, b = bodies[i]["name"], bodies[j]["name"]
                out.append(dict(type="pairing", bodies=[a, b], separation=round(sep, 2),
                                text=f"{a} and {b} {max(sep, 0.5):.0f}° apart" if sep >= 0.5
                                else f"{a} and {b} almost touching"))
    return sorted(out, key=lambda p: p["separation"])


def tonight(date, obs, zone, moon, planets):
    """Up to two lines for the panel, most notable first."""
    found = []
    e = lunar_eclipse(date, obs, zone)
    if e:
        found.append(e)
    m = meteor_shower(date, moon)
    if m and m["stage"] != "active":
        found.append(m)
    found += pairings(moon, planets)[:1]
    if m and m["stage"] == "active":
        found.append(m)
    return found[:2]
