# Changelog

## 1.0.1

- History lines older than a day (read from a device's log on first connect) now keep their own timestamp. 1.0.0 stamped them with the arrival time and marked them `clock_suspect`, which was meant only for wrong clocks.
- New icon and logo of its own (the first release reused the UniFi MCP add-on's artwork).

## 1.0.0

- First release. Follows `/var/log/messages` on each configured UniFi AP or switch over SSH and sends every line to VictoriaLogs, with the device's own timestamp, facility, level and program as fields. Reconnects on its own, skips lines it has already sent, and generates its own SSH key on first start.
