# Letting AI agents read the logs

AI agents (Claude Code, Claude Desktop, anything that speaks MCP) can search the server's logs and dashboards through Grafana's official MCP server, [`grafana/mcp-grafana`](https://github.com/grafana/mcp-grafana). They can read, but they can't change anything.

```
Claude Code / Claude Desktop  --(tailnet, bearer token)-->  http://debian:3003/mcp
                                                              tailscale serve
                                                              127.0.0.1:3003
                                                              grafana-mcp container
                                                              --(Viewer service account)--> Grafana --> Loki
```

## Why it's read-only, three times over

1. **Grafana permissions.** The server acts as the `mcp-readonly` service account, which has the Viewer role. Grafana itself refuses anything a Viewer can't do.
2. **No write tools.** It runs with `--disable-write`, so tools that create or change dashboards, alerts, annotations and so on aren't even offered to the agent.
3. **Nothing new on the network.** The container is published on `127.0.0.1` only (Docker ports skip `ufw`) and reaches the tailnet through `tailscale serve`, like Grafana. Clients must also send a bearer token (`MCP_GRAFANA_SERVER_TOKEN`), so a device on the tailnet without the token gets `401`.

It is memory-capped at 128 MB (`logging_mcp_memory_limit`) and logs one line per tool call (`--log-tool-calls`), which ends up in Loki like every other container: `{job="docker", container="grafana-mcp"}`.

## Setting it up (two playbook runs)

Grafana only shows a service-account token once, so the token can't be created by Ansible and kept in the vault in the same step.

1. Run the playbook. The `logging` role creates the `mcp-readonly` service account (Viewer) and prints the next steps.
2. In Grafana (`http://debian:3002/`): **Administration > Users and access > Service accounts > mcp-readonly > Add service account token**. No expiry is fine for a homelab, or set one and repeat this step when it runs out.
3. Make a second random token for the clients: `openssl rand -hex 32`.
4. `ansible-vault edit group_vars/all/vault.yml` and add:
   ```yaml
   vault_grafana_mcp_token: glsa_...          # from step 2
   vault_grafana_mcp_client_token: 3f9c...    # from step 3
   ```
5. Run the playbook again. It starts `grafana-mcp` and runs `tailscale serve --bg --http=3003`.

## Connecting Claude Code

On any machine on the tailnet (WSL, the Windows laptop, the work laptop):

```bash
claude mcp add --transport http --scope user homelab-grafana http://debian:3003/mcp \
  --header "Authorization: Bearer <client token>"
```

Then `/mcp` inside Claude Code should list `homelab-grafana` as connected. Try: *"Use homelab-grafana to show the eth-watchdog log lines from the last 24 hours."*

`--scope user` keeps the token in your own `~/.claude.json`, out of any repo. Don't use `--scope project` with the token written into `.mcp.json`.

## Connecting Claude Desktop

Claude Desktop's **custom connectors** (Settings > Connectors) are called from Anthropic's cloud, so they can't reach a tailnet-only server. Use a **local** MCP server instead: it runs on your PC and uses your network, Tailscale included. [`mcp-remote`](https://www.npmjs.com/package/mcp-remote) bridges Claude Desktop's local (stdio) servers to an HTTP one. It needs Node.js.

In `claude_desktop_config.json` (Settings > Developer > Edit Config):

```json
{
  "mcpServers": {
    "homelab-grafana": {
      "command": "npx",
      "args": [
        "-y", "mcp-remote",
        "http://debian:3003/mcp",
        "--allow-http",
        "--header", "Authorization:${AUTH_HEADER}"
      ],
      "env": { "AUTH_HEADER": "Bearer <client token>" }
    }
  }
}
```

`--allow-http` is fine here: the traffic runs inside Tailscale's WireGuard tunnel. Restart Claude Desktop afterwards.

The Claude web and mobile apps can't use it, for the same reason as custom connectors.

## Troubleshooting

- `401`: wrong or missing bearer token.
- `403` mentioning the host: the client used a name that isn't in `logging_mcp_allowed_hosts` (for example `debian.<tailnet>.ts.net:3003` or a `100.x` IP). Add it in `roles/logging/defaults/main.yml` and re-run.
- Tools fail with Grafana `401`: the service-account token in the vault is wrong or expired. Make a new one (step 2), update the vault, re-run.
- Logs: `sudo docker logs grafana-mcp`.

## Turning it off

`sudo docker compose -f ~/logging/mcp/docker-compose.yml down` and `sudo tailscale serve --http=3003 off`, then remove the two vault entries so the next playbook run doesn't bring it back. Deleting the service account in Grafana revokes its token immediately.
