---
title: "Notion RCA MCP server"
description: "Save approved RCA follow-up tickets in a shared Notion data source."
tags: [mcp, notion, rca, setup]
---

# Set up the Notion RCA MCP server

`notion_rca` creates and revises approved RCA follow-up tickets in one Notion data source. Each ticket links to its RCA Google Doc and is matched by the original Slack thread timestamp.

## Prerequisites

- The [repository Python environment](setup-python-venv.md) and `uv`.
- A Notion internal connection with read, insert, and update content capabilities. Grant it access to the ticket database. For a remote deployment, use a Linux or WSL host with systemd and a free TCP port `60012`. [Notion connection capabilities](https://developers.notion.com/reference/capabilities)

## Setup

1. In the ticket data source, keep the existing title property and add these properties if needed.

   | Property        | Notion type |
   | --------------- | ----------- |
   | Slack Thread ID | Text        |
   | Follow-up       | Text        |
   | RCA Document    | URL         |

2. Copy `mcp-servers/env/.env.notion.example` to `mcp-servers/env/.env.notion`. Set `RCA_NOTION_DATA_SOURCE_ID` to the data source UUID. In the Notion database menu, open **Manage data sources** and copy the data source ID. [Notion's data source ID instructions](https://developers.notion.com/guides/get-started/upgrade-guide-2025-09-03)
3. On the machine running the server, store the Notion connection token in `~/.local/secrets/notion-rca-token` with mode `600`.

### Local stdio

```bash
uv pip install --python .venv/bin/python -r mcp-servers/notion-mcp/requirements.txt
.venv/bin/python scripts/render-mcp-config.py codex
```

Merge the `notion_rca` entry into the active Codex configuration and start a fresh session.

### Linux or WSL host

With `.env.notion` and the connection token in place, run `scripts/bootstrap-wsl-host.sh` on a host configured for [Slack History](slack-history-mcp.md). Bootstrap includes Notion when `.env.notion` exists and reuses the HTTP token on reruns. For a standalone installation, run these commands from the repository root.

```bash
uv pip install --python .venv/bin/python -r mcp-servers/notion-mcp/requirements.txt
install -d -m 700 "$HOME/.local/secrets"
if [[ ! -e "$HOME/.local/secrets/notion-rca-mcp-http-token" ]]; then
  (umask 077 && set -o noclobber && openssl rand -hex 32 > "$HOME/.local/secrets/notion-rca-mcp-http-token")
fi
mkdir -p "$HOME/.config/systemd/user"
sed "s|%h/silica-ops-agent|$PWD|g" mcp-servers/notion-mcp/notion-mcp.service \
  > "$HOME/.config/systemd/user/notion-mcp.service"
systemctl --user daemon-reload
systemctl --user enable --now notion-mcp
```

For direct tailnet access, restrict TCP port `60012` to intended clients and set the remote registry URL to `http://<wsl-tailnet-name>:60012/mcp`. For SSH forwarding, forward port `60012` and keep the registry's loopback URL. Keep the Notion connection token on the host. Copy only the HTTP token from the host to `~/.local/secrets/notion-rca-mcp-http-token` on the client and set mode `600`.

```bash
.venv/bin/python scripts/render-mcp-config.py codex --registry config/mcp-servers.remote.toml
```

Merge the remote `notion_rca` entry into the active Codex profile. For Hermes, render with `hermes` and export the HTTP token as `NOTION_RCA_MCP_TOKEN`.

## Verification

Start a fresh client session and confirm that `notion_rca` exposes `create_followup_ticket`. For HTTP, substitute the client URL below and confirm that both requests return `401`.

```bash
url=http://127.0.0.1:60012/mcp
curl -sS -o /dev/null -w '%{http_code}\n' "$url"
curl -sS -o /dev/null -w '%{http_code}\n' -H 'Authorization: Bearer invalid-test-token' "$url"
```

## Usage

After approval, pass the root Slack thread timestamp as `slack_thread_id`, the proposed `title` and `description`, and the published Google Doc URL as `rca_doc_url`. The tool returns the ticket ID, URL, and action. Use `replace_existing=true` for an approved update to the title, follow-up description, and Google Doc link. Legacy tickets can be matched after their owners fill in the `Slack Thread ID` property. Use one writer host per data source so local MCP processes can share the lock.

## Troubleshooting

After editing `.env.notion` or replacing the token, restart with `systemctl --user restart notion-mcp`. Check logs with `journalctl --user -u notion-mcp -n 30 --no-pager`. For a Notion `404`, verify the data source ID and the connection's database access. For a `400`, check property names and types. If the outcome of a write is uncertain, check the ticket database for the Slack thread ID before retrying.

## Cleanup

Disable the remote unit with `systemctl --user disable --now notion-mcp`. Remove the `notion_rca` entry from the client configuration. Revoke the Notion connection when it is no longer used.
