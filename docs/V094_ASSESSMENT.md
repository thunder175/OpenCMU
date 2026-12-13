# OpenCMU 0.9.4a Alpha candidate assessment

Flight simulation only. The baseline is PR #33 merge 0f46247, preserved
at checkpoint/v0.9.3-alpha. This checkpoint records a reviewed source tree.
All [inherited operator gates](V093_ACCEPTANCE.md) remain open.

## Independent review corrections

The original candidate remains at checkpoint/v0.9.4-alpha (40aa7aa).
Both primary Boeing presentations share the following boundaries. A
capability also requires the appropriate active session, link and state.

| Service | Structured request verification | Other evidence |
|---|---|---|
| Local ATC with structured requests | Four expanded forms at 6R, Pegasus voice at 5R | Synthetic queries and requested reports only |
| Mock ATC | Legacy local drafts at 5R | Simulated server handles its existing text exchanges only |
| Protocol Lab | Legacy local drafts at 5R | Protocol packets and dialogues only on existing lab paths |
| Response Validation | No structured request menu | Controlled peer dialogue tests |
| Live Simulation | Existing DM6, DM18 and DM22 at 5R | Existing link, review, correlation and authority guards |

Each shown SEND still requires review and 5R confirmation. Offline local
records do not prove remote handling. See [IAS results](CPDLC_INTEROPERABILITY.md#ias-compatibility-matrix-for-094a).
No alternate wire formats, station guessing or automatic retries.

## Offline operator walkthrough

Start SoftCDU Development Lab with Local ATC and a synthetic flight.
Select MENU → ATC, set DEMO at 1L and a test flight at 2L on LOGON,
start with 1R and return to INDEX with 6L. Repeat after changing the
presentation and restarting. No Hoppie account or simulator is needed.

1. INDEX 2L → REQUEST. NEXT/PREV cycle empty altitude, speed, offset
   and route forms. Erase a populated entry before cycling. To erase
   a draft use 6L then 5L. On altitude select 2L climb, 3L descent or
   1R cruise climb. Press again to deselect. Transfer FL380 at 1L.
   Only explicit climb offers 4R weather as a second element.
2. Enter L20 or R5 at offset 1L. Confirm 1–99 NM with explicit L or R. Reject zero, 100 and missing direction. Toggle 4R weather to request deviation
   instead. On route use 1R for heading (000–360, reference unspecified)
   or 1L for the existing synthetic route. Inspect all local previews
   with 6R on the four entry pages. Check that 5R does nothing there. Alternatively return to REQUEST and use 1R. Cancel with 6L.
   SEND at 5R records only a local message. Inspect the downlink in LOG
   and simulate acceptance or rejection. Verify no repeated submission.
3. INDEX 2R → EXPECT. Enter cruise climb target at 1L or speed at 4L,
   or select higher, lower or back on route at 2R–4R. Erase at 5L.
   Verify at 6R. In LOG simulate estimate or refusal. The ten-minute
   response is fixed synthetic information and grants no clearance.
4. INDEX 3L → TEST CASES. Inject present altitude at 4L or speed at
   5L. Use INDEX 4R → REPORT and select the outstanding prompt. Enter
   the manually chosen value at 1L, inspect the source ID and verify
   with 6R. Cancel to retain the obligation or confirm at 5R. Confirm
   the other obligation remains untouched. Read the source, return to INDEX and check the due count above REPORT even with no unread messages. Log off and restart. No old
   report should be armed. The local service allows one of each type.

## Acceptance still required

Record platform, application checksum, aircraft and plugin builds,
firmware and sanitized results. Repeat local keys, scratchpad, alerts,
return paths and restart on captain PFP-4 with FlightFactor 757/767.
Check native FMC coexistence, Windows maintenance and rollback, OOOI
interruption and successive legs, history and authorized airline receipt.
The 747 profile is presentation only. Verify live alphanumeric logon,
staffed KUSA, handoff and existing single-request outcomes independently
with consenting simulation peers. Keep new elements local. Obtain peer
builds, rejection and correlation traces before proposing any live change.
See [peer evidence](CPDLC_INTEROPERABILITY.md) and [burndown](V094_BURNDOWN.md).

## Corrective verification on 2026-12-13

Baseline discovery at 40aa7aa passed 366 tests. On the corrected tree
377 Python tests, 16 SoftCDU groups and the Lua routing and watchdog mock
passed locally. This includes legacy packet goldens, link loss, stale
drafts, session isolation, handoff, OOOI and configuration tests.
The first comparison script compared tuples with JSON lists. After
normalizing container types, all 24 LiveATC live-sim atlas states per
profile matched checkpoint/v0.9.3-alpha cell for cell, including text,
color and size. Match capture order and system/screen/state within each
profile, filtering ATC captures by the active service's live_sim flag.

All 267 Pegasus and 270 747 frames passed the 24×14 layout audit.
Relative to 0.9.3, four CONFIG states per profile show the version change
(ABOUT and three DIAGNOSTICS states). Six existing fixture states changed
(INDEX, REQUEST, ALTITUDE, SPEED, ROUTE and TEST SCENARIOS). Each profile
adds 45 states and drops none. The live review now binds drafts to peer,
flight, link epoch and connection generation and suppresses SEND for
invalidated drafts. No expanded live controls or wire formats changed.
Physical and staffed verification remains outstanding. The following
measurements are inherited. No benchmark rerun for these control and
validation changes.

## Historical 0.9.4 reproduction and measurements

Local Linux x86-64, CPython 3.13.5, Xvfb, websockets 16.0 and Lua 5.4.
Follow [development instructions](DEVELOPMENT.md) with an isolated home
and loopback sockets available. No active network peer was used.

| Check | 0f46247 | 0.9.4 candidate |
|---|---:|---:|
| Python unittest discovery | 354 passed | 366 passed |
| SoftCDU scenario groups | 16 passed | 16 passed, including expanded Local ATC steps |
| Lua router, rollover and heartbeat/MSG | Pass | Pass |
| Pegasus / 747 atlas states | 222 / 225 | 258 / 261, zero audited overlaps or clipping |

An initial benchmark without Xvfb failed at Tk startup. Successful runs
used `xvfb-run -a python tools/benchmark_offline.py` and two additional
invocations of its measure function per tree in baseline, candidate,
candidate, baseline order. Each process used 3-second phases and 10,000
synthetic messages. The earlier atlas test exposed a row 11 overlap with
the offline indicator. The corrected layout passed both profile audits.

| Range across three runs | Baseline | Candidate |
|---|---:|---:|
| Logical render mean per run, ms | 0.197–0.216 | 0.207–0.226 |
| Tk draw mean per run, ms | 0.202–0.237 | 0.199–0.222 |
| Idle CPU, % | 9.51–9.58 | 9.47–9.70 |
| Active CPU, % | 10.93–11.14 | 10.82–10.89 |
| Tracked heap growth, KiB | 2068.1–2078.2 | 2061.3–2070.9 |

These short synthetic samples measure generic desktop work. Rendering
ranges overlap. They cannot establish individual page latency, simulator
performance or hardware compatibility. Earlier compressed telemetry results
remain [historical evidence](V093_ASSESSMENT.md). No changes to sampling,
persistence scheduling or polling were needed. See the candidate PR for
hosted checks and the exact build revision.

## Development baseline accepted on 2026-12-13

[PR #34](https://github.com/thunder175/OpenCMU/pull/34) had four successful
hosted checks at c7ade4cacdbea7ead27994685e6142ef0d0f5416. Discovery passed
377 tests again before merge. Main and checkpoint/v0.9.4a-alpha were verified
at 39b6579fa697cacb48e666d3ac15411e4f1a0a9f with the same Git tree as the
reviewed candidate, 241562ba8373f6a7a0b1b6acbb8af765be63305c.
[Main CI passed](https://github.com/thunder175/OpenCMU/actions/runs/49169154170).
Earlier checkpoints remain unchanged. Application version stays 0.9.4a.
No release or operational sign-off. All acceptance work above remains open.
