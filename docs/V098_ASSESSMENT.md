# v0.9.8 Alpha development assessment

Baseline: merged v0.9.7 `b99085b` (PR #39). One development branch:
`codex/v098-native-fmc-alpha`. This is a review candidate. Installed-aircraft
acceptance and release publication remain outstanding.

## Implementation

`aircraft/native_fmc.py` implements separate FF757, FF767 and Sparky747
adapter types, in that priority order, feeding the existing route model.
A reviewed installation contract supplies exact aircraft path, live build
identity, scalar dataref names/types/units, per-field evidence, measured
freshness limit and coherent-packet evidence. The production contract
registry is deliberately empty. No setting promotes catalogue hits to
verified mappings.

The existing telemetry worker discovers approved refs and adds them to its
existing subscription. No additional poller, worker, writer, simulator
command or telemetry authorization is introduced. Route traffic cannot
refresh general telemetry health. CDU profile selection does not identify
the aircraft or select an adapter.

| Field | Conditions for use |
| --- | --- |
| Active, previous and following | Typed waypoints, coherent executed revision, exact installation and fresh source observations |
| Active/destination ETA | Aircraft prediction with matching target. UTC seconds of day retain unknown date |
| Sequencing | Explicit monotonic sequence and verified cause. Active-name changes alone never prove passage |
| Passage UTC | Independently evidenced observed crossing. Initial connection, recovery, EXEC changes and skipped/reset sequences establish baselines only |
| Historical altitude | Source-latched passage observation with explicit pressure/MSL reference. Only pressure altitude supplies Pegasus LAST ALT |
| Historical fuel | Passage-aligned observation, original kg/lb unit and verified calculated/totalizer definition. Retained in history; the existing report has no fuel entry |

One current snapshot and the last 32 events remain ephemeral. Previous
waypoint and its occurrence now belong to the immutable snapshot. History
rejects duplicate/replayed occurrences, stale event ingestion and foreign
owners/revisions. Reload, generation/aircraft change, leg replacement and
leg end clear the binding. Pause/replay, disconnect, invalid/incoherent
packets and stale sources inhibit defaults and require a new coherent
active baseline. No cached value receives a fresh sampling timestamp.

The existing Local ATC POS RPT workflow consumes verified fields in both
Boeing presentations. Original observations retain source, unit,
timestamps, field evidence and prediction status through display formatting
and frozen review. Manual entry wins. Replacing LAST suppresses the old
point's native ATA and LAST ALT; replacing TO suppresses its old ETA unless
the crew enters those fields too. Review checks health, source freshness,
route targets/revision/occurrences, continuity and leg. Recovery cannot
re-arm an interrupted review. The 747 current-altitude convention remains.

Current fuel/altitude, proximity, SimBrief estimates, previous ETA text and
CDU string changes never substitute for history. Direct-to/manual/gap
events carry no crossing time or historical quantities. This increment
adds no live POS RPT or ADS-C wire formats. Hoppie and BeyondATC transport,
pacing, authority handling and native FMC coexistence retain their existing
boundaries.

## Installed evidence and acceptance

On 2026-12-21, `codex mcp list` on codex-dev confirmed the enabled existing
`xplane-datarefs` stdio registration. The existing launcher was reused
without installation or configuration changes. MCP listed exactly
`search_datarefs`, `read_dataref` and `read_datarefs`. Searching
`zulu_time_sec` failed with connection errors through both Reactor's
configured FQDN and the operator-provided static IP on port 8086. This
establishes unreachability from codex-dev during this attempt, not a
listener, simulator power or network diagnosis.

| Priority | Aircraft | Route fields and sequencing | Historical passage/altitude/fuel |
| --- | --- | --- | --- |
| 1 | FlightFactor 757 | Installed discovery and build validation unavailable; gated | Gated |
| 2 | FlightFactor 767 | Independently unverified; gated | Gated |
| 3 | Sparky 747 | Source-derived ND candidates remain unverified; gated | Gated, including copied ETA/ATA |

No aircraft dataref was added to the verified registry. Test `fixture/`
refs do not describe installed aircraft. Use the existing
[diagnostic worksheet](NATIVE_FMC_DIAGNOSTIC.md) and per-aircraft manifests
to capture independent evidence. Validate each exact build, invalid
sentinel, field unit/cadence, coherence and historical latching before
adding a contract. If independent reads cannot establish coherent samples,
keep the affected capability gated. Do not join them by assumption.

The operator confirmed no new v0.9.7 operational defects. Earlier
direct-to, CONTACT and HANDOVER corrections remain existing regressions.
Installed FMC, physical CDU and live BeyondATC acceptance remain pending.
No live messages or simulator writes occurred during this increment.

## Verification

The exact merged baseline passed 24 targeted route/oceanic tests. Synthetic
contracts test all three adapters, passage and non-passage causes, midnight,
historical quantities, repeated fixes and retention, stale/sparse data,
MOD/EXEC and recovery, build mismatch, reload/leg isolation, associated
manual overrides, frozen review, the existing subscription and both CDU
layouts. The final clean-source run passed 451 Python tests, all 16 mocked
SoftCDU groups, the Lua router mock and the read-only MCP restriction test.
The [burndown](V098_BURNDOWN.md) records the tested source commit. No source
code changed after that run.

No feasibility study or performance benchmark was repeated. Offline tests
establish behavior under synthetic contracts, not installed FMC fidelity.
One deployment ZIP follows the final comprehensive regression. Merge and
release publication require separate authorization.
