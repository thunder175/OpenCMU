# v0.9.8 Alpha burndown

| Work | Status | Evidence / limitation |
| --- | --- | --- |
| Merged v0.9.7 baseline | Complete | `b99085b`; 24 targeted baseline tests passed |
| Existing read-only MCP | Confirmed | Exactly three authorized tools; existing installation reused |
| Installed FF757, FF767, Sparky747 mappings | Gated | Discovery failed through Reactor FQDN and static IP; no installed semantics claimed |
| Aircraft adapters/shared model | Implemented | Exact build/path contracts; coherent samples; no inferred passage |
| Historical events | Implemented, production gated | Explicit sequence/passage/latch evidence; original units; 32 events; no current-value fallback |
| POS RPT | Implemented, production gated | Both Boeing layouts; manual association checks and frozen crew review |
| Leg/continuity isolation | Implemented | Existing lifecycle/subscription; recovery is a baseline; no extra worker/writer |
| v0.9.7 defects | None confirmed | Operator statement; prior direct-to/CONTACT/HANDOVER remain regressions |
| Targeted tests | Passed | 79 focused tests across route, oceanic, acquisition, BeyondATC and profiles; 18 adapter/CDU tests and 8 model/diagnostic tests passed after final review corrections |
| Final comprehensive regression | Passed | Clean source at `051d650` on codex-dev: 451 Python tests, all 16 mocked SoftCDU groups, Lua router/rollover/heartbeat/MSG mock and the read-only MCP transport restriction test. Only this validation record changed afterward |
| Packaging/review policy | One candidate ZIP and one draft PR | Generate from the clean final commit; no merge or release publication |
| Physical/live acceptance | Open | Installed FMC, physical CDU and live BeyondATC need operator trials |
