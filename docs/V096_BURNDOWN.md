# v0.9.6 scope review burndown

| Work | Status | Exit evidence |
|---|---|---|
| v0.9.6 Alpha development baseline | Native FMC foundation and opt-in BeyondATC integration on main at `960504e`, plus the reviewed direct-to, CONTACT and assisted HANDOVER corrections | Hosted Linux and Windows checks on the combined tree. Existing checkpoints retained |
| Installation inventory | Source assessment complete, all three installed builds unknown | Per-build manifest and permitted interface references |
| Diagnostic | CLI implemented and bundled. [Operator procedure](NATIVE_FMC_DIAGNOSTIC.md) | Operator review followed by independent capture per build |
| Shared model | [Shared model implemented](NATIVE_ROUTE_DATA_ICD.md), offline tests passed | Review before adding a verified producer |
| Manual defaults and predictions | Await verified individual fields | Both profiles pass manual override, interruption and frozen review tests |
| Local ADS-C and company reporting | Feasibility pending prior rows | Separate local consumer validation and unchanged live packet goldens |
| Physical and peer acceptance | Open | Repeat installed CDU, aircraft, airline and controller checks and collect comparable timing measurements |

### Work Package 1 regression evidence

Baseline eb46cdc passed 394 Python tests. Foundation passed 400, all 16 SoftCDU groups and the Lua router mock. Both 24 × 14 atlases passed (281 Pegasus, 284 747), including all 48 live ATC frames matching baseline. Packet goldens passed. The CLI completed a one-second trial against loopback synthetic HTTP discovery and WebSocket traffic, recording midnight rollover and a missing candidate. Extracted-package CLI help passed.

One compressed-flight pair per duration, using python -m tools.benchmark_oooi --repeats 1. Each used one discovery and one existing 28-field subscription. Application route history writes and external requests were zero. Flight-record writes below include the existing asynchronous flight store.

| Duration | Process CPU s, baseline → WP1 | CDU p95 ms | Flight-record writes | Final record bytes | Native wire bytes |
|---|---:|---:|---:|---:|---:|
| 2.5 h | 12.59 → 13.09 | 0.400 → 0.484 | 3 → 5 | 870 | 849679 |
| 12 h | 58.06 → 58.65 | 0.416 → 0.423 | 5 → 5 | 884 | 4230299 |

These are single-run observations. For the separate diagnostic, 900 synthetic two-field updates used one subscription and 0.028 process CPU seconds, writing 94,284 bytes to one temporary evidence file. This measures parsing and serialization with an in-process source. Installed Web API and physical CDU performance await operator trials.

WP2 read-only MCP installation, pin, Codex registration and offline search/read tests complete. Upstream offline suite passed 29 tests. Reactor discovery and every aircraft-specific observation await DNS and simulator availability. The outstanding history findings now have coverage for a repeated occurrence with a newer sequence, replay after eviction, interruption, stale sparse updates and explicit coherent recovery.

### BeyondATC feasibility study

The [interface assessment](BEYONDATC_ICD.md), [capability matrix](BEYONDATC_CAPABILITIES.md), [implementation plan](BEYONDATC_IMPLEMENTATION_PLAN.md) and [synthetic fixtures](../tests/fixtures/beyondatc/README.md) document an optional follow-on. Adapter development and installed simulator acceptance await separate authorization. Native FMC integration remains the v0.9.6 priority.

Foundation baseline `15228d4` passed 401 Python tests. This study passed 405, including four fixture, envelope and packet checks. All 16 SoftCDU groups, the Lua router mock and the existing CPDLC packet goldens passed. The generated two-profile atlas matched all 565 baseline frames byte for byte. The new assertions cover offline fixture integrity and parsing. Provider behavior, simulator compatibility and hardware remain prospective acceptance work.

The opt-in [BeyondATC implementation and acceptance report](BEYONDATC_IMPLEMENTATION.md) records the separate integration candidate and its installed validation gates.

The BeyondATC direct-to follow-up uses Player.log evidence for a blank-MRN `NE` clearance. The 81-test offline baseline and all 83 targeted tests with the fix passed. Installed acceptance remains open.

The consolidated BeyondATC candidate includes the 17:01 direct-to and 17:19 CONTACT corrections. All 85 targeted tests, the full 420-test Python suite and the Lua router mock passed offline. The captured CONTACT replay verifies an explicit WILCO with MRN 76 and retains the current authority. Installed simulator and physical CDU acceptance remain open.

The updated consolidated candidate adds the observed 19:01 inter-FIR HANDOVER. All 87 targeted tests, the full 422-test Python suite and the Lua router mock passed offline. The replay verifies target logon after confirmed tuning, authority promotion on correlated acceptance, archived source dialogue and a fresh request addressed to the target. Installed acceptance remains open.
