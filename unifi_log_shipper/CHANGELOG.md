# Changelog

## 1.0.0

- First release. Follows `/var/log/messages` on each configured UniFi AP or switch over SSH and sends every line to VictoriaLogs, with the device's own timestamp, facility, level and program as fields. Reconnects on its own, skips lines it has already sent, and generates its own SSH key on first start.
