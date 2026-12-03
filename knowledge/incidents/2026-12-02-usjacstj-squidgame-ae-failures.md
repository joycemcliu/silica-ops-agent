---
title: Squid Game ShapeUp timeouts and native After Effects crashes
incident_date: 2026-12-02
incident_time_range: "16:43:00 to 22:31:00"
timezone: America/New_York
store: USJACSTJ
runbook: ../runbooks/docs/ae-mfr-footage-mtime.md
---

## Report, impact and scope

St. Johns Town Center reported Squid Game experience videos taking 10–20 minutes. The diagnosis found frequent `06_ShapeUp` watchdog timeouts and a recurring native After Effects crash on `r1-video`. The two failure signatures have overlapping frame progress in some attempts. Their causal relationship remains open.

| Item | Value |
| --- | --- |
| Issue | [Slow Rendering](https://sandboxvr.slack.com/archives/C046N4EMYRY/p1796260624777079) |
| Production renderer | `video-dge/renderer` on `r1-video` through `r4-video` |
| Project | Squid Game `3.4.0`, `06_ShapeUp.aepx.tmpl`, composition `ShapeUp` |
| Crash test | `usjacstj-261202-T4-163436`, request `a4d56840-9d1f-4c6d-b3c8-78fd6b660e28` |
| Timeout comparison | `usjacstj-261202-T3-173610` and `hkcwbmid-261201-G3-181947` |

## Evidence ledger

Read-only checks used production Loki, repository inspection, Windows and Adobe crash reports, and temporary store forwards. The operator performed the reboot and rerender.

| ID | Tag | Command, query or evidence source | Result |
| --- | --- | --- | --- |
| E1 | observed | Loki `{cluster="USJACSTJ",job="video-dge/renderer"}` filtered by the reported session IDs, `AE log timeout reached`, and terminal render messages. Video server dependency, publish and upload logs were correlated by item. | Eight timeouts across four workers in the initial incident window. Trailer render itself typically took about two minutes. One trailer waited about 5m32s for `06_ShapeUp`, and cloud uploads finished 2–6 seconds after the file transfer for the five supplied unique sessions. |
| E2 | observed | `Get-WinEvent` on `r1-video`, Application events 1000 and 1001, and Adobe text crash reports. | Dec 2 17:15:25 EST, `AfterFX.com` `22.2.0.120` faulted in `PIN.dll` at offset `0x719dd` with `0xc0000005`. The stack included footage render-GUID and Dynamic Link frames. |
| E3 | observed | `Get-WinEvent` Application events 1000, 1001 and 1002 and Adobe crash report inventory on `r2-video`, `r3-video`, and `r4-video` over the incident window. | No matching Windows or Adobe crash record was found on those workers in the checked window. All three recorded render watchdog timeouts in Loki. |
| E4 | observed | Loki terminal `06_ShapeUp` attempt counts and exact trace joins to watchdog logs for both stores. The common seven-day range ended Dec 3 at 04:00 UTC. The comparison was run before the manual diagnostic rerender. | USJACSTJ 17 timeouts in 62 attempts, HKCWBMID 6 in 31. All six HKCWBMID timeouts stopped at native frames 186–190, overlapping two USJACSTJ `r3-video` stalls. Recorded watchdog intervals were 320s and 120s, respectively. Attempts include retries. |
| E5 | observed | Read deployed `06_ShapeUp.aepx.tmpl` on `r1-video`, decoded AEPX layer timing and compared 222-byte `Pin.sspc` records with `Get-Item` file timestamps. | The winner overlay begins at 7.681s. The initial crash reached `00:00:07:13` at roughly 25 fps, while gameplay and webcam layers remained active. All 19 checked template references had embedded timestamps differing from the same-name deployed files. The template contained no `AEFootageMTime` calls. The original generated project could not be read at the local cache or tested share path. |
| E6 | observed | `Win32_OperatingSystem.LastBootUpTime`, renderer startup logs, Windows Application event 1000 and post-reboot Adobe crash reports. | Boot at 21:53:10 EST, renderer subscribed at 21:53:38. The operator-triggered test hit a native `PIN.dll` failure at 22:17:26 in `AfterFX.com` `22.2.0.120` with code `0xc0000005` and offset `0x71a0e`. Adobe reports again showed footage render-GUID frames. |
| E7 | observed | `Get-FileHash -Algorithm SHA256` on `r1-video` and `r2-video`. Historical Windows Application event 1000 timestamps joined to renderer failures. | `PIN.dll`, `AfterFX.com`, `AfterFXLib.dll`, `BEE.dll` and `aerender.exe` matched on both workers. Seven `PIN.dll` events on `r1-video` correlated to Squid Game render failures in `03_EvenOrOdd`, `05_Pendulum` or `06_ShapeUp`. |
| E8 | observed | Final Loki query for the manual rerender request and its retries. | `r1-video` reported two `0xc0000005` exits. The first has the native module confirmation in E6. `r3-video` and `r4-video` recorded watchdog timeouts on separate attempts. `r2-video` ultimately rendered the clip in 17.88s. |
| E9 | observed | Deployment module settings, renderer release tags, and prior staging incident. | Store configuration references Video-DGE `0.4.6`. The opt-in `AEFootageMTime` helper is present in the `0.4.7` source tag. A timestamp-only change resolved a similar failure in six trials on a different project, as documented in the [prior incident](2026-11-09-staging-ae-mfr-footage-mtime.md). |
| E10 | inferred | E2, E5–E7 and E9. | A footage metadata refresh under Multi-Frame Rendering is a candidate trigger for the native memory fault. Binary hashes and the retry result weaken the hypothesis of a damaged installation file. |
| E11 | not-checked | Controlled runs and media validation. | No same-project MFR on/off or timestamp-only experiment ran for this incident. The timeout link to the native fault, exact triggering asset, and output playback remain unverified. |

## Actions and recovery timeline

| Time EST | Action or observation | Result |
| --- | --- | --- |
| 17:15 | Initial native `PIN.dll` crash on `r1-video` | The clip later succeeded on `r2-video`. |
| 21:53 | Operator rebooted `r1-video` | Worker rejoined the video queue. |
| 22:16–22:31 | Operator queued a targeted rerender of `06_ShapeUp` | Native access violations recurred after reboot. The request eventually completed on `r2-video` after two watchdog timeouts on other workers. |
| Phase B | Closed session-owned WinRM and store forwards | Process readback found no remaining session-owned USJACSTJ forwards. |

## Outcome and remaining work

- Recover `06_ShapeUp-06_ShapeUp_1796267830.aepx` and its exact linked footage with original timestamps. Renderer logs report uploading that generated project to the session's `raw` folder.
- For the native crash, run isolated same-project tests with Multi-Frame Rendering on and off. If the controls reproduce the failure, test a timestamp-only variant with Multi-Frame Rendering on. Validate frame count, decoding and playback.
- For the recurring watchdog timeout, obtain generated projects and linked footage from the two timed-out comparison sessions. Preserve files and timestamps for a cross-store comparison.
- One render request recovered through retry. Fleet-wide recovery and any permanent fix remain open.
