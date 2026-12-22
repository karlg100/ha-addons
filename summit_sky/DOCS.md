# Summit Night Sky

A star chart for tonight, as seen from your deck. The add-on draws it with the Stargazer's Summit design kit's renderer: stars brighter than magnitude 4.8, familiar constellation lines with up to five names, the Moon drawn in its real phase with its seas and craters (dithered), turned the way it hangs in the sky, and any of Mercury, Venus, Mars, Jupiter and Saturn above the horizon. A side panel gives the phase and illuminated share, moonrise and moonset, and each planet's height, compass point and which way to turn from the deck.

Special events that night get a line under the planets (up to two, most notable first):

- **Lunar eclipses** visible from the house that night: total (with the time the Moon turns red), partial or penumbral.
- **Meteor showers** within a couple of days of their peak, and the strongest ones (Perseids, Geminids, Quadrantids, Eta Aquariids) while active. The radiant, where the meteors seem to come from, is marked on the map with the shower's name. Peaks follow the International Meteor Organization's list by the Sun's position, so they're right every year. The rate is the ideal hourly rate; the line says so when a bright Moon will hide the faint ones.
- **Close pairings**: the Moon and a planet, or two planets, within 3° of each other.

The chart is a dial: the center is overhead, the rim is the horizon, and the direction the deck faces is at the bottom. It's geometric, with standard refraction: hills, trees, the roof and clouds aren't modelled.

## Setup

1. Install the add-on and open **Configuration**.
2. Set **Deck bearing**: the direction the deck (or window) faces, in degrees clockwise from true north. 337.5 (north-northwest) is the default. A compass app on a phone held flat against the railing, pointing out, gives it; add your local magnetic declination if the app shows magnetic north (about −15° in New Hampshire, so subtract 15).
3. Leave latitude, longitude and time zone empty to use Home Assistant's home location (**Settings → System → General**). The coordinates are never written to the log.
4. Start the add-on. **Open Web UI** (or the **Night Sky** sidebar item) shows the current chart, or in daylight tonight's preview.

## For the e-paper frame

The add-on listens on port **8099** on the Home Assistant host, so a device on the network can fetch:

| URL | What | In daylight |
|---|---|---|
| `/sky.bin` | Tonight's chart now: 1120 × 536, 536 rows of 140 bytes, most significant bit first, 1 = black. The frame draws it at x 40, y 210. | 204 No Content: leave the page out of the rotation |
| `/preview.bin` | For a button press: the chart now at night; by day, tonight's preview at 9 PM (or the first half hour at least 30 minutes after civil dusk, if later) | the preview |
| `/badge.bin` | Clear-night header badge: 112 × 112, 14 bytes a row, drawn at x 39, y 41. The Moon in its phase, or stars once it has set. Use it only when the weather is clear. | 204 |
| `/sky.png`, `/preview.png` | The same pictures as PNG | 204 / the preview |
| `/sky.json`, `/preview.json` | Every element drawn, with the Moon's and planets' true positions, rise and set times | 204 / the preview |
| `/health` | `ok` | |

Night is from the end of civil twilight to civil dawn (the Sun's center 6° or more below the horizon). Charts are drawn for the start of each 10-minute slot, a minute ahead, so a frame waking on the 10-minute marks gets an instant answer. Each response carries `X-Sky-Time` (the moment drawn) and `X-Sky-Preview` (`true` for a preview). Add `?at=2026-12-18T23:00:00-05:00` to any URL to draw another moment.

Port 8099 has no password: it only hands out pictures of the sky. Leave it unforwarded on your router. To turn it off, clear the port under **Network** (the sidebar panel keeps working).

## Updates

The Python packages and the base image are pinned, so a version always draws the same chart. A daily workflow moves them forward, renders four reference charts (winter night, summer dusk, autumn dawn, a daytime preview) and compares them with the stored ones pixel by pixel, along with the Moon's and planets' positions. Updates that pass are published as a new patch version; Home Assistant offers them like any add-on update. Tick **Create backup** in the update dialog to be able to roll back.

## Credits

Star positions: the [ESA Hipparcos catalogue](https://cdsarc.cds.unistra.fr/viz-bin/cat/I/239) (I/239, via CDS VizieR), 1,263 stars, computed with [PyEphem](https://rhodesmill.org/pyephem/). Moon, Sun, planets, rise and set: [Astronomy Engine](https://github.com/cosinekitty/astronomy). Moon surface: NASA's [CGI Moon Kit](https://svs.gsfc.nasa.gov/4720/) LROC colour map (NASA/Goddard Space Flight Center/Arizona State University; public domain), as grey. Lettering: [Inter](https://rsms.me/inter/) (SIL Open Font License). Design and renderer: the Stargazer's Summit e-paper design kit.
