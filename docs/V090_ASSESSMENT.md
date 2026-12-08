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
