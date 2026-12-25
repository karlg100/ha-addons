# Changelog

## 1.57.0

- Update VictoriaLogs from 1.56.0 to 1.57.0.
  See the [release notes](https://github.com/VictoriaMetrics/VictoriaLogs/releases/tag/v1.57.0).

## 1.56.0.1

- New option `use_receive_time`, on by default: each line is stamped with the time it arrived. A UniFi console sends its timestamps in UTC while its APs use local time, and syslog's short timestamp format says neither, so console events were stored hours in the future.

## 1.56.0

- First release. Packages [VictoriaLogs 1.56.0](https://github.com/VictoriaMetrics/VictoriaLogs/releases/tag/v1.56.0) with syslog on UDP and TCP 514, the web UI in the sidebar, a retention period and disk cap, and optional basic auth.
