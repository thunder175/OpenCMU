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

| Metric | v0.8.8b |
| --- | ---: |
| Production Python SLOC | 6,604 |
| Hardware adapter and Lua SLOC | 311 |
| Test and fixture SLOC | 6,567 |
| Development and build tool SLOC | 748 |
| Documentation bytes | 184,157 |
| Runtime dependencies | 1 |
| Deployment ZIP bytes | 226,600 |
| SoftCDU startup | 163.1 ms |
| Idle and active CPU | 5.73% / 11.29% |
| Peak process RSS | 49,144 KiB |
| Simulated CPDLC retained heap growth and peak | 5,914.9 / 5,919.3 KiB |
| Shared render and key time | 0.049 / 0.000 ms at reported precision |
| Tk draw | 2.168 ms |
| Python regression wall time | 10.07 s, 237 tests |

Host is Linux 6.18 x86-64 with glibc 2.41 and Python 3.13.5. Timing and ZIP size vary across runs and hosts. The synthetic endurance run drives packet reception directly with no worker or network connection.

## Legacy code and functional coverage

Live Simulation selects the station through the CDU. The controlled-peer, KUSA-trial and read-only manual constructor paths have been retired. The offline lab retains data2 response validation, synthetic peers, packet correlation and controlled fault injection. The old private profile names continue to fall back to local ATC. See the installation guide for migration.

LiveATC and VirtualATC now share ATCLog for message recording and review. VirtualATC owns synthetic commands and disk history. LiveATC owns wire packets, delivery, authority and dialogue state. No airline, weather, hardware or aircraft behavior lives in the shared log.

The Python suite retained the transport cases and moved manual station, KUSA, AOC continuity, ID exhaustion, relay failure, conflict and recovery scenarios to the supported profile. Three tests were dropped from the baseline count. The old KUSA profile constraint is obsolete, handoff and link interruption are covered by the dedicated handoff suite, and the former controlled-peer CDU response workflow duplicates the supported response confirmation and hardware traffic suites. The response-validation fixture remains explicitly offline.
