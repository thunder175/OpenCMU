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

| Work | Status and remaining verification |
| --- | --- |
| Issue #29 | Shared facility validation and ENO6 logon and transfer fixtures pass. Live ENO6 acceptance pending. |
| OOOI continuity and events | Short continuity proof, independent arrival and departure event detection and manual backfill. Simulated clock resets and missing OUT covered. Validate native flight clocks and recovery across an actual FF757/767 run. |
| OOOI history and diagnostics | Version 1 to 2 migration, atomic rollover history, CLI retrieval and bounded journal events implemented. Verify multileg persistence and live dispatch with the operator. |
| MobiFlight | Published 757/767 association schema validated. Explicit repair, byte-preserving backup and rollback pass fixtures. Runtime verification detects missing or different core files. Actual installed Windows acceptance remains pending. |
| Configuration | SoftCDU supports masked Hoppie setup, telemetry switches and sanitized export. SimBrief and airline configuration remain available through shared CONFIG. Physical credential entry and generalized installer remain deferred. |
| CPDLC request catalog and CDU | Existing request forms normalize through one catalog. Shared drafts support multipage review. The live path enforces one supported element. Index labels unavailable groups. Full FCOM comparison depends on access to Revision 9 section 5.45. |
| CPDLC history and navigation | Bounded per-runtime history and read-only reopening tested. RELATED MSG follows an available verified same-session MIN/MRN counterpart. Live operator review pending. |
| Live expansion and advisories | Heading and reason modifiers deferred pending verified downlink parsing and correlation. Unsolicited BELUX-like traffic remains quarantined with sender, visible through diagnostic count. |
| Packaging and performance | Rebuilt candidate ZIP, checksum and searchable atlas. Baseline comparison in the assessment. Final checks and artifact hashes on the draft PR. |

## 0.9.2a follow-up

| Item | State |
| --- | --- |
| Boeing Section 5.45 | Reviewed locally. Functional comparison and deviations recorded. Request hierarchy and four dedicated screens verified offline. |
| Partial flight archives | Preservation, explicit incomplete status and read-only GUI retrieval verified with fixtures. Multileg FF757/767 acceptance pending. |
| Graphical maintenance | Verify, repair and rollback share the CLI backend with stopped-process and backup safeguards. Actual installed Windows verification pending. |
| CPU and history | Compared baseline, checkpoint and refinement. Coalesced history I/O leaves the event loop. Measured differences and limitations are recorded in the assessment. |
| New downlink elements | Aircraft-side source reviewed. Heading and reason modifiers remain unavailable pending controller-side evidence. |
| Review | Candidate remains in draft PR #30 for physical and live operator acceptance. |
