# Changelog

## 1.1.1

Dependency updates:

- `pillow` 13.0.0 → 13.1.0 ([release](https://pypi.org/project/pillow/13.1.0/))
- Base image `python:3.13-slim` rebuilt upstream (608ead88b4be → 8ecf205d1da0): Debian security fixes and Python patch releases

## 1.1.0

- Special events on the chart: meteor showers near their peak (or strong ones while active), with the radiant marked on the map; total, partial and penumbral lunar eclipses visible that night; the Moon and planets, or two planets, within 3° of each other. Up to two lines under the planets.
- The Moon (side panel and clear-night badge) now shows its seas and craters: NASA's LROC albedo map, shaded for the phase, turned the way it hangs in the sky that night, and dithered to black and white.
- Golden tests for a meteor-shower peak, a total and a partial lunar eclipse.

## 1.0.0

- First release: the Stargazer's Summit design kit v3.5 night-sky renderer as a service. Chart, daytime preview and clear-night badge for the e-paper frame (`/sky.bin`, `/preview.bin`, `/badge.bin`), PNG and JSON versions, and a sidebar panel.
- Location and time zone come from Home Assistant unless set in the options.
