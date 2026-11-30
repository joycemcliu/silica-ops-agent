---
title: "Notion MCP server"
description: "Find Notion databases and create approved pages with database-specific defaults."
tags: [mcp, notion, rca, setup]
---

# Set up the Notion MCP server

`notion` lists accessible Notion data sources and their pages. It creates approved pages with a title, body, and database-specific property defaults.

## Prerequisites

- The [repository Python environment](setup-python-venv.md) and `uv`.
- A Notion internal connection with read, insert, and update content capabilities. Grant it access to the ticket database. For a remote deployment, use a Linux or WSL host with systemd and a free TCP port `60012`. [Notion connection capabilities](https://developers.notion.com/reference/capabilities)

## Setup

1. Grant the connection access to the databases you want to use.
2. On the machine running the server, store the Notion connection token in `~/.local/secrets/notion-token` with mode `600`.
3. Copy `mcp-servers/env/.env.notion.example` to `mcp-servers/env/.env.notion`. Set `NOTION_DATABASE_ID` to the ticket destination's database UUID. Use the `database_id` returned by `list_databases`. The destination must contain exactly one data source. For an existing deployment, replace `NOTION_DATA_SOURCE_ID` with `NOTION_DATABASE_ID` and use the database UUID. The systemd unit supplies the credential paths.

### Local stdio

```bash
uv pip install --python .venv/bin/python -r mcp-servers/notion-mcp/requirements.txt
.venv/bin/python scripts/render-mcp-config.py codex
```

Merge the `notion` entry into the active Codex configuration and start a fresh session.

### Linux or WSL host

With `.env.notion` and the connection token in place, run `scripts/bootstrap-wsl-host.sh` on a host configured for [Slack History](slack-history-mcp.md). Bootstrap includes Notion when `.env.notion` exists and reuses the HTTP token on reruns. For a standalone installation, run these commands from the repository root.

```bash
uv pip install --python .venv/bin/python -r mcp-servers/notion-mcp/requirements.txt
install -d -m 700 "$HOME/.local/secrets"
if [[ ! -e "$HOME/.local/secrets/notion-mcp-http-token" ]]; then
  (umask 077 && set -o noclobber && openssl rand -hex 32 > "$HOME/.local/secrets/notion-mcp-http-token")
fi
mkdir -p "$HOME/.config/systemd/user"
sed "s|%h/silica-ops-agent|$PWD|g" mcp-servers/notion-mcp/notion-mcp.service \
  > "$HOME/.config/systemd/user/notion-mcp.service"
systemctl --user daemon-reload
systemctl --user enable --now notion-mcp
```

For direct tailnet access, restrict TCP port `60012` to intended clients and set the remote registry URL to `http://<wsl-tailnet-name>:60012/mcp`. For SSH forwarding, forward port `60012` and keep the registry's loopback URL. Keep the Notion connection token on the host. Copy only the HTTP token from the host to `~/.local/secrets/notion-mcp-http-token` on the client and set mode `600`.

```bash
.venv/bin/python scripts/render-mcp-config.py codex --registry config/mcp-servers.remote.toml
```

Merge the remote `notion` entry into the active Codex profile. For Hermes, render with `hermes` and export the HTTP token as `NOTION_MCP_TOKEN`.

## Verification

For HTTP, substitute the client URL below and confirm that both requests return `401`.

```bash
url=http://127.0.0.1:60012/mcp
curl -sS -o /dev/null -w '%{http_code}\n' "$url"
curl -sS -o /dev/null -w '%{http_code}\n' -H 'Authorization: Bearer invalid-test-token' "$url"
```

In a fresh Codex session, confirm that `notion` exposes the three tools below.

## Usage

- `list_databases` returns database IDs, data source IDs, property names and types, and any configured defaults and select options. With no arguments it fetches every page of Notion search results visible to the connection, independently of the ticket destination. Supply `query` to filter by title or `page_size` and `cursor` to paginate manually. Notion search uses an index that can lag behind changes in access. [Notion search limitations](https://developers.notion.com/reference/search-optimizations-and-limitations)
- `list_database_pages` takes a `data_source_id` and returns page titles, IDs, and URLs.
- `create_followup_ticket` requires `page_title` and `content` and writes to the sole data source of the database configured by `NOTION_DATABASE_ID`. If the database has zero or multiple data sources, the tool fails before writing. Pass plain text or a list of Notion blocks as the content. Pass optional Notion `properties` to override defaults or fill additional fields. The tool returns the page ID, URL, and action.

```json
{
  "page_title": "notion mcp server testing",
  "content": "testing only"
}
```

To reuse an existing page, name a text property in `match_text_property` and include its value in `properties`. An approved property-only revision sets `replace_existing=true` and `content=null`. Use one writer host per data source so local processes share the lock.

## Troubleshooting

After updating the server, its environment, or its token, restart with `systemctl --user restart notion-mcp` and start a fresh Codex session to refresh the tool schema. Check logs with `journalctl --user -u notion-mcp -n 30 --no-pager`. For a Notion `404`, verify the destination ID and the connection's database access. For a `400`, check property names, types, and select values. If the outcome of a write is uncertain, check the selected database for the page before retrying.

## Cleanup

Disable the remote unit with `systemctl --user disable --now notion-mcp`. Remove the `notion` entry from the client configuration. Revoke the Notion connection when it is no longer used.
