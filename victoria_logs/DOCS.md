# VictoriaLogs

Runs [VictoriaLogs](https://docs.victoriametrics.com/victorialogs/), a small and fast log database, inside Home Assistant, with a syslog receiver turned on. Point your UniFi console (or anything else that speaks syslog) at it and every device's log is kept, searchable, after the device itself has rotated or rebooted it away.

## What it listens on

| Port | What |
|---|---|
| `514/udp`, `514/tcp` | Syslog, RFC 3164 or RFC 5424. The sender's IP is stored in `remote_ip` |
| `9428/tcp` | Web UI (`/select/vmui/`) and the HTTP query and ingestion API |

The web UI is also in the Home Assistant sidebar as **Logs**. Keep both ports on your LAN: never port-forward them.

## Configuration

| Option | What it does |
|---|---|
| `retention_period` | How long logs are kept, e.g. `30d`, `12w`, `1y`. Default `30d` |
| `max_disk_usage` | Also drop the oldest days once the database passes this size, e.g. `10GiB`. Empty or `0` turns the cap off |
| `use_receive_time` | Stamp each line with the time it arrived instead of the sender's clock. On by default: RFC 3164 timestamps carry no time zone, and senders disagree (a UniFi console sends UTC, its APs local time) |
| `timezone` | Only when `use_receive_time` is off: the time zone of the senders' clocks. Empty uses Home Assistant's time zone |
| `http_username` / `http_password` | Optional basic auth for the web UI and API. Set both or neither |
| `log_level` | VictoriaLogs' own log level |
| `extra_args` | Extra [VictoriaLogs flags](https://docs.victoriametrics.com/victorialogs/#list-of-command-line-flags), one per entry, e.g. `-syslog.ignoreFields.udp=proc_id` |

The database is stored in the add-on's private data folder and left out of Home Assistant backups, since it can grow to gigabytes.

## Sending UniFi logs here

In UniFi Network, go to **Settings → Control Plane → Integrations → Activity Logging (Syslog)** (the menu has moved between versions; search settings for "syslog" if it isn't there):

1. Choose **SIEM Server** (or "Remote syslog server").
2. Server address: your Home Assistant IP. Port: `514`.
3. Include the device logs, and **debug logs** if offered. Those carry the access points' and switches' kernel messages, which is where radio and firmware faults show up.
4. Apply. Devices pick the setting up within a minute or two.

## Searching

Open the web UI and try (LogsQL):

```
_time:1h                                   everything from the last hour
_time:1d BcnCheck                          a word anywhere in the message
_time:7d remote_ip:192.168.2.233           one device
_time:1d app_name:kernel ("Beacon OFF" or BcnCheck or timeout)
_time:1d | stats by (remote_ip) count()    lines per device
```

From a script:

```
curl http://<ha-ip>:9428/select/logsql/query --data-urlencode 'query=_time:1h BcnCheck'
```

Events from the UniFi console itself arrive in CEF format. They have no `_msg`; the text is in `cef.name` and `cef.extension.msg`, e.g. `_time:1d app_name:CEF cef.extension.msg:~"Syslog"`.

See the [LogsQL docs](https://docs.victoriametrics.com/victorialogs/logsql/) for the full language.

## Credits

Packaging builds on the MIT-licensed [VictoriaMetrics-Community add-on](https://github.com/VictoriaMetrics-Community/homeassistant-addon-victorialogs), whose icon this uses. This version adds the syslog ports, a disk cap, time-zone handling and backup exclusion.
