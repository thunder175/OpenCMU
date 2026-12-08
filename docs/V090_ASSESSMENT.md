# v0.9.0 verification and performance

The accepted baseline is the merged v0.8.9 at `484896d` (PR #26). Measurements are drawn from the same Cloud Linux x86-64 environment with Python 3.13 and Xvfb. X-Plane and a physical PFP-4 were unavailable in this environment. The performance procedure uses the accepted offline CDU benchmark and synthetic Web API frames through the v0.9.0 acquisition provider.

## Comparison with v0.8.9

Both columns run `xvfb-run -a python tools/benchmark_offline.py` with the standard offline CDU and CPDLC fixtures. The new telemetry feature is disabled in this default workload. Builds were measured before adding the final results to this report. Startup and short CPU windows vary with host scheduling.

| Metric | v0.8.9 at 484896d | v0.9.0 |
| --- | ---: | ---: |
| Production Python SLOC | 7,179 | 7,818 |
| Hardware entry point and Lua SLOC | 311 | 311 |
| Runtime dependencies | 1 | 1 |
| Deployment ZIP | 246,748 B | 272,754 B |
| SoftCDU startup | 198.2 ms | 181.6 ms |
| Idle CPU | 6.79% | 6.82% |
| Active CPU | 7.18% | 6.25% |
| Peak RSS | 40,928 KiB | 41,648 KiB |
| Repeated Tk draw | 0.048 ms | 0.053 ms |
| Shared render | 0.063 ms | 0.056 ms |
| Shared key latency | 0.000335 ms | 0.000317 ms |
| Existing CPDLC retained heap after 10,000 uplinks | 1,982.2 KiB | 1,982.6 KiB |
| Offline Python regression wall time | 12.45 s, 253 tests | 12.44 s, 266 tests |

## Telemetry enabled versus disabled

Run `xvfb-run -a python -m tools.benchmark_telemetry` and repeat with `--disabled`. Medians below use three runs per condition, each with three-second idle and active windows. The active workload applies 20 CDU keys per second. The native provider uses one synthetic discovery and one WebSocket subscription delivering up to 10 Hz. Diagnostics timing separately renders AIRCRAFT STATUS. The captain mock measures 300 key-to-publication samples with simulated telemetry concurrent with the display writer.

| Metric | Disabled | Enabled |
| --- | ---: | ---: |
| SoftCDU startup | 137.1 ms | 152.3 ms |
| Idle CPU | 6.40% | 5.89% |
| Active CPU | 5.65% | 6.35% |
| Peak RSS | 38,824 KiB | 39,084 KiB |
| Shared CDU render | 0.050 ms | 0.057 ms |
| Shared CDU key latency | 0.000330 ms | 0.000300 ms |
| Repeated Tk draw | 0.053 ms | 0.056 ms |
| Aircraft diagnostics render | 0.081 ms | 0.100 ms |
| Mock captain key-to-publication median | 0.1528 ms | 0.1699 ms |
| Mock captain key-to-publication p95 | 0.2649 ms | 0.3300 ms |
| Discovery GETs and subscription requests per unaffected run | 0 / 0 | 1 / 1 |
| Native updates during the desktop windows | 0 | 48 |

Mean conversion time for a complete native field set was about 0.010 ms. Increased latency under the synthetic load was small in absolute terms. A separate simulated stall test verified that the captain display and heartbeat publish, native FMC remains available, and the existing CPDLC session and ACARS worker continue through a telemetry connection interruption.

## Compressed endurance

Use `--endurance` to run both compressed flights. The test advances the fixture clock one second per native update and yields to the event loop between frames. Acquisition timing includes fixture JSON, sparse merge, context checks, unit conversion, validation and publication under tracemalloc. Peak and retained heap include Python and event-loop caches. Snapshot size approximates the snapshot, readings map and current field objects. Elapsed flight time does not add memory to the normalized snapshot or journal.

| Simulated flight | Updates | Acquisition per update | Approximate snapshot | Peak Python heap growth | Telemetry events / total journal |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2½-hour short haul | 9,000 | 0.2464 ms | 2,906 B | 135.6 KiB | 1 / 326 B |
| 12-hour long haul | 43,200 | 0.2067 ms | 2,906 B | 15.0 KiB | 1 / 326 B |

The longer run reused warmed Python caches. The journal totals include startup and shutdown markers. There is no raw sample history in these runs. File and pending limits remain governed by the existing journal tests.

## Verification and open acceptance

The complete offline suite passed with 266 Python tests, 13 Tk scenarios and the Lua router mock. Automated verification used synthetic or mocked transports. The reference simulator and aircraft still need comparison for native signal fidelity, pause and replay update behavior, and same-aircraft reloads where no native discontinuity is visible. Actual telemetry overhead alongside X-Plane and MobiFlight requires physical measurement. Sustained soak, broader performance tuning and retention remain on the v0.9.5 roadmap. [Dataref mapping evidence](TELEMETRY_ICD.md) · [Operator acceptance checklist](TELEMETRY_ACCEPTANCE.md)

## Final refinement against 57bfdbeb

The accepted initial draft and the refinement were compared on the same Linux x86-64 Cloud host, Python 3.13.5 and Xvfb. The existing `tools/benchmark_offline.py` workload retains the prior CDU, ACARS and CPDLC coverage. It measured 7,818 → 8,128 production Python SLOC (+310), 311 hardware entry point and Lua SLOC in both checkouts, one runtime dependency in both, and 274,719 → 284,353 deployment bytes before adding these final results. It ran 266 → 277 Python tests in 12.40 → 12.62 seconds. Default shared render averaged 0.058 ms in both runs.

The table below uses the existing `tools.benchmark_telemetry` harness. Run once with `--disabled`, once with default telemetry, then with `--landing inactive --endurance` and `--landing active`. Each timed desktop case uses three-second idle and key-driven windows. The mock captain measures 300 key-to-publication samples. Inactive capture simulates ordinary cruise. The active workload includes a native-rate approach, contact and short post-contact interval. These short host measurements include Tk and scheduler variability.

| Metric | Initial disabled | Initial routine | Refined disabled | Refined routine | Enabled, inactive | Active touchdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Idle CPU | 6.52% | 7.40% | 6.34% | 6.45% | 6.12% | 6.97% |
| Active CPU | 5.18% | 6.80% | 5.52% | 6.57% | 6.63% | 7.05% |
| Peak process RSS | 38,844 KiB | 39,208 KiB | 38,856 KiB | 39,196 KiB | 39,320 KiB | 39,204 KiB |
| Native subscription fields | 0 | 27 | 0 | 27 | 30 | 30 |
| Ordinary shared render | 0.056 ms | 0.058 ms | 0.054 ms | 0.056 ms | 0.061 ms | 0.055 ms |
| Mock captain publication median | 0.1550 ms | 0.1741 ms | 0.1664 ms | 0.1758 ms | 0.1557 ms | 0.2344 ms |
| Mock captain publication p95 | 0.2785 ms | 0.3724 ms | 0.3665 ms | 0.3355 ms | 0.3025 ms | 0.4859 ms |
| Complete frame conversion | — | 0.00953 ms | — | 0.01242 ms | 0.01436 ms | 0.01798 ms |

The active capture processing median was 0.01258 ms per frame. Its peak estimated buffer footprint was 55,488 bytes at the 50-sample cap, counting shared reading objects in the estimate. The fixture retained zero buffer bytes after a simulated 30-minute rollout. The inactive-capture 2½- and 12-hour runs retained no landing buffer, with peak traced acquisition heap growth of 16.7 and 15.2 KiB respectively. In each endurance run and the active landing probe, the journal held one telemetry lifecycle event and 326 total bytes including runtime markers. The extra active-capture latency in this mock was below 0.12 ms at p95 compared with the initial routine mock. Physical X-Plane and MobiFlight timing require separate validation.

All 277 offline Python tests, 13 Tk scenarios and the Lua router mock passed. The fixtures exercise a mixed discovery response, a successful and failed fallback, sparse timing, acceleration between routine publications, pause and replay, strict capacity, same-ICAO mapping changes, array offsets, and continued communications and native FMC coexistence. Mixed-name HTTP behavior, touchdown contact and loads, and FlightFactor N1/N2 need operator evidence. [Telemetry interface](TELEMETRY_ICD.md) · [Operator acceptance](TELEMETRY_ACCEPTANCE.md)
