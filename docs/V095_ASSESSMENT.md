# OpenCMU 0.9.5 Alpha candidate assessment

Simulation only. [0.9.4a checkpoint](V094_ASSESSMENT.md) at 39b6579.
Both Boeing profiles share a [manual position exercise](V095_PAGES.md)
and [periodic simulation](ADSC_INTEROPERABILITY.md) on Local ATC.
Neither operation addresses a network peer. No new live permission,
native route loading, company send, emergency or clearance action.

See the [burndown](V095_BURNDOWN.md), [gaps](OCEANIC_FUNCTIONAL_GAPS.md),
[native matrix](NATIVE_FMC_DATA.md) and [clearance study](OCEANIC_CLEARANCE.md).

## Offline verification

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
