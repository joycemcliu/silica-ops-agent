---
title: Cast Event Results greyed out when Video AirDrop cleanup interrupted session initialization
incident_date: 2026-11-30
incident_time_range: "Reported 17:03; recovery time unknown"
timezone: UTC
store: USSANRIM
runbook: ../runbooks/docs/cast-event-results-airdrop-init.md
---

## Report, impact and scope

Staff reported that they could not cast guest session results to recap TVs across rooms and sessions at **USSANRIM (The Rim), USTYSBOR (The Boro), USLAXCER (Cerritos), and USTEXDOM (The Domain)**. Individual video casting still worked. The first report named rooms 1 and 4 at The Rim and later identified two Deadwood Origins guest sessions. Support reported working event casting at ten franchise locations. The investigation checked one of those locations, DENURFOR, in production. The total number of affected sessions and impact outside the four reported stores are unknown. [Slack escalation](https://sandboxvr.slack.com/archives/C046N4EMYRY/p1796059738767329) · [Freshdesk 350765](https://sandboxvr.freshdesk.com/a/tickets/350765)

## Instance details

| Item | Value |
| --- | --- |
| Affected stores | Live Nomad showed `home/client:0.3.3` and `video/client:1.6.6` at all four. |
| Working comparison | DENURFOR ran `home/client:0.3.5` and `video/client:1.6.6`. |
| Live Video settings | All five served bundle `index-5010340f.js`, `VIDEO_DOWNLOAD_ENABLED="true"`, and an empty `CAST_TEST_EVENT_RESULT_EXP_ID_WHITELIST`. |
| Supplied guest session | `ussanrim-261128-G3-194644` was a completed Nov 28 Deadwood Valley booking in room 3. It was distinct from the Nov 30 Deadwood Origins reports. |

## Evidence ledger

| ID | Tag | Command, query or evidence source | Result |
| --- | --- | --- | --- |
| E1 | observed | Slack escalation and replies | Staff reported the four stores, working individual video casts, and working event casts at franchise locations. |
| E2 | observed | Environment checkout and release source | The Nov 20 checkout showed Video 1.6.5. Live reads superseded that pin for this incident. |
| E3 | observed | `curl` GET of live Video HTML and JavaScript through temporary store forwards | All five stores served identical Video settings and entry bundle. The Rim's session bundle used the session ID for the disabled state. |
| E4 | observed | `curl` GET of the Session and Video APIs for the supplied room 3 ID | Booking present, session completed, event ID and URL present, three ready videos. |
| E5 | observed | `curl` GET of `/v1/job/home/client` and `/v1/job/video/client` in live Nomad | Home differed between the affected group and DENURFOR. Video matched. |
| E6 | observed | Home release tags and Video 1.6.6 source via `git show`; local Node harness using SolidJS 1.8.17 and the release cleanup callback | AirDrop on without a manager threw while reading `purgeDirectories` and left the button disabled. Providing a manager or turning AirDrop off allowed initialization and enabled it. |
| E7 | inferred | E1, E3, E5 and E6 | The reproduced initialization failure explains the field reports. A store browser console from the incident was unavailable. |
| E8 | not-checked | Affected Deadwood Origins session IDs, end-to-end physical TV casting, and recovery | No browser reproduction or post-mitigation cast was verified. |

## Findings

Video 1.6.6 starts with session type `T` and updates it from the route in a SolidJS effect. With AirDrop on, an earlier mount callback calls `purgeExpiredVideoDownloads`. Home 0.3.3 does not register the download manager, so accessing `purgeDirectories` throws before the promise rejection handler is attached. The reproduced exception prevented the guest classification effect from running. This failure can affect any session page opened in that version combination. [Video cleanup code](https://github.com/SandboxVR/silica/blob/590f8ab80c26e7ac1dfc04c2248a34bccc985d4d/apps/video/client/src/components/session/useVideoDownloads.ts#L173-L178)

## Actions and recovery timeline

| Timestamp | Action or event | Result |
| --- | --- | --- |
| Nov 30, 17:03 UTC | Initial support request | Staff said results would not cast after TV selection. |
| Nov 30, 17:28 UTC onward | Escalation and store comparisons | Staff reported four affected corporate stores and working casts at franchise stores. |
| Diagnosis | Read live serving configuration and reproduced the release callback with and without the manager | Identified the incompatible Home and Video pairing and closed the temporary store forwards. |
| Follow-up | Opened a bug for cleanup failure isolation | [Notion bug ticket](https://app.notion.com/p/Make-Video-handle-a-missing-download-manager-so-AirDrop-cleanup-cannot-block-session-initialization-429acea359518134ab9eebf54efdb62a) |

## Outcome and remaining work

Production recovery and physical TV playback remain unverified. The proposed mitigation is to pair Video 1.6.6 with a compatible Home release, such as the Home 0.3.5 build observed at DENURFOR. After deployment, a store rep should cast results from a guest session to a recap TV at each affected store.
