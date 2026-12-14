# UniFi Log Shipper

UniFi access points and switches keep their system log in a small in-memory buffer: minutes to hours of history, gone on every reboot. UniFi's own SIEM export only sends console and client events, not the devices' kernel and driver messages, which is where radio hangs, firmware timeouts and crashes show up.

This add-on fills that gap. It keeps one SSH session open to each device, follows `/var/log/messages` (`tail -F`), and sends every line to the [VictoriaLogs add-on](../victoria_logs). Nothing is changed on the devices.

## Setup

1. Install and start the **VictoriaLogs** add-on first.
2. Install this add-on and start it once. Its log shows **this add-on's public SSH key** (it generates its own on first start; the private key never leaves Home Assistant).
3. In UniFi Network, go to **Settings → System → Advanced → Device Authentication**, make sure **Device SSH Authentication** is on, and add that key under **SSH Keys**. Note the **username** shown there.
4. In this add-on's **Configuration**, set `ssh_user` to that username and list your devices:

   ```yaml
   devices:
     - name: 2ndFloor
       host: 192.168.2.233
     - name: Basement
       host: 192.168.0.187
   ```

5. Restart the add-on. The log shows `<name>: streaming <ip>` for each device.

## What gets stored

Each line becomes one VictoriaLogs entry:

| Field | Example |
|---|---|
| `_msg` | `BcnCheck: nobcn still occur within 772920 sec for band 0 (rai0)!!` |
| `device` | `2ndFloor` (the name you gave; also the stream) |
| `device_ip` | `192.168.2.233` |
| `app`, `pid` | `kernel`, `hostapd`, `mcad`… |
| `facility`, `level` | `kern`, `warn` |
| `device_time` | the device's own timestamp |
| `source` | `ssh` |

`_time` is the device's timestamp. If a line's timestamp is clearly wrong (more than a day in the future, or more than 30 days old, as with lines written at boot before NTP has set the clock), the arrival time is used instead and `clock_suspect: true` is added. Older history lines read on first connect keep their own time.

## Searching

In the VictoriaLogs web UI:

```
_time:1d device:2ndFloor app:kernel
_time:7d BcnCheck
_time:7d ("Beacon OFF" or BcnCheck or "MCU" or watchdog or oops)
_time:1d | stats by (device) count()
```

## Options

| Option | What it does |
|---|---|
| `victorialogs_url` | Where to send. The default reaches the VictoriaLogs add-on from this repository by its internal hostname; use `http://<ha-ip>:9428` for anything else |
| `victorialogs_username` / `_password` | Only if VictoriaLogs has basic auth on |
| `ssh_user` | The Device SSH username from UniFi |
| `devices` | Name and IP of each AP or switch |
| `history_lines` | Lines of existing log read on each (re)connect, default 1000. Lines already sent are skipped, so a reconnect after a reboot captures the lead-up without storing anything twice |
| `timezone` | The devices' time zone (UniFi uses the site's). Empty uses Home Assistant's |
| `drop_patterns` | Regular expressions for lines not worth storing. The defaults drop the Bluetooth daemons' constant reconnect errors |
| `forget_host_keys` | Turn on once after replacing or resetting a device so its new SSH host key is accepted |

## Notes

- Device SSH must stay enabled in UniFi. If UniFi turns it off or the key is removed, the log says so and the add-on keeps retrying.
- Only devices that accept the Device Authentication key work. UniFi consoles (UDM, UCG) use their own SSH login, and some switches (a USW Ultra, for one) refuse device SSH; leave those out. The console's own events can reach VictoriaLogs through UniFi's SIEM setting instead.
- Each open session is visible on the device as one `dropbear` login.
