---
incident: 2026-11-30-cast-event-results-airdrop-init
date: 2026-12-01
store: USSANRIM
session_id: "codex 01a22f6b-10dc-7200-af41-9528d2e892d1"
---

[Incident report](../../incidents/2026-11-30-cast-event-results-airdrop-init.md)

## Time sinks

- Release comparison | Unmeasured | Checking both live client images at an affected and working store before reading Terraform history would have surfaced the version mismatch earlier.
- Reproduction setup | Unmeasured | A small SolidJS harness was enough to test mount ordering. Fetching the pinned dependency required network approval.

## Asked the user, should have known

- None. The incident thread did not provide an affected session ID.

## Wrong assumptions

- The first version comparison used stale Terraform pins. Live Nomad showed Video 1.6.6. Matching Video bundles and flags narrowed the investigation, but did not establish that the Home host exposed the same capabilities.

## Toolkit friction

- [med] [open] [Store deployment check] The diagnosis needed separate reads of live Home and Video job images and the Video browser flag.\
  Proposal — Add a read-only comparison of the Home and Video images and the served AirDrop flag to the deployment check.\
  Status checked 2026-12-01 — Manual reads verified the pairing at four affected stores and one working control.\
  Remaining — Implement the comparison and validate its output on a recurrence.

## Blind spots

- No incident-time store browser console, exact Nov 30 Deadwood Origins IDs, or post-deployment physical TV check.

## Platform facts learned

| Fact | Evidence | Status |
| --- | --- | --- |
| Video AirDrop uses the Home window's download manager. | Home release source and Video cleanup callback. | Verified |
| A synchronous AirDrop cleanup error can stop the guest-type effect and leave Cast Event Results disabled. | Release callback reproduced with SolidJS 1.8.17 and the supplied guest ID. | Verified in local harness |

## What helped

- The live Home image split separated affected stores from the working control. The local reproduction isolated the browser initialization failure.
