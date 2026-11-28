# Develop a WSL-hosted MCP server

Use `mcp-servers/slack-history-mcp/` for a read-only example and `mcp-servers/google-drive-mcp/` for a tool that writes with approval.

## Server and environment

- Put the entry point, pinned `requirements.txt`, and `<name>.service` under `mcp-servers/<name>/`. Use the shared `.venv/bin/python` for both stdio and HTTP. Reuse `mcp-servers/mcp_http.py` for bearer-protected streamable HTTP at `/mcp`.
- Add a systemd user unit with the repository as its working directory. Pass `--http --host 0.0.0.0 --port <port>` and choose a port that is free on the WSL host. Use the WSL host's Tailscale name or IP in the client URL. `0.0.0.0` listens on all IPv4 interfaces, so restrict access to intended clients with tailnet or firewall rules.
- Add `mcp-servers/env/.env.<name>.example` with uncommented `KEY=value` placeholders and load the matching `.env.<name>` with `EnvironmentFile=` in the unit. Explain which values to replace and which optional assignments to remove. Keep live env files out of Git and store secrets in separate files. Upstream credentials stay on the server. Clients receive only the MCP bearer token.
- Mark read-only tools with `readOnlyHint=True`. Use `prompt` for write tools and choose the Codex approval mode explicitly in both registries.

## WSL bootstrap

Update `scripts/bootstrap-wsl-host.sh` to install the new requirements into the shared venv, create a dedicated HTTP bearer token with `ensure_http_token`, and install, enable, and restart the user unit. Match the token path used by the unit. Preserve existing tokens on reruns and reject sample paths before creating files. Use `check_http` to check for HTTP `401` without credentials. Print the client URL and token file paths without printing the token.

## Local and remote registries

Add the same server name to both registries. In `config/mcp-servers.toml`, register the stdio command and arguments with `{repo}` paths and reference the needed env settings with `{env:NAME}`. In `config/mcp-servers.remote.toml`, add an HTTP entry like this, replacing the server name, host, port, token settings, and approval mode:

```toml
[servers.example_mcp]
type = "http"
url = "http://wsl-host:60012/mcp"
bearer_token_file = "{home}/.local/secrets/example-mcp-http-token"
bearer_token_env = "EXAMPLE_MCP_TOKEN"
codex_default_tools_approval_mode = "prompt"
```

On the client, copy the host's bearer token to `bearer_token_file` with mode `600`. Render the remote registry for Codex and merge the entry into the active profile. Codex uses `url` and reads the token file through the rendered `http_headers_helper`. The renderer uses `bearer_token_env` for Hermes.

```bash
.venv/bin/python scripts/render-mcp-config.py codex --registry config/mcp-servers.remote.toml
```

## Setup guide and verification

Add or update a guide in `docs/setup/` and update its index. Cover host prerequisites, env setup, bootstrap and manual systemd commands, restart and log checks, the client URL, token transfer, and configuration rendering.

From the client, verify that both requests return `401`:

```bash
url=http://wsl-host:60012/mcp
curl -sS -o /dev/null -w '%{http_code}\n' "$url"
curl -sS -o /dev/null -w '%{http_code}\n' \
  -H 'Authorization: Bearer invalid-test-token' "$url"
```

Start a fresh Codex session with the real token file and confirm the server exposes its expected tools. Use tool discovery to verify access without invoking write tools. On the WSL host, rerun bootstrap and confirm the existing client token still works.
