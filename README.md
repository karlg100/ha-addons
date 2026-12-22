# Karl's Home Assistant Add-ons

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fkarlg100%2Fha-addons)

## Add-ons

### [UniFi Network MCP](./unifi_network_mcp)

Runs the [sirkirby/unifi-mcp](https://github.com/sirkirby/unifi-mcp) Network server so Claude (or any MCP client) can monitor and manage a UniFi network. Read-only by default, bearer-token protected.

### [VictoriaLogs](./victoria_logs)

[VictoriaLogs](https://docs.victoriametrics.com/victorialogs/) log database with a built-in syslog receiver. Point UniFi remote logging at it to keep every AP's and switch's log, searchable from the Home Assistant sidebar.

### [UniFi Log Shipper](./unifi_log_shipper)

Follows each UniFi AP's and switch's own log over SSH and stores every line in VictoriaLogs, so kernel and radio-driver messages survive the device's small buffer and reboots.

### [Summit Night Sky](./summit_sky)

Tonight's star chart, Moon phase and planets as seen from your deck, rendered for the Stargazer's Summit e-paper frame (and shown in the sidebar). Location comes from Home Assistant.

## Installing

Click the button above, or in Home Assistant go to **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add:

```
https://github.com/karlg100/ha-addons
```

Each version is published as a prebuilt image, so installs and updates are a quick download, and older versions stay available for rollback (see the add-on's Documentation tab).
