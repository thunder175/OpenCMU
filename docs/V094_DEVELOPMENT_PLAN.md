# OpenCMU v0.9.4 Alpha — Expanded CPDLC Functionality

Implementation authorized from PR #33 merge 0f46247. The 747, 757 and
767 share this increment. [Candidate status](V094_ASSESSMENT.md) separates
offline coverage from remaining gates. v0.9.5 evaluates ADS-C and oceanic
communications subject to endpoint evidence. Collins remains optional in
v0.9.6 and outside the v1.0 prerequisites. The following assessment records
the starting architecture and intended direction. Use the [burndown](V094_BURNDOWN.md),
[gap matrix](CPDLC_FUNCTIONAL_GAPS.md) and [page concepts](V094_PAGES.md).

## Architecture and debt assessment

No release-blocking runtime defect identified by this targeted review.
Physical acceptance remains open. These are proposed work boundaries.

| Classification | Finding and decision |
|---|---|
| Architectural prerequisite | services/structured_atc.py keys REQUEST_ELEMENTS by family. Multiple altitude intents would collide. Index by stable element ID with existing family defaults. Extend MessageElement with typed field descriptors, required/optional cardinality, units, normalizer, cross-field constraints, explicit RA and correlation policy. Keep its composer as the single wire formatter. |
| Architectural prerequisite | RequestDraft already binds a session and tuple of DraftElement values. Replace ambiguous single strings incrementally with immutable normalized fields. Keep raw edits terminal-local. Bind the reviewed output to authority, session, destination, evidence policy and values. Revalidate before send. Any edit or context change invalidates review. |
| Architectural prerequisite | pages/atc.py distinguishes live and fixture paths. Resolve availability for display, key actions and send from the same service policy. Keep fixture-only feet, multi-fix routes and voice isolated. Deny new IDs and pairs by default. Require exact peer evidence, order, whole-message RA, size and response policy before enabling a combination. |
| Architectural prerequisite | services/live_atc.py tracks pending requests and replies. Keep that path for single requests. Add separate transient obligations for reports keyed by session, authority and triggering MIN. Preserve original text and due condition. Separate standby, refusal, unresolved and final outcomes. Never infer an instruction from an estimate. |
| Maintainability improvement | profiles/registry.py resolves immutable presets once. boeing_747.py slices the first four Pegasus requests. Prefer named shared entries before inserting new families. Audit both the LSK event and actual rendered row. Extend tools/build_page_atlas.py with explicit states, including inactive keys. |
| Maintainability improvement | LiveATC schedules background history saves and shields completion. flight_store.py separately flushes flight data. Keep history read-only on restart. Test slow disk, repeated edits, close during write and bounded retention. Only persist report audit events. Never re-arm from history. |
| Maintainability improvement | interfaces/softcdu.py and mobiflight.py own worker lifetimes in separate runtimes. Exercise cancellation during handoff, disconnect and shutdown. Keep one owner per runtime and verify no extra poller, subscription, writer or heartbeat task from new pages. |
| Maintainability improvement | OOOI recovery and current-record migration belong to the flight service. Exercise legacy records, interrupted telemetry, replay, incomplete legs and context changes without altering OOOI to supply reports. Keep unknown profile fallback, restart staging and concurrent-save protection for any new settings. |
| Future enhancement | Lua bridge leases and physical key routing need independent PFP-4 checks. Keep device input separate from dialogue state. Multiple terminals require arbitration of outstanding confirmations before sharing one engine. |

## Delivery order and evidence gates

1. Freeze DM6/18/22 packets and negative fixtures. Add the typed descriptor seam and test normalization twice for idempotence. Compare both profiles at the transport boundary. Preserve the current single-element live guard.
2. Prototype standalone climb/descent and heading offline first. They need pilot inputs only. Level variants have parser test examples and heading has explicit TopSky class evidence. Resolve IAS units before changing existing behavior. Research offsets and weather next. Keep block, conditional, voice and free text gated. Test a single ordered reason pair in isolation following the [ICD](HOPPIE_ICD.md).
3. Add expectation fixtures only after defining corresponding informational uplinks. Preserve unknown text and the current authority. Test delayed, refused and unrelated replies.
4. Reuse response verification for simple confirmations. Requested reports need a queue, explicit selection, cancellation and manual reconciliation after handoff or restart. No automatic transmission. Test independent obligations and wrong references. Prove the UNABLE plus reason convention separately.
5. Evaluate the shared snapshot below. Unlock peer-specific traffic only after documented grammar, independent offline parsing, coordinated tests with permission and a separate operational decision. Record deployment revisions and sanitized outcomes per element. No automated synthetic VATSIM traffic.

## Position data and authorization

| Source | Permitted candidate inputs and limits |
|---|---|
| Observed | From services/telemetry/model.py and the selected adapter, use only fresh valid latitude, longitude, simulator UTC, pressure altitude, IAS/Mach, ground speed, wind and temperature when supplied. Keep MSL and pressure altitude distinct. |
| Derived | Convert coordinates to the approved precision and pressure feet to hundreds only with confirmed reference, units and rounding. Preserve source, sample time, aircraft context and conversion. UTC seconds alone cannot resolve the date. |
| Manual | Crew may supply and verify reported fix, crossing time, level, next fix, ETA, ensuing point, revision and remarks where the endpoint permits. Label overrides explicitly. |
| Missing | No verified native active route, sequencing, waypoint ETA, forecast or destination estimate. A planning OFP cannot prove actual progress. Omit optional fields only by schema. Block submission on missing mandatory fields or stale context. |

A read-only snapshot can serve company and ATC forms. Recheck freshness
and identity at confirmation. AOC uses airline policy, destination, consent
and its own formatter. ATC uses active authority, CPDLC policy and the
selected dialogue. Never cross-send or infer ADS-C or network surveillance.
No new telemetry subscriptions are justified by this assessment.


## G26–27 disposition

Hold DM48. The reviewed server treats the position report parameter as
broad text, while TopSky 2.2 excludes the class. Neither provides a verified
field schema. A manually entered position without time, provenance and
the applicable route context risks an incomplete report. Require explicit
selection of reported fix and time, next point and estimate, ensuing fix,
and level when required by the eventual peer schema. Test UTC rollover,
invalid coordinates, stale/replayed samples and route changes before any
submission path. Never infer actual sequencing from a planned route.
No ADS-C or automatic position path is included.
