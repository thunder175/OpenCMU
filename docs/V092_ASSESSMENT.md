# OpenCMU v0.9.2 Alpha assessment

The candidate develops from v0.9.1c `0baaef3`, merged in PR #28 as
`e3e5b85` with the same source tree. [Draft PR #30](https://github.com/thunder175/OpenCMU/pull/30)

## Verification

The baseline passed 331 Python tests, 14 offline Tk scenarios and the Lua
router, rollover and heartbeat/MSG mock. Candidate outcomes and artifact
checks are recorded in the draft PR. Both versions used mocked or local
synthetic transports. The acceptance checklist separately records the
December 12 FF757/PFP-4 live observations.

## Operational differences

- Shared four-character alphanumeric ATS validation applies to manual logon
  and explicit handoff. Reserved addresses and prior authority checks remain.
- OOOI continuity checks require fresh clock, aircraft and position evidence
  after a brief loss. Ambiguous cases retain explicit RESUME. Later events can
  be independently recorded, and known holes are marked MISSING. Progress
  stays inhibited when a report would omit preceding events.
- Completed legs move to separate versioned files at next-leg initialization.
  The current profile still uses its dedicated file and has one writer.
- Hoppie credentials remain private and masked in the SoftCDU setup dialog.
  The diagnostic export consists of a fixed summary with no message text,
  flight identifiers, credentials or machine paths.
- Live CPDLC history uses a 512-record, 2 MiB bounded private file per terminal
  implementation. It preserves original wire text and references where
  available. Re-entry never restores a session or makes a historical message
  actionable. Session replays remain subject to the existing live worker.
- Physical installation and live receipt require operator confirmation.
  See the [burndown](V092_BURNDOWN.md) for deferred work.

## Offline performance comparison

Two compressed flights per version and duration used Python 3.13.5 on the
same Linux Cloud host. Both versions used one local WebSocket subscription
with 28 selected fields and one discovery. The 2.5-hour trace delivered
9,001 frames and 849,679 payload bytes. The 12-hour trace delivered 43,201
frames and 4,230,299 bytes. Both versions made zero external requests.

| Compressed workload | v0.9.1c | v0.9.2 |
| --- | ---: | ---: |
| 2.5 h process CPU seconds, range | 2.65–3.11 | 2.95–3.01 |
| 12 h process CPU seconds, range | 11.49–12.02 | 12.74–13.43 |
| 12 h retained tracked heap, warm run | 12.82 KiB | 11.83 KiB |
| 12 h peak tracked heap, warm run | 29.80 KiB | 26.35 KiB |
| 12 h CDU render median range | 0.0838–0.0848 ms | 0.0856–0.0868 ms |
| 12 h current-record writes | 5 | 5 |

The initial candidate's 12-hour CPU measurements were 14.46–14.74 seconds.
Replacing repeated generator-based phase derivation with bounded event
lookups reduced that cost in the rerun. The remaining overhead accompanies
the extra continuity checks. Timings on the shared host are variable.
No telemetry timing, Hoppie pacing or replay limits were weakened.

The existing 4,000-message SoftCDU benchmark, run with 0.5-second idle and
active windows, measured shared frame render at 0.079 ms baseline and
0.065 ms candidate, and Tk draw at 0.076 and 0.079 ms. Peak process RSS was
37,920 and 38,940 KiB. Tracked synthetic CPDLC heap growth was 959 and
1,050 KiB, respectively. This fixture measures the runtime and in-memory
protocol bookkeeping. It does not exercise installed Windows I/O,
controller latency or physical CDU paint time.
