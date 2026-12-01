---
title: Intermittent Silica API and launch failures at UKLONPOS
incident_date: 2026-11-30
incident_time_range: 09:25:00 to 16:25:00
timezone: UTC
store: UKLONPOS
runbook: ../runbooks/docs/sata-io-jetstream-launch-failure.md
---

## Report, impact and scope

London Covent Garden reported intermittent UI stalls over roughly two weeks and an overlap with room launches, PC crashes, player disconnects, lag, and dongle ID loss. Tier 1 reported that the UI recovered and hosts, PostgreSQL allocations, and Synology were reachable when checked. Exact onset and affected gameplay session IDs were unavailable. The first and second store reports were posted around 09:40 and 15:55 UTC.

## Instance details

| Item | Value |
| --- | --- |
| Environment | Production, UKLONPOS |
| Systems | `master-1` SATA `sda` and session gateway, session-server replicas on masters 1 and 2, NATS JetStream |
| Automation | AWX inventory `UKLONPOS-136`, job `52815` targeted `master-2`; Oct 30 disable unit `disable-os-ata-write-cache.service`; Nov 17 replacement `enable-os-write-cache.service` |
| Sources | [Slack escalation](https://sandboxvr.slack.com/archives/C046N4EMYRY/p1796038556861389), [support ticket](https://sandboxvr.freshdesk.com/a/tickets/350656), read-only production Grafana, and temporary read-only SSH |

## Evidence ledger

| ID | Tag | Command/query or evidence source | Result |
| --- | --- | --- | --- |
| E1 | observed | `silica-loki`, Traefik access logs for the session-server origin. Count requests with `Duration > 1000000000` and responses with `DownstreamStatus >= 500` in five-minute windows. | Windows ending 09:40 and 15:50 had 255 and 428 requests over one second and 35 and 70 HTTP 5xx responses. Slow requests reached both replicas. |
| E2 | observed | `silica-mimir`, `node_cpu_seconds_total{mode="iowait"}`, `node_disk_write_time_seconds_total` divided by `node_disk_writes_completed_total`, and `node_disk_written_bytes_total`, using three- to five-minute rates. | `master-1` reached 49% and 45% I/O wait and averaged 164 ms and 105 ms per completed write around the incident peaks. Daily median write latency was 14 ms. Completed write throughput fell below its daily median during both spikes. |
| E3 | observed | `silica-loki`, jobs `infra/nats`, `experience-conductor/commands`, `session/server`, and `infra/postgres/primary-check`. | Around 09:37, NATS snapshots were slow, launch consumers reported `NO quorum`, and launch workers panicked after queue reconnect retries. Around 15:49, session-server logged a database read timeout through `master-1:6432`; primary checks showed `master-2` as PostgreSQL primary. |
| E4 | observed | Read-only SSH `lsblk`, `findmnt`, `df`, `lspci -nnk`, sysfs disk queue attributes, and `systemctl show`. | `master-1` used a 512 GB SATA SSD (firmware 049), AHCI, and write-through. `/silica-infra` resolves to `sda2`, with 415 GiB free at inspection. The Oct 30 disable unit was active and enabled; the enable unit was absent. `master-2` used a different SATA SSD and write-back. Both SATA links reported 6.0 Gbps. |
| E5 | observed | `silica-loki` systemd journal for Oct 30 and Nov 17; `infra-automate-loki` AWX worker events for `enable-write-cache.yml`; Mimir `node_disk_flush_requests_total` and `node_disk_info`. | Oct 30 at 04:27 automation disabled both SATA write caches; flushes stopped on both. On Nov 17 at 10:25, the `master-2` journal shows a successful enable and flushes resumed. AWX worker entries for job 52815 target `master-2`. No re-enable evidence for `master-1` appeared in the retained worker and host logs reviewed. The `master-3` enable unit failed with NVMe `FEATURE_NOT_PER_NS`. |
| E6 | observed | `silica-mimir`, five-minute mean write latency sampled every five minutes Nov 14–20, split at the Nov 17 change with a ten-minute post-change gap. | Median on `master-2` fell from 4.0 ms to 0.8 ms after re-enable; `master-1` stayed near 21 ms. The hosts use different SSD models. |
| E7 | observed | `silica-loki` Nomad OOM events, matched to allocation logs; Mimir memory PSI, available memory, and swap activity. | `master-1`'s session-server container hit its limit at 09:25 and restarted in nine seconds. `video/static-web` hit its limit at 15:55 after the larger API spike. Available host memory was about 10 GiB during both slowdowns, and the peers had higher paging rates. |
| E8 | observed | `session/server` and `experience-conductor/commands` logs for `uklonpos-261130-G3-152555`. | Room 3 gameplay progressed and reached Halted despite a failed health refresh at 15:49. This sample does not tie the reported PC or peripheral issues to the platform stall. |
| E9 | observed | Retained host journal search for SATA resets and I/O errors from Nov 15 through Nov 30; SSH `smartctl -a`, `journalctl -k`, and local history checks. | No matching errors in the retained Grafana journal. The SSH login could not read SMART or the full kernel journal, noninteractive sudo required a password, and no `sysstat` or `atop` history was found. |
| E10 | inferred | E1–E6 | The write-through configuration is the strongest identified contributor to `master-1`'s slow disk completions. It does not identify the workload that triggered each spike or isolate a hardware defect. |
| E11 | not-checked | Original AWX launch parameters, complete per-host recap, and privileged storage diagnostics. | Intentional exclusion, missed targeting, and any independent disk/controller fault remain open. |

## Findings and timeline

- **Oct 30:** Automation turned off SATA write caching on both masters. Both stopped recording flushes.
- **Nov 17:** Automation restored write-back on `master-2`. The `master-3` NVMe attempt failed. `master-1` retained the prior setting.
- **Nov 30:** API failures aligned with high local I/O wait. The morning also had a verified JetStream and launch-consumer failure. The afternoon showed a gateway-routed database timeout and a health refresh failure on a session that progressed.
- **Investigation:** Collected retained telemetry and live read-only checks. No configuration change or recovery test was performed. Temporary SSH tunnels were verified closed.

## Outcome and remaining work

Confirm the Nov 17 AWX launch limits and per-host job outcomes, and obtain approved read-only SMART and full kernel evidence. Correlate any reported gameplay crash or disconnect with the affected session and room. A permanent repair and end-to-end recovery remain unverified.
