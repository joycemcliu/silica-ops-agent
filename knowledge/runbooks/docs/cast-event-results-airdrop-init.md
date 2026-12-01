---
title: Cast Event Results greyed out after AirDrop rollout
slug: cast-event-results-airdrop-init
services: [home-client, video-client]
tags: [airdrop, casting, deployment, nomad]
status: draft
last_verified:
applies_to:
  video_client: "1.6.6 with VIDEO_DOWNLOAD_ENABLED enabled"
  home_client: "0.3.3 affected; 0.3.5 comparison"
source_incidents:
  - ../../incidents/2026-11-30-cast-event-results-airdrop-init.md
---

## Symptoms

- **Cast Event Results** is grey on Video session pages, even after staff selects a recap TV. Individual **Cast Video** may still work.
- A grey button alone does not establish that a session is a test session. Working individual casts do not establish that the event-casting path works.

## Triage (read-only, in order)

1. Check the session ID and Session API record. The session-type segment is `T<room>` for test or `G<room>` for guest. Use a completed guest session with a booking for the comparison. A test session outside the experience allowlist is expected to have a grey button.
2. Compare the served Video HTML and live Nomad images at an affected store and a working store. Use approved store forwards from the [diagnosis toolkit](../../../docs/diagnose_toolkit.md). Substitute the HTTPS origin and Nomad address printed by the toolkit. An affected pairing is Video 1.6.6 with AirDrop enabled and Home 0.3.3. A working comparison used the same Video build and flag with Home 0.3.5.

   ```bash
   curl -kfsS "<store-https-origin>/video/web/" | rg -o 'window\.(VIDEO_DOWNLOAD_ENABLED|CAST_TEST_EVENT_RESULT_EXP_ID_WHITELIST)="[^"]*"'
   curl -fsS "<nomad-address>/v1/job/home/client" | jq -r '.TaskGroups[]?.Tasks[]?.Config.image // empty'
   curl -fsS "<nomad-address>/v1/job/video/client" | jq -r '.TaskGroups[]?.Tasks[]?.Config.image // empty'
   ```

3. Check the affected Video session response through the same forward. A present event ID and URL confirm results are available. A missing event ID can prevent an event cast from succeeding, while the Video 1.6.6 button's disabled state comes from the session-type check.

   ```bash
   curl -kfsS "<store-https-origin>/video/holodecks/<room>/session/<session-id>" |
     jq '{has_event_id: ((.event_id // "") != ""), has_event_url: ((.event_url // "") != "")}'
   ```

## Likely causes

| Cause | Evidence that confirms | Evidence that rules out |
| --- | --- | --- |
| AirDrop cleanup interrupts session initialization | AirDrop enabled, Home lacks a download manager, and the guest button remains disabled. The local reproduction threw `Cannot read properties of undefined (reading 'purgeDirectories')`. | The manager is registered and the cleanup callback completes, or AirDrop is disabled. |
| Expected test-session restriction | Session ID has a `T` prefix in the session-type segment and the experience is outside the allowlist. | Session ID has a `G` prefix in the session-type segment. |
| Recap TV or cast request failure | An enabled button issues a cast request and the request or TV fails. | A disabled button never reaches the cast request. |

## Remediation (HUMAN executes; agent never runs)

- Confirm the incompatible pairing in live Nomad. Record the current Home and Video image pins and flag before changing a store. Use the approved deployment process to pair Video with a compatible Home build. A Home deployment can interrupt staff workflows. If the change causes a regression, redeploy the recorded Home image and, if needed to avoid restoring the incompatible pairing, obtain approval to disable AirDrop.
- If the Home upgrade must wait, the deployment owner can approve a temporary AirDrop disable. Record the current flag and image pins first. This removes AirDrop at that store. Restore the recorded flag after verifying the Home upgrade or Video fix.

## Validation checklist

- [ ] Machine check: Confirm the live Home and Video images, AirDrop flag, and event ID for a guest session.
- [ ] Store rep: Open a guest session in Home, select a recap TV, and verify that **Cast Event Results** is enabled and the TV plays the result. Repeat at each updated store. Runtime flags and API data alone cannot confirm TV playback.

## Not yet verified

- Production recovery, physical TV playback after a deployment, and the browser console signature on a store device were not checked during the source incident.
