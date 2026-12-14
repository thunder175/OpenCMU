# ADS-C interoperability assessment

Simulation research, 2026-12-13. Decision for [0.9.5](V095_DEVELOPMENT_PLAN.md)
is to hold all new wire formats. No new live trials were performed.

| Mechanism | Initiator and evidence | OpenCMU boundary |
|---|---|---|
| Manual position report | Crew initiates or replies to a specific request. Review the entire report and confirm once | Local manual record only. DM48 remains unverified. Existing local altitude and speed replies cover different elements |
| Network position surveillance | Simulator network distributes aircraft state independently of the CDU | A visible target proves neither an ADS agreement nor acceptance of any report |
| Local contract simulation | Synthetic ground fixture and deterministic clock exercise an aircraft state machine | Implemented periodic lab only. No worker enqueue, real address, live status or durable obligation |
| Network ADS-C | Identified ground implementation requests a contract and interprets reports and termination | Requires a documented exchange and independent traces per supported mode. No verified OpenCMU endpoint |

## Evidence ledger

- [ICAO GOLD first edition §2.2.5.2](https://www.icao.int/sites/default/files/sp-files/SAM/Documents/2012/DATALINK11/GOLD%201st%20Edition_14-Jun-10.pdf#page=71)
  supplies historical contract concepts. Obtain applicable current material
  and installation options before claiming equivalence. It defines no
  simulator relay grammar.
- [Hoppie server API](https://www.hoppie.nl/acars/system/tech.html)
  lists position, posreq, progress and cpdlc among its queue types.
  The published list examined lacks an ADS-C type and an agreement
  lifecycle. Queue success establishes relay receipt only. Do not map
  a position query to a demand contract or tunnel contracts in free text.
- [EasyCPDLC beta 0.1.2.0](https://github.com/quassbutreally/EasyCPDLC/releases)
  describes periodic support. Static review of
  [MainForm](https://github.com/quassbutreally/EasyCPDLC/blob/ffa0b38e88fe2f670002886a3943033164569466/EasyCPDLC/MainForm.cs#L900-L957)
  found ADS-C dispatch, PERIODIC and CANCEL matched by sender and interval.
  [Contract](https://github.com/quassbutreally/EasyCPDLC/blob/ffa0b38e88fe2f670002886a3943033164569466/EasyCPDLC/Contract.cs)
  uses a seconds timer, callsign, host UTC day/time, FSUIPC coordinates
  and scaled altitude. This is an aircraft implementation lead. Resolve
  the discrepancy with the published type list, duplicate equal intervals,
  altitude reference, time basis, acknowledgement and actual ground
  deployment before proposing any encoding. No execution or ground pairing here.
- [Controller inventory](CPDLC_INTEROPERABILITY.md) supports research on
  manual CPDLC. TopSky limitations and a broad vatSys DM48 match leave
  field parsing unresolved. No controller build in that evidence establishes
  ADS-C. Never infer software from a facility, callsign or region.
- [VATSIM natTrak FAQ](https://github.com/vatsimnetwork/nattrak/blob/fa9e5de31fe58d55b3e74e3adbf1c2732aeece36/README.md)
  describes a web request and controller response and explicitly excludes
  Hoppie CPDLC compatibility. A plugin API listing confers no pilot write
  permission. Keep this workflow external. No scraping or implicit fallback.

## Study requirements and future experiments

Use one synthetic ground peer initially. Track source domain, aircraft, leg,
peer, connection generation, contract identity and revision. Require an
unambiguous mapping before considering any peer without an explicit ID.
Isolate contract identifiers from CPDLC MIN/MRN and AOC recipients.

| Mode | Experiment | Missing evidence for live use |
|---|---|---|
| Periodic | Validate interval and requested groups, exercise first report and subsequent deadlines. Replace atomically and discard old deadlines | First-report timing, bounds, clock, pacing and peer cancellation |
| Demand | One fresh response per distinct request, deduplicate replay, leave periodic schedule intact | Request identity, response and negative outcome grammar |
| Event | Test level band crossing with synthetic pressure altitude. Test repeated waypoint changes only with known sequence fixtures | Threshold units, crossing direction, repeat versus one-shot, rearming and sampling guarantees. Defer lateral deviation without validated active path |

Proposed states are disabled, available, pending, active, suspended,
cancelling, closed and rejected. Armed means available. Require a valid
request and the applicable acceptance sequence before showing active.
Model refusal, unsupported groups and timeout separately. On replacement
reject invalid changes without silently altering the prior schedule.
Cancellation immediately inhibits output, invalidates queued work and
remains uncertain until resolved. Repeated cancellation is harmless.
A one-shot ends after its single outcome. Track delivery separately.

Use virtual time for tests. Skip missed intervals without catch-up.
Pause, replay, stale data, discontinuity or link loss inhibit generation.
Require fresh state and explicit reconciliation before resuming. On
authority change isolate the old agreement and require proof of continuity
or closure. CPDLC handoff or logoff alone cannot transfer or prove remote
cancellation. On aircraft change, leg end or restart discard actionable
local state. Keep only bounded read-only evidence. No emergency mode.

## Independent acceptance gate

1. Obtain relay documentation, consenting ground build/configuration,
   supported types, roles, addressing, IDs, payload units, interval limits,
   permissions, cancellation and rejection examples. Record per-mode gaps.
2. Replay redacted fixtures against an independent decoder offline. Verify
   field values on the receiving side, cross-peer rejection, malformed and
   duplicate handling, expiry and cancellation races. Preserve raw synthetic
   vectors, builds, expected results and time deltas.
3. Only after separate authorization, use an isolated coordinated test peer.
   Compare paired logs for request, acceptance, decoded reports, change,
   rejection, cancel, reconnect and silence after cancellation across at
   least two former intervals. Require no duplicate or wrong-peer traffic.
4. Record simulator acceptance separately per aircraft and mode with
   operator consent. Never generate synthetic traffic to active controllers.
   Unknown results keep the affected mode disabled.

## 0.9.5 candidate evidence by function

The [historical client parser](https://github.com/quassbutreally/EasyCPDLC/blob/ffa0b38e88fe2f670002886a3943033164569466/EasyCPDLC/MainForm.cs#L889-L957),
[submission path](https://github.com/quassbutreally/EasyCPDLC/blob/ffa0b38e88fe2f670002886a3943033164569466/EasyCPDLC/MainForm.cs#L584-L608)
and [timer](https://github.com/quassbutreally/EasyCPDLC/blob/ffa0b38e88fe2f670002886a3943033164569466/EasyCPDLC/Contract.cs)
were inspected as source only. Executed tests below are OpenCMU fixtures.
No independent ground build, decoded live report or paired capture was
verified for any row. A negative research finding does not rule out a
private deployment.

| Function | Evidence in reviewed client | Local exercise and open network question |
|---|---|---|
| Initiation | Incoming ADS-C branch dispatches to parser when simulator interface enabled | Synthetic DEMO offer and explicit lab acceptance. Need ground eligibility and negotiation rules |
| Identification | Sender and interval used for cancellation | Session-local serial, flight, leg, peer, telemetry generation and identity. Need unambiguous remote ID |
| Periodic | Integer seconds and repeating timer | One 10 s exercise schedule, first due after one period. Need limits, time basis and first-report semantics |
| Demand and event | No matching cases in reviewed switch | Held. Require groups, identifiers, acknowledgements and trigger semantics |
| Modification | No replacement case established | Duplicate offer blocked. Cancel before another offer. Require atomic replacement rules |
| Cancellation | Matching timer removed | Immediate local reset. Need remote terminal outcome and late packet rules |
| Ground acknowledgement | No positive agreement or report receipt established | No acknowledgement emulation. Need correlated ground result and timeout behavior |
| Transport | Form submission passes a client-selected type and packet | No encoder. Confirm relay support, units, precision, date, privacy and permitted test endpoint |
| Concurrency | List of timers, ambiguous equal intervals | One synthetic agreement. Require identity and authority limits |
| Termination and recovery | [Shutdown path](https://github.com/quassbutreally/EasyCPDLC/blob/ffa0b38e88fe2f670002886a3943033164569466/EasyCPDLC/MainForm.cs#L1200-L1204) attempts rejection | Clear on session end and restart. Need negotiated continuity and peer reconciliation |

The local implementation exercises only a subset of the experiments above.
A missing, invalid, stale, paused or replayed observation blocks acceptance
and suspends active reporting within a stable aircraft context. Resume is
explicit and starts a new interval. Lost identity, new generation, changed
leg or revoked eligibility discard the agreement. Switching a Development
Lab scenario creates a new generation. Reopen ADS LAB after the change.
No queue or automatic retry exists. Synthetic reports retain one sample
in memory and a count. Neither survives cancellation. See
[verification](V095_ASSESSMENT.md) and [navigation](V095_PAGES.md).

## 0.9.5a leg termination

The existing OOOI notification clears local offers, agreements (including
suspended ones) and pending reviews on a leg change, IN or incomplete
closure. A retained closed record blocks new activity. No record permits
standalone DEMO. Restart never restores an agreement. There is no network
termination packet, new worker or change to periodic scheduling.
