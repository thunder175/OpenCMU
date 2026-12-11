# OpenCMU v0.9.1 alpha assessment

The baseline is the merged v0.9.0 PR #27 at `c81cb6a`, with accepted refinement
`170e731`. OpenCMU v0.9.1 adds a shared OOOI lifecycle, one persistent current
flight per private profile, CDU review and manual correction, and separately
authorized Hoppie progress reports. [Draft PR #28](https://github.com/thunder175/OpenCMU/pull/28)

## Offline verification

- 300 Python regressions, including the original 277 and the new flight record,
  detection, recovery, reporting and shared terminal scenarios.
- 14 offline Tk scenarios, including the existing 13 and Standalone Offline
  recording and persistence without a Hoppie credential.
- Lua router, rollover and heartbeat/MSG mock.
- Deployment ZIP and 205-frame searchable atlas built from offline fixtures. The atlas
  audits fixed-width layout for cropped and overwritten content.
- Two compressed runs per version and duration. Every v0.9.1 run captured all
  four ordered events and crossed simulator UTC midnight. Mocked Hoppie
  tests separately cover a matching reconnect, recipient authorization,
  correction, relay rejection and uncertain outcomes.

### Compressed native flight comparisons

Same Cloud host, Python 3.13.5, approximately 1 Hz immutable snapshots, sparse
synthetic wire updates, no real-time waits and no real network exchanges.
Values are ranges across two runs at each duration. The earlier checkout was
`170e731` from the merged baseline. The current fixture adds only the beacon
signal to the discovered field list. Timing includes normalization and the
synthetic provider, with tracemalloc active.

| Metric | v0.9.0, 2.5 h | v0.9.1, 2.5 h | v0.9.0, 12 h | v0.9.1, 12 h |
| --- | ---: | ---: | ---: | ---: |
| Frames | 9,001 | 9,001 | 43,201 | 43,201 |
| Native discoveries / subscriptions | 1 / 1 | 1 / 1 | 1 / 1 | 1 / 1 |
| Selected native datarefs | 27 | 28 | 27 | 28 |
| Mock native frame payload bytes | 849,652 | 849,679 | 4,230,272 | 4,230,299 |
| External requests | 0 | 0 | 0 | 0 |
| Process CPU seconds | 2.01–2.50 | 2.66–2.85 | 9.47–10.75 | 10.62–12.19 |
| Warm-run retained tracked heap, KiB | 6.38 | 13.81 | 6.38 | 9.75 |
| Warm-run peak tracked heap, KiB | 14.07 | 31.16 | 14.07 | 26.46 |
| Flight Log frame median, ms | 0.071–0.073 | 0.082–0.083 | 0.072–0.073 | 0.083–0.084 |
| Flight Log frame p95, ms | 0.139–0.144 | 0.144–0.169 | 0.090–0.109 | 0.113–0.147 |
| Atomic flight record replacements | 0 | 5 | 0 | 5 |
| Final flight record, bytes | 0 | 828 | 0 | 842 |

The first cold short runs included interpreter allocations retained across
trials. The tracked heap rows use the second trial in each process. Five
replacements reflect coalescing of significant events on this scheduler and
filesystem. The longer workload adds no replacements. Frame timing measures
the shared logical CDU render, including its old placeholder in v0.9.0. It
does not measure when a physical terminal paints the result. No recurring
progress traffic was emitted. [Reproducible benchmark](https://github.com/thunder175/OpenCMU/blob/feature/v0.9.1-oooi/tools/benchmark_oooi.py)

## Implementation decisions and acceptance boundaries

- The operator starts and completes each leg. Automatic event detection is
  continuous while the owning runtime is active. A mismatched aircraft or
  an unobserved transition needs deliberate recovery or manual entry.
- A fresh native context must establish appropriate preconditions again.
  The detector uses receipt-time dwell, with rollover-aware simulator event
  time. A long interruption, time change or unobservable same-ACF reload may
  require manual reconciliation.
- Only the first qualified touchdown, fresh optional landing observations
  and observed ON/IN transitions contribute to the record. The confirmation
  thresholds and landing-window coverage still need evaluation in the actual
  simulator. The optional raw approach observations carry no grade or
  landing performance score.
- The hardware runtime keeps the captain and first-officer record shared
  while preserving existing captain-only OpenCMU key routing. Live Simulation
  and Standalone Offline can recover the same private profile after the
  previous owner exits. Concurrent profile use has a single writer.
- Hoppie documents a plain-text progress packet. OpenCMU's two text layouts
  need live dispatch validation for receipt and time interpretation. The
  airline policy lives in private configuration. A relayed result reflects
  the server acknowledgement.
- The prior telemetry acceptance items and new FlightFactor 757/767,
  PFP-4 and authorized Hoppie checks remain open. No live Hoppie traffic
  was generated during development or automated testing.
  [Operator checklist](TELEMETRY_ACCEPTANCE.md)

## Pre-merge reliability and cockpit follow-up

The four OOOI findings reproduced against draft PR #28 at `21936a3`.
Starting the next leg dropped pending reports, a pause dropped provisional
touchdown, a telemetry gap dropped the on-block candidate, and a failed
write was absent from the Flight Log summary. The follow-up adds explicit
pending disposition, conservative continuity checks, manual review of
ambiguous observations, and a storage warning in Flight Log.

Cockpit commits display native and OOOI fuel and weight in pounds, format
the OFP's 20,599-second ETE as **05:43**, and let the pilot confirm adoption
of an OFP while retaining the active online callsign. The source OFP ID
remains available. The current implementation inhibits progress reports
when the adopted identifier differs and no dispatch-leg association is
available. Native and stored mass values remain in kilograms.

Verification on the follow-up code through `8836d61` passed 311 Python
regressions, 14 offline Tk scenarios and the Lua router, rollover and
heartbeat/MSG mock. The regenerated 211-frame atlas passed the 24-column
layout audit, and the installable `dist/OpenCMU_0.9.1_alpha.zip` passed
integrity and package-content checks. Automated traffic used mocks.
The draft PR records the final tested head and build details.
[Draft PR #28](https://github.com/thunder175/OpenCMU/pull/28)

The operator observed the integrated menu, ACARS **LINK READY**, fresh
native telemetry, and live KUSA **LOGON ACCEPTED** with controller service
**UNAVAILABLE** on the FF767/PFP-4. Full hardware OOOI, a staffed two-way
CPDLC exchange, and authorized dispatch receipt and timestamp interpretation
are still pending. [Operator checklist](TELEMETRY_ACCEPTANCE.md#v091-gate-to-gate-flight-and-reporting)
