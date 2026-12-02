---
title: "Set up the Slack debug agent"
description: "Configure and deploy the Slack diagnosis and RCA listener."
tags: [slack, codex, diagnosis, macos, ubuntu, systemd, approvals]
---

# Set up the Slack debug agent

Run one Socket Mode listener per Slack app. Authorized operators can start a diagnosis in a Slack channel thread or use the private slash-command workflow.

## Prerequisites

- macOS or Ubuntu with Python 3.11+, `uv`, Git, `gh`, and Codex CLI with a compatible `app-server`. Use the [shared Python environment](setup-python-venv.md). The systemd instructions apply to Ubuntu.
- Root `config.env` with valid `SILICA_REPO` and `SILICA_ENV_REPO` paths. Relative paths resolve from the toolkit root.
- Read-only production access and existing [Grafana MCP connections](grafana-mcp-forward.md).
- A Git author, push access, authenticated `gh`, and a writable sibling `../worktree/` directory for documentation PRs. Verify these as the service user.

## Setup

### Configure the Slack app

1. Create or update the internal app from `slack-debug-agent/slack-app-manifest.json`. Install it in the workspace. Reinstall after changing scopes. For diagnosis follow-ups without another mention, enable the `message.channels` and `message.groups` bot events.
2. Configure the user token's read scopes for the escalation channel and any channels where linked diagnosis is needed. Use `channels:history` and `channels:read` for public channels, or `groups:history` and `groups:read` for private channels. The token owner needs access to the linked channel.
3. Collect the `xoxb-` bot token, the `xoxp-` user token, and an `xapp-` app token with `connections:write`. Record the user token owner's Slack member ID, the escalation channel ID, and the workspace hostname.

### Configure the listener

From the toolkit root, install dependencies and create the environment file on first setup.

```bash
uv pip install --python .venv/bin/python -r slack-debug-agent/requirements.txt
install -m 600 slack-debug-agent/deploy/service.env.example slack-debug-agent/deploy/service.env
```

Fill in `slack-debug-agent/deploy/service.env` using the template. Set `SLACK_USER_TOKEN_OWNER_ID` to the user token owner's ID and `SLACK_DEBUG_ALLOWED_USERS` to the comma-separated IDs of operators who may use the bot. An empty list grants access to nobody. Set `PATH` to include Codex and the diagnosis tools. Use literal paths in the environment file. Keep it out of Git. The agent runs as the service user and can read it.

For deployment, create a dedicated Codex home outside the repository as the service user.

```bash
install -d -m 700 "$HOME/.local/share/slack-debug-codex"
cp slack-debug-agent/deploy/codex.config.toml "$HOME/.local/share/slack-debug-codex/config.toml"
CODEX_HOME="$HOME/.local/share/slack-debug-codex" codex login
```

Set `SLACK_DEBUG_CODEX_HOME` to that absolute path. Configure `grafana_mcp_ops_dev` and `grafana_mcp_ops_prod` in its `config.toml` using the existing read-only endpoints. Keep execpolicy rules out of the dedicated home and the toolkit's `.codex/rules/` directory. The listener uses sandboxed, user-reviewed approvals and disables sandbox networking.

For local testing with an existing login, set `SLACK_DEBUG_CODEX_HOME=~/.codex` and append `--profile diagnose` to both foreground commands below. This loads `~/.codex/diagnose.config.toml` and inherits existing command approval rules. Use absolute paths for file references inside the profile.

### Deploy as a systemd user service

Copy `slack-debug-agent/deploy/slack-debug-agent.service` to `~/.config/systemd/user/`. Set its `WorkingDirectory`, `EnvironmentFile`, and both paths in `ExecStart` to the actual checkout. The unit reads the repo-local `slack-debug-agent/deploy/service.env`.

```bash
systemctl --user daemon-reload
systemctl --user enable --now slack-debug-agent
systemctl --user status slack-debug-agent
```

For startup at boot and operation after logout, enable lingering with `loginctl enable-linger "$USER"`. Use `systemctl --user restart slack-debug-agent` after changes. Stop the service before running a foreground listener for the same app.

## Verification

From the toolkit root, validate configuration locally, then run the listener in the foreground.

```bash
.venv/bin/python slack-debug-agent/main.py --env-file slack-debug-agent/deploy/service.env --check
.venv/bin/python slack-debug-agent/main.py --env-file slack-debug-agent/deploy/service.env
```

`--check` validates paths, token formats, and local Codex configuration. The running listener verifies the Slack workspace and user token owner.

1. Start a diagnosis by mentioning the bot with `debug` and an issue description. Confirm the acknowledgement, initial suspicion, and findings appear in that thread, with no DM or standalone post. Repeat with `diagnose` and a permalink from the same channel. For an incident reply, copy its full link with `thread_ts`.
2. Request a harmless operation that requires sandbox approval. Confirm Slack shows the operation and working directory, waits for the requester, and honors approval or denial.
3. Reply `finish` and confirm cleanup and the final report appear in the original thread. For an authorized documentation update, verify the PR and worktree cleanup.
4. Restart the listener and reply in the same thread. Confirm the conversation resumes and old approval buttons are inactive.
5. Mention the bot in a channel and ask it to check a deployment. Confirm it posts findings in that thread. Reply there without tagging the bot again and confirm it continues the investigation.

Run the local test suite to check listener behavior and the installed Codex app-server protocol.

```bash
PYTHONPATH=slack-debug-agent .venv/bin/python -m unittest discover -s slack-debug-agent/tests -v
```

## Usage

| Command                             | Result                                                                                                 |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `/diagnose <incident-permalink>`    | Start a diagnosis in a private DM. In a DM, `help debugging on <incident-permalink>` also works.       |
| `/debrief <slack-thread-permalink>` | Run Phase B in the original diagnosis DM. Use your diagnosis DM link or the linked incident thread.    |
| `/report <slack-thread-permalink>`  | Draft an RCA from saved findings in the original diagnosis DM. The **Draft RCA** button does the same. |

In a channel the bot has joined, ask `@Silica debug agent on USEMEBAY, help to check the deployment on holodeck 3` to investigate in that Slack thread. The requester can follow up by replying in the same thread. Findings and approval requests are visible to everyone with access to the channel, and only the requester can approve operations.

Send a top-level DM or mention the bot directly in a channel for a general chat. Use `@Silica debug agent debug <issue description>` or `@Silica debug agent diagnose <same-channel permalink>` to start a diagnosis in the channel thread. If the incident is in another channel, provide a non-sensitive description instead. Reply `finish` or `report` in the same thread to continue the workflow. See [Slack diagnosis behavior](../diagnose_agent_in_slack.md) and the [RCA workflow](../report_agent_in_slack.md).

Ask `@Silica debug agent what’s the latest incident?` in the channel where incidents are reported. The bot uses recent messages from that channel and answers in the Slack thread.

Use **Approve**, **Deny**, or **Others** for sandbox requests. **Others** declines the operation and sends your instructions to the next turn. Approvals expire after ten minutes. Set `SLACK_DEBUG_ACTIVITY=off` to hide progress updates. Set `SLACK_DEBUG_FAST=on` in `service.env` and restart to run Codex in Fast mode (priority service tier: about 2x speed, higher usage).

To stop a running agent immediately, press **⏹ Stop** on its activity message or reply `stop` in the thread. The listener interrupts the current Codex turn, declines any pending approval, and keeps the session so a later reply continues it. After a restart, the listener posts a restart notice in each thread whose session it interrupted. Reply in the original Slack thread to continue after idle shutdown, a pause, or a restart. Pending requests and queued replies must be reissued. Keep `SLACK_DEBUG_CODEX_HOME` stable and protect it along with `slack-debug-agent/state/sessions.sqlite3`, which stores Slack thread mappings and findings.

## Troubleshooting

- **Startup fails.** Run `--check`, then inspect `journalctl --user -u slack-debug-agent -n 50 --no-pager` for a managed deployment. Verify the unit paths, environment file, and service user's `PATH`.
- **Incident read fails.** Check the user token's read scopes, channel membership, and the full thread permalink.
- **Approval never appears.** Check the service's Codex version and rerun the live approval check.
- **Git or Grafana fails.** Restore access as the service user. Preserve any failed documentation worktree for recovery.

## Cleanup

Run `systemctl --user disable --now slack-debug-agent` before removing the installed unit or its environment file. After removing the unit, run `systemctl --user daemon-reload`. Preserve shared Grafana forwarding and any state, worktrees, or PRs needed for recovery.
