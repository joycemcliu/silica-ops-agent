# Setup guides

Run setup commands from the repository root unless a guide states otherwise.

| Guide                                                             | Purpose                                                                                                     | Keywords                                                                         |
| ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| [Codex and Hermes session hooks](diagnose-agent-session-hooks.md) | Connect session startup to agent lifecycle hooks with repository scoping.                                   | Codex, Hermes, agent, hooks, session, integration                                |
| [Repo-local Python environment](setup-python-venv.md)             | Create or reuse .venv and install the pinned WinRM dependency.                                              | Python, venv, uv, dependencies, WinRM, macOS                                     |
| [Grafana MCP forwarding](grafana-mcp-forward.md)                  | Prepare local tools and Kubernetes access for dev and prod Grafana MCP forwarding.                          | Grafana, MCP, Kubernetes, kubectl, port forwarding, automatic reconnection       |
| [Hermes Grafana MCP configuration](hermes-grafana-mcp.md)         | Human setup of dev and prod Grafana MCP servers for Hermes profiles and workers.                            | Hermes, Grafana, MCP, profiles, shared configuration                             |
| [Windows access through WinRM](windows-winrm.md)                  | Configure the client, Windows remoting, and credentials for direct dev access or a production store tunnel. | Windows, WinRM, PowerShell, WSL, sshuttle, credentials, dev, staging, production |
| [Render MCP server configuration](mcp-servers.md)                 | Generate Codex and Hermes MCP config for all diagnose agents from one shared registry.                      | MCP, Codex, Hermes, registry, parity, Slack, Grafana                             |
| [Slack history MCP server](slack-history-mcp.md)                  | Register the read-only Slack history MCP server so local diagnosis agents can read Slack threads.           | Slack, MCP, Hermes, Codex, history, read-only                                    |
| [Google Drive RCA MCP server](google-drive-mcp.md)                | Publish approved RCA reports as Google Docs in the shared RCA folder.                                       | Google Drive, Google Docs, MCP, RCA, approvals                                   |
| [Notion RCA MCP server](notion-mcp.md)                            | Save approved RCA follow-up tickets in Notion.                                                              | Notion, MCP, RCA, approvals                                                      |
| [Slack debug agent](slack-debug-agent.md)                         | Run the private Slack diagnosis listener with Codex sandbox approvals, documentation PRs, and systemd.      | Slack, Codex, Socket Mode, Ubuntu, systemd, approvals                            |

To add a guide, copy [\_TEMPLATE.md](_TEMPLATE.md) to `<topic>.md`, replace the example content, and add a link to this index.
