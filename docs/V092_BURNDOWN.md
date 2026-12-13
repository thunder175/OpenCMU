# OpenCMU v0.9.2 development burndown

The source baseline is the accepted v0.9.1c revision `0baaef3`. PR #28
merged as `e3e5b85` with an identical tree and successful Linux and Windows
checks. A detached worktree preserves the original revision. Local baseline
verification passed 331 Python tests, 14 offline Tk scenarios and the Lua
router, rollover and heartbeat/MSG mock.

The December 12, 2026 group flight provided operational evidence on the
FlightFactor 757, Winwing PFP-4, MobiFlight, X-Plane 12 and Hoppie. See the
[acceptance checklist](TELEMETRY_ACCEPTANCE.md) for the evidence and remaining
operator checks.

| Work | Status |
| --- | --- |
| Issue #29 | Shared facility validation and ENO6 logon and transfer fixtures implemented. Live ENO6 acceptance pending. |
| OOOI continuity, events, history and diagnostics | In development |
| MobiFlight verification and repair | Pending installed-version mapping evidence and implementation |
| Configuration accessibility | Pending |
| CPDLC catalog, CDU fidelity, history and navigation | Pending |
| Verified live expansion and advisory handling | Pending source evidence |
| Packaging and performance verification | Pending final build |
