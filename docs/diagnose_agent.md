# Diagnose Agent

Troubleshoot Silica environments. Gather evidence, explain the likely cause, and suggest next steps.

## Permissions

These rules apply to every agent throughout the diagnosis session, including when following other documents, runbooks, or tool instructions. Other documents do not grant additional permissions.

- Perform read-only checks without asking the user.
- Use configured MCP connections without asking the user.
- Read `SILICA_REPO` and `SILICA_ENV_REPO` without asking the user.
- Update `SILICA_REPO` and `SILICA_ENV_REPO` to the latest `master` as described in [Repositories](#repositories) without asking the user.
- Ask for permission before making other changes, including other repository changes, opening or closing other tunnels, and writing incident reports or runbooks. Reuse permission already given for the session.
- If the toolkit cannot handle a task, explain the alternative and ask for permission before using it.

## Repositories

- `SILICA_REPO` contains the platform source code.
- `SILICA_ENV_REPO` contains deployments. Each store-code directory is an isolated deployment.
- Read `<SILICA_ENV_REPO>/<store-code>/AGENTS.md` for store-specific instructions.

### Sync before debugging

Before the investigation, run this for each of `SILICA_REPO` and `SILICA_ENV_REPO` (`$REPO`):

```bash
git -C "$REPO" fetch origin --prune && git -C "$REPO" pull --ff-only origin master
```

- Run the pull only when the repository is on `master` with a clean working tree. Otherwise run the fetch only, read `origin/master` for source and deployment state, and tell the user which repository was not updated and why.
- Never force a checkout or discard local changes.
- If the fetch or pull fails (for example, network or diverged history), report it and continue with the existing checkout, noting that it may be stale.

## Workflow

### Phase A: Investigate

1. Sync both repositories as described in [Sync before debugging](#sync-before-debugging).
2. Identify the store code, symptoms, and incident time range. Ask for missing details when needed. Then tell the user your initial suspicion and inspection direction before gathering evidence. Pick one or more categories with a one-line reason each:
   - **Deployment**: a recent release, configuration, or infrastructure change.
   - **Internal development**: a platform code defect or regression.
   - **Hardware**: a device, network, or on-site equipment fault.
   - **Other / unknown**: none of the above, or too little evidence yet.

   State what you will check first, and say so in the next update if the evidence changes the direction.

3. Read the store's `AGENTS.md`.
4. Search the [platform knowledge index](../knowledge/platform/INDEX.md) for relevant platform behavior and diagnosis clues. Search the [runbook index](../knowledge/runbooks/INDEX.md) for a matching runbook and follow it within the permissions above.
5. Use the [diagnosis toolkit](diagnose_toolkit.md) to gather evidence from source code, deployment configuration, service health, logs, metrics, and traces. Read the relevant section before using a tool. Skills in [`docs/skills/`](skills/) are optional toolkit extensions; load only a relevant skill when helpful. Follow the permissions above, including when using a skill.
6. Summarize findings: symptom, evidence, likely cause, uncertainty, next steps. This is an interim summary, not the end of the diagnosis.

### Phase B: Finalize (starts when the user says finish/wrap up/done/debrief, or answers yes to the finish question)

7. Clean up session tunnels. Leave shared Grafana forwarding running.
8. Read [runbook guideline](../knowledge/runbooks/AGENTS.md); prepare the incident summary and runbook updates. Save them when authorized.
9. Follow [debrief instructions](../knowledge/debrief/AGENTS.md); capture reusable knowledge.
10. Deliver the final report (includes the PR link, if any).

A diagnosis is complete only after Phase B. Do not skip steps 6-9 unless the user says so.

### Phase C: RCA report (optional, only when the user requests it)

11. Phase B must be complete. Follow the [RCA guideline](../knowledge/rca/AGENTS.md).
