# v0.8.9 architecture and performance assessment

The baseline is the merged v0.8.8b release at `0a9ca7b` (PR #25). FlightFactor 757/767, the MobiFlight captain CDU and the Winwing PFP-4 define the supported integrated installation. SoftCDU exercises the same session, communications services and page definitions with a standalone input and display adapter.

## Boundaries

| Area | Responsibility |
| --- | --- |
| Core session | Compose ACARS transport, services and shared CDU state |
| ACARS, AOC and ATC services | Own transport state, airline workflows and dialogue state respectively |
| ATC service contract | Supply state and actions to CDU pages. Share message bookkeeping with offline implementations where appropriate |
| CDU pages | Own presentation, page navigation and confirmation. Consult service eligibility before offering or executing an action |
| MobiFlight and Lua | Own device input, publication, heartbeat, routing and native FMC coexistence |
| SoftCDU | Own standalone lifecycle, keyboard and Tk rendering |
| Airline configuration | Own profile validation and private settings |
| Development Lab | Own offline peer simulators, scenarios and protocol fixtures |

Candidates for removal include fixed controlled-peer and KUSA trial paths and the superseded read-only profile. Preserve their protocol evidence and carry over still-relevant regression cases to the supported live profile with a fake transport. Untangle LiveATC from the synthetic VirtualATC lifecycle. Keep existing private setting decoding and the offline response-validation allowlist. Review conditional recovery and busy-state prompts against the shared key path.

The transport worker, hardware heartbeat and aircraft-specific Lua handoff are timing-sensitive boundaries. Review redraw deduplication and ATC history retention first. Preserve correlation and replay protections independently of operator log retention.

## Offline baseline

Run `tools/benchmark_offline.py` under Xvfb for reproducible Linux Tk measurements. The tool measures three-second idle and active CPU windows, with about 20 scratchpad updates per second in the active window. It times startup to the initial Tk update, mean shared render/key and Tk draw time, process peak RSS, a separate 10,000-message synthetic CPDLC run under tracemalloc, and a fresh regression subprocess. It counts tracked source lines excluding blank and comment-only lines and builds the deployment ZIP. The benchmark itself is included in tool SLOC. These are cloud host measurements. Physical CDU latency and live simulation-network performance require separate acceptance.

| Metric | v0.8.8b | v0.8.9 |
| --- | ---: | ---: |
| Production Python SLOC | 6,604 | 6,757 |
| Hardware adapter and Lua SLOC | 311 | 311 |
| Test and fixture SLOC | 6,567 | 6,716 |
| Development and build tool SLOC | 748 | 757 |
| Documentation bytes | 187,603 | 196,641 |
| Runtime dependencies | 1 | 1 |
| Deployment ZIP bytes | 226,600 | 233,727 |
| SoftCDU startup | 199.6 ms | 183.7 ms |
| Idle CPU | 7.58% | 6.83% |
| Active CPU | 11.51% | 7.29% |
| Peak process RSS | 49,180 KiB | 40,868 KiB |
| Simulated CPDLC retained heap growth | 5,918.6 KiB | 1,967.5 KiB |
| Simulated CPDLC peak heap | 5,923.0 KiB | 1,986.4 KiB |
| Shared render | 0.053 ms | 0.054 ms |
| Shared key processing | 0.000380 ms | 0.000333 ms |
| Tk draw | 2.148 ms | 0.077 ms |
| Python regression wall time | 10.37 s, 237 tests | 10.19 s, 240 tests |

Host is Linux 6.18 x86-64 with glibc 2.41 and Python 3.13.5. The before column uses a fresh run from the pushed assessment checkpoint with the same key timing precision as the after column. Size measurements were taken before adding the final results to this report. CPU and startup reflect single short runs and are sensitive to host load. Tk draw measures repeated frames. The active CPU window exercises key-driven changes. The separate endurance run drives packet reception directly with no worker or network connection.

From the repository root on headless Linux, run `xvfb-run -a python tools/benchmark_offline.py`. Use `--root` to compare the same benchmark against a detached checkout of the assessment checkpoint `8aea5eb`.

## Legacy code and functional coverage

Live Simulation selects the station through the CDU. The controlled-peer, KUSA-trial and read-only manual constructor paths have been retired. The offline lab retains data2 response validation, synthetic peers, packet correlation and controlled fault injection. The old private profile names continue to fall back to local ATC. See the installation guide for migration.

LiveATC and VirtualATC now share ATCLog for message recording and review. VirtualATC owns synthetic commands and disk history. LiveATC owns wire packets, delivery, authority and dialogue state. No airline, weather, hardware or aircraft behavior lives in the shared log.

The Python suite retained the transport cases and moved manual station, KUSA, AOC continuity, ID exhaustion, relay failure, conflict and recovery scenarios to the supported profile. Three tests were dropped from the baseline count. The old KUSA profile constraint is obsolete, handoff and link interruption are covered by the dedicated handoff suite, and the former controlled-peer CDU response workflow duplicates the supported response confirmation and hardware traffic suites. The response-validation fixture remains explicitly offline.


## Efficiency decisions and open verification

- The active Tk benchmark supported incremental cell updates. When the logical frame is unchanged, SoftCDU skips parsing and canvas writes. On a changed frame it updates, creates or hides only affected cell items. Shared page rendering and the MSG check still run so message-review and annunciation behavior continues as before.
- Live log retention removes old reviewed and resolved entries in batches. Unread entries remain available across station changes. The replay ledger retains compact fingerprints through the operating session, and current request and answer correlation remains available after log pruning. Capacity limits require reconciliation rather than silently forgetting previously seen entries. The 10,000-message workload measured about 67% less retained heap.
- Existing hardware publication and heartbeat, ACARS pacing and backoff, and configuration-read behavior stay in their current boundaries. The benchmark did not establish a need to change their timing. The larger endurance and configuration I/O review belongs to v0.9.5.
- Offline verification includes Python regressions, Tk workflows with synthetic messages and a Lua mock for routing, heartbeat and MSG. Independent live handoff and physical captain acceptance remain open. The earlier KUSA hub logon and service-status observation is partial acceptance. The unavailable FCOM sections and BlueBird guide remain follow-up references. [Page fidelity](PAGE_FIDELITY.md) · [Independent acceptance](INSTALL.md#v088a-independent-cpdlc-acceptance)

## Final refinement against e803d48

The baseline is the previously reviewed v0.8.9 draft at `e803d48`. Both columns use the existing offline benchmark from clean checkouts on the same Linux x86-64 Cloud computer with Python 3.13.5 and Xvfb. That benchmark exercises the offline CDU and the 10,000-uplink retention fixture with journaling disabled. The separately paired results below measure the incremental cost of journaling.

| Metric | e803d48 | Final refinement |
| --- | ---: | ---: |
| Production Python SLOC | 6,757 | 7,179 (+422) |
| Hardware entry point and Lua SLOC | 311 | 311 |
| Test and fixture SLOC | 6,716 | 7,064 |
| Development and build tool SLOC | 757 | 957 |
| Runtime dependencies | 1 | 1 |
| Deployment ZIP, before adding final measurement text | 234,713 bytes | 244,198 bytes |
| SoftCDU startup | 182.8 ms | 162.6 ms |
| Idle CPU | 6.77% | 5.47% |
| Active CPU | 7.51% | 5.98% |
| Peak RSS | 40,976 KiB | 40,920 KiB |
| Retained CPDLC heap after 10,000 uplinks | 1,968.5 KiB | 1,969.2 KiB |
| Repeated Tk draw | 0.054 ms | 0.053 ms |
| Shared CDU render | 0.053 ms | 0.053 ms |
| Shared CDU key processing | 0.000305 ms | 0.000296 ms |
| Python regression elapsed time | 10.26 s, 240 tests | 11.96 s, 253 tests |

### Enabled and disabled journal workloads

Run `xvfb-run -a python -m tools.benchmark_journal` and repeat with `--disabled`. Each result below is the median of three runs per condition. Tk measures three-second idle and active windows. The active workload applies 20 keys and four synthetic communications events per second, well above the observed cruise event rate. An independent captain mock times key processing and publication to a local WebSocket stand-in, exercising both shared ACARS and the native display. Short and long flights use the real Link worker and LiveATC over a synthetic exchange with compressed time.

| Metric | Journal disabled | Journal enabled |
| --- | ---: | ---: |
| Live-mode SoftCDU startup | 133.9 ms | 154.3 ms |
| Idle CPU | 6.19% | 6.75% |
| Active CPU | 5.02% | 6.87% |
| Repeated Tk draw | 0.047 ms | 0.050 ms |
| Shared CDU render | 0.049 ms | 0.048 ms |
| Shared CDU key processing | 0.000291 ms | 0.000298 ms |
| Mock captain publication median / p95 | 0.0688 / 0.1520 ms | 0.0830 / 0.1874 ms |
| Peak process RSS | 38,780 KiB | 39,816 KiB |
| Long-haul retained / peak Python heap | 76.4 / 116.5 KiB | 91.2 / 422.8 KiB |
| Compressed long-haul wall time | 942.8 ms | 970.0 ms |

| Scenario | Polls | Journal events | Current / previous bytes | Peak pending bytes | Dropped |
| --- | ---: | ---: | ---: | ---: | ---: |
| 150 min, two facilities | 152 | 54 | 11,369 / 0 | 11,369 | 0 |
| 720 min, eight facilities after the short run | 728 | 230 | 50,208 / 11,369 | 14,122 | 0 |

The 256-event synthetic burst wrote 548,562 bytes at a median 17.27 MiB/s to the local OS write cache with 34,388 peak pending bytes. Cap tests saturated a 1 MiB previous file and stopped the current file short of 1 MiB without crossing the limit. A blocked write exercised the 64 KiB pending cap and bounded shutdown. Rotation denial, simulated disk full and an unavailable directory left operational communications and mocked display functions available. The journal adds one event-driven writer and uses the existing diagnostics interface for status. [Limits, lifecycle and privacy](COMMS_JOURNAL.md)

An additional ten-second CPU pair used the same event rate. It measured 4.28% active CPU with the journal disabled and 4.60% with it enabled. Shared render was 0.051 ms in both runs. These short windows and startup figures vary with desktop and runner scheduling. The focused measurements show a small increase in mock captain median latency and process memory. They do not establish real simulator or physical CDU performance.

Long-duration replay capacity, sustained storage stalls and final retention decisions remain for v0.9.5. Windows OS locking and physical MobiFlight behavior still require acceptance on the reference installation. The Boeing 767 FCOM Revision 9 sections and BlueBird guide remain unavailable for direct review. Independent live service and staffed KUSA exchanges are pending. [Reference and fidelity notes](PAGE_FIDELITY.md)
