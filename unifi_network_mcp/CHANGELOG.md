# Changelog

## 0.64.0

- Update `unifi-network-mcp` from 0.58.0 to 0.64.0.
  See the [upstream changelog](https://github.com/sirkirby/unifi-mcp/blob/main/CHANGELOG.md).

## 0.58.0

- Update `unifi-network-mcp` from 0.57.4 to 0.58.0.
  See the [upstream changelog](https://github.com/sirkirby/unifi-mcp/blob/main/CHANGELOG.md).

## 0.57.4.1

- Rebuild of 0.57.4 that actually includes the `compat` response mode from 0.45.1.1. The 0.57.4 image had been built before that fix was merged, so it still returned summary-only results. Skip 0.57.4 and install this one.

## 0.57.4

- Update `unifi-network-mcp` from 0.45.1 to 0.57.4.
  See the [upstream changelog](https://github.com/sirkirby/unifi-mcp/blob/main/CHANGELOG.md).

## 0.45.1.1

- Fix: tool results reaching Claude as only a one-line summary ("…Full result is available in structuredContent.") with no data. The add-on now runs the server in `compat` response mode, which sends full results as text. New option `mcp_content_mode` if you ever need the server's own `adaptive` or `compact` modes.
- Still packages `unifi-network-mcp` 0.45.1.

## 0.45.1

- Update `unifi-network-mcp` from 0.45.0 to 0.45.1.
  See the [upstream changelog](https://github.com/sirkirby/unifi-mcp/blob/main/CHANGELOG.md).

## 0.45.0.1

- Startup now checks the UniFi login once and explains the result in the log in plain words: wrong password or non-local account, two-factor turned on, controller lockout, unreachable address, or a certificate that doesn't match `ssl_fingerprint`.
- Add a container health check on the MCP port, so Supervisor can spot a hung server.
- Still packages `unifi-network-mcp` 0.45.0.

## 0.45.0

- Initial add-on release, packaging `unifi-network-mcp` 0.45.0.
- Streamable HTTP on port 3000 (`/mcp`), bearer-token required, Host-header allowlist.
- Read-only by default; create/update/delete each opt-in, always preview-then-confirm.
