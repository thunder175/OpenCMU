# OpenCMU 0.9.4 Alpha candidate assessment

Flight simulation only. The baseline is PR #33 merge 0f46247, preserved
at checkpoint/v0.9.3-alpha. This checkpoint records a reviewed source tree.
All [inherited operator gates](V093_ACCEPTANCE.md) remain open.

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
2. Enter L20 or R5 at offset 1L. Toggle 4R weather to request deviation
   instead. On route use 1R for heading (000–360, reference unspecified)
   or 1L for the existing synthetic route. Inspect all local previews
   with 6R, or return to REQUEST and use 1R. Cancel with 6L.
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
   the other obligation remains untouched. Log off and restart. No old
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

## Reproduction and measurements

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
