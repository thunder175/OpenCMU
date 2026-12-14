# OpenCMU 0.9.5a Alpha candidate assessment

Simulation only. [0.9.4a checkpoint](V094_ASSESSMENT.md) at 39b6579.
Both Boeing profiles share a [manual position exercise](V095_PAGES.md)
and [periodic simulation](ADSC_INTEROPERABILITY.md) on Local ATC.
Neither operation addresses a network peer. No new live permission,
native route loading, company send, emergency or clearance action.

See the [burndown](V095_BURNDOWN.md), [gaps](OCEANIC_FUNCTIONAL_GAPS.md),
[native matrix](NATIVE_FMC_DATA.md) and [clearance study](OCEANIC_CLEARANCE.md).

## Independent review corrections

The original 0.9.5 candidate remains at checkpoint/v0.9.5-alpha
(80f9c66). The corrections retain one communications service, the
existing scheduler and the live catalog. [Timing and provenance](POSITION_DATA_REQUIREMENTS.md#review-timing)
and [display deviations](PAGE_FIDELITY.md#095a-position-entry-and-review)
describe the offline limits.

- Reproduce the [CDU walkthrough](V095_PAGES.md) on each profile.
  Accept a contract, start a review and end the leg by IN or incomplete
  closure. Confirm no active contract, deadline or RECORD action remains.
  Repeat with the same callsign on another leg. Restart without restoring
  a contract and exercise standalone DEMO without a flight record.
- Check the countdown with healthy changing speed, then interrupt telemetry
  and restore it. Require new verification. Check expiry at 90 seconds,
  manual overrides, cancel, session loss and aircraft context changes.
  Verify geographic extremes and malformed entries. Confirm LAST FUEL
  INOP even with current fuel present. Inspect the manual history entry.
- Local discovery passed 387 tests at the checkpoint and 394 after correction,
  including OOOI, flight history and isolation tests. All 16 SoftCDU groups
  under Xvfb and the Lua 5.4 router mock passed. The same four live packet
  goldens passed on both revisions. Live direct-to validation is unchanged.
- Audited 281 Pegasus and 284 747 frames at 24 × 14 including the delayed
  review and geographic entry and review. All 24 live ATC frames per
  profile matched the checkpoint cell for cell. No previous state removed.

### Compressed flights

One run per revision of `python -m tools.benchmark_oooi --repeats 1`
with the two revisions running concurrently. One 28-field subscription,
one discovery and zero external requests per flight. Wire and record
counts match across revisions. Times below are checkpoint → correction.

| Hours | Frames | Wire bytes | Record writes / bytes | CPU seconds | CDU p95 ms |
|---|---:|---:|---:|---:|---:|
| 2.5 | 9,001 | 849,679 | 6 / 870 | 14.61 → 13.23 | 0.583 → 0.544 |
| 12 | 43,201 | 4,230,299 | 5 / 884 | 64.64 → 63.80 | 0.415 → 0.512 |

The 12-hour p95 increased by about 0.10 ms in this pair. These runs
cannot establish hardware timing or a trend. With concurrent benchmarks
the corrected active periodic passes took 5.346 and 5.391 CPU seconds.
Repeating `python -m tools.benchmark_oceanic` sequentially produced
4.648 and 4.505 seconds at checkpoint and 4.504 and 4.577 after correction.
Each active hour produced 360 samples, inactive hours zero. All passes
used one 28-field subscription and made zero periodic ATC history writes.
Peak traced memory in the active passes was at most 44.7 KiB.
See the draft PR for the packaged checksum and hosted checks. The
[remaining acceptance work](#acceptance-remaining) applies to 0.9.5a.

## Archived 0.9.5 offline verification

Use the isolated environment and [commands](DEVELOPMENT.md). Baseline
discovery passed 377 tests. Candidate discovery passed 387. Both runs
covered existing authentication-free synthetic links, session and handoff
isolation, request correlation, delivery, configuration, OOOI, flight
history and AOC behavior. No staffed or installed flight was run.

- Run the two test modules tests.test_oceanic and tests.test_oceanic_cdu.
  Check telemetry quality, midnight syntax, overrides, crossing versus
  current altitude, frozen review, missing and invalid values, lost authority,
  restart, pause, expiry, scheduling and cancellation. The exchange fixture
  fails on external traffic. Local manual history is informational.
- Run tests.test_cpdlc_catalog.CatalogTests.test_golden_packets on both
  trees. The four DM6, DM18 IAS and Mach, and DM22 vectors match. Retain
  250K. The unverified 250KT alternative remains a peer-test candidate.
- Both profiles passed the 24 × 14 audit. Pegasus grew from 267 to 278
  frames and 747 from 270 to 281. Group atlas captures by profile,
  system, screen and state, preserving capture order for repeated keys.
  No old state disappeared. Compare captures from ATC with live_sim set.
  All 24 per profile matched in text, size and color. Four CONFIG version
  displays and three existing local index/status captures changed per
  profile. Each adds eleven local states. D11 now guards both offset
  rendering and LSK handling after capability loss.
- SoftCDU exercises full crew entry without telemetry, confirmation and
  refusal to activate a contract without observations. Follow the
  [walkthrough](V095_PAGES.md) with synthetic cruise before hardware tests.

## Measured work

Linux x86-64, CPython 3.13.5, Tk under Xvfb. Run
`xvfb-run -a python tools/benchmark_offline.py` in a Git checkout.
An initial archive-only run lacked Git metadata. The baseline measurement
used the unchanged runtime with the planning documents present.

| One desktop run per tree, 3 s phases and 10,000 messages | 0.9.4a | 0.9.5 |
|---|---:|---:|
| Startup ms | 350.1 | 417.2 |
| Idle / active CPU % | 9.46 / 10.95 | 9.74 / 11.02 |
| Logical frame / Tk draw ms | 0.202 / 0.194 | 0.203 / 0.204 |
| Peak RSS KiB | 49,072 | 49,116 |
| Tracked endurance heap growth KiB | 2,077.1 | 2,078.2 |

Run `python -m tools.benchmark_oceanic` for a compressed hour of 3,601
one-second synthetic Web API frames through the native receive loop.
Tracemalloc was enabled. Each pass used one subscription to 28 fields.
Each active pass generated 360 local samples at ten-second deadlines,
each inactive pass zero. All four had zero ATC history writes during
measurement. The first harness included a normal unread logon read in
the active window, producing one write. Both setups now mark logon read
before timing. This counter excludes other subsystems and manual records.

| Pass | Process CPU s | Retained / peak traced KiB |
|---|---:|---:|
| Off, cold | 4.432 | 119.8 / 127.7 |
| On | 4.471 | 10.3 / 44.7 |
| On | 4.576 | 10.1 / 44.4 |
| Off, warm | 3.689 | 4.7 / 12.6 |

These short runs include warm-up variability. Recheck startup and CPU on
the installed flight deck. The synthetic exercise cannot establish simulator
cadence, hardware latency, reliable route sequencing or ground compatibility.

## Acceptance remaining

Carry forward [installed checks](V093_ACCEPTANCE.md) and [prior acceptance
requirements](V094_ASSESSMENT.md). Verify PFP-4 alignment and routing,
MSG and watchdog, Windows installation, repair and rollback, FlightFactor
757/767 coexistence, successive legs, history, OOOI and authorized dispatch
receipt. Validate Sparky separately. Retain independent alphanumeric logon,
staffed KUSA, response, IAS, handoff and termination trials with consenting
simulation peers. DM48 and ADS-C require independent protocol, decoder,
ground session and lifecycle traces before any proposal for network use.
No live tests, merge or release are authorized by this package.
