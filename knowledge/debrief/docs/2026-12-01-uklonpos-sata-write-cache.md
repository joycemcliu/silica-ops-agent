---
incident: 2026-11-30-uklonpos-sata-write-cache
date: 2026-12-01
store: UKLONPOS
session_id: "codex 01a22f7f-723c-7251-a98b-7832e24e0fa4"
---

[Incident and evidence ledger](../../incidents/2026-11-30-uklonpos-sata-write-cache.md)

## Time sinks

- Initial Grafana connection discovery and session restart | Unmeasured | Check that production query tools loaded before starting telemetry work.
- Automation rollout attribution | Unmeasured | Search AWX worker events by target host alongside host-journal and flush-counter history.

## Asked the user, should have known

- None.

## Wrong assumptions

- The initial investigation prioritized a possible physical disk fault. Comparing peer cache settings and the prior rollout identified a configuration difference with a measurable latency effect (E4–E6).

## Toolkit friction

- [med] [partial] [Grafana MCP] The running session did not expose production tools after the forwarding connection recovered (E1–E3).\
  Proposal: Document how to confirm the production server registered after reconnecting.\
  Status checked: 2026-12-01. A later resumed session exposed the tools and production queries worked.\
  Remaining: Confirm the connection state is visible to the Slack operator.
- [med] [open] [AWX and SSH] Retained worker events did not establish why one host missed the cache re-enable. The SSH account lacked diagnostic access to SMART and the full kernel journal (E5, E9, E11).\
  Proposal: Provide read-only access to AWX job limits and host recaps, and approved hardware diagnostics.\
  Status checked: 2026-12-01. Only retained logs and unprivileged host checks were available.\
  Remaining: Verify access and recover the relevant rollout records.

## Blind spots

- Historical per-process disk I/O and exact sessions for the reported PC crashes, player disconnects, and dongle issues.

## Platform facts learned

| Fact | Evidence | Verified / inferred |
| --- | --- | --- |
| A write-cache policy can persist as an enabled oneshot systemd unit even when a peer receives the replacement policy. | E4–E5 | Verified |
| A peer's latency improvement after a policy change provides evidence of contribution, with disk-model and workload differences still relevant. | E6, E10 | Inferred |

## What helped

- Traefik origin timing separated a session-server burst from a generic device-reachability report.
- Live sysfs, retained host journals, AWX events, and flush counters established which hosts actually changed cache state.
