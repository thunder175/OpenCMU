# OOOI flight lifecycle

The shared CMU owns a single current or last completed flight. The operator starts
a leg from the flight log using the active flight number and route. The service
records OUT, OFF, ON and IN in order. An event carries simulator UTC, separate
confirmation time, capture method and available event-specific evidence.
Completing the record allows the next leg without restarting the CMU.

The aircraft adapter supplies immutable normalized readings. The lifecycle
consumes existing publications and has no simulator connection or polling task.
CDU pages review the record and request explicit manual actions. Airline reports
consume committed events through the existing serialized Hoppie worker.
Local recording, airline policy, operator authorization and relay outcomes
are independent.

### References

- PAC-ACARS documents its observed simulation triggers in
  [tracker.py](https://github.com/thunder175/pac-acars/blob/9016ff2ac20bf89d2fa0a90f59479259509346ae/tracker.py)
  and its dataref choices in
  [sim_sources.py](https://github.com/thunder175/pac-acars/blob/9016ff2ac20bf89d2fa0a90f59479259509346ae/sim_sources.py).
- Hoppie documents `progress` as a plain-text packet carrying OOOI times and
  ETA when available. PAC-ACARS implements dispatch-to-aircraft acknowledgements
  using telex. [Hoppie technical interface](https://www.hoppie.nl/acars/system/tech.html)
  · [PAC-ACARS Hoppie client](https://github.com/thunder175/pac-acars/blob/9016ff2ac20bf89d2fa0a90f59479259509346ae/hoppie.py)

## Automatic detection

| Event | Confirmation | Event time |
| --- | --- | --- |
| OUT | A stopped ground baseline with the brake set when required, followed by ≥1.5 kt for 3 receipt seconds. Released brake (≤0.05) and beacon ON by default. | First qualifying movement |
| OFF | An observed ground-to-air edge at ≥1.5 kt and 3 receipt seconds airborne. | First airborne sample |
| ON | An observed air-to-ground edge, at least 5 receipt seconds since contact, at least 2 seconds continuously on ground, and deceleration to ≤30 kt. | First qualified touchdown |
| IN | ≤0.5 kt on ground, every installed propulsion engine confirmed stopped for 5 receipt seconds. Set brake (≥0.95) and beacon OFF by default. | First eligible stopped sample before shutdown |

The OFF and ON intervals filter contact flicker within the approximately 1 Hz
routine telemetry cadence. A brief bounce can retain first contact. Three
receipt seconds back in the air discard the provisional landing or reopen a
taxi-in before IN. The taxi-speed threshold keeps a runway touch-and-go at
takeoff speed provisional. These thresholds are engineering choices pending
FlightFactor and hardware acceptance. OUT and IN brake and beacon predicates
are independent settings. An APU is outside the installed propulsion engine
array.

Pauses and publication gaps reset confirmation timers. For an observed ON
or IN candidate, a pause with matching clock and position or a short gap of
up to eight receipt seconds can preserve the original timestamp. Both require
the same simulator context and compatible ground samples. IN also requires
evidence of the same stop, including the brake when configured. Fresh engine
shutdown evidence must satisfy the entire IN confirmation interval after a gap.

A changed generation or discontinuous clock requires explicit recovery.
When continuity is ambiguous, the event page shows the observed timestamp
with **CHECK** for manual review. A new observed transition can supersede it.
With no retained evidence, automatic IN requires newly observed taxi or
brake release. The detector unwraps nearby simulator UTC around midnight and
uses receipt-time dwell so accelerated simulation does not skip confirmation.

## Review and recovery

The operating profile stores one bounded `current_flight.json` in the private
OpenCMU data directory. Only the owning runtime can replace it. Captain and
first-officer displays in one hardware runtime share that record. A second
runtime using the same profile can capture locally in memory and indicates that
the file is in use. Keep the appropriate runtime active for persistent capture.
Development Lab uses an in-memory record. FLT LOG displays storage failures
and ownership problems on each page.

Only significant record mutations queue a coalesced atomic replacement. After
a restart, an unfinished leg requires deliberate resume with the matching
aircraft. A changed or unmatched context can be reviewed or closed incomplete.
Manual entry accepts `HHMM[SS]Z` in event order. Corrections retain the event
slot with corrected provenance and omit fuel and position whose association
with the original timestamp can no longer be established. The simulator clock
has no date. Closely spaced midnight crossings are unwrapped, and discontinuous
or ambiguous timelines may require manual recovery.

Fuel and position come from the event sample when valid. FLT LOG displays fuel in pounds and retains kilograms in records. The optional existing
landing window may refine the touchdown time, fuel and position and provide a
recent pre-contact descent observation and observed peak normal load. The
window is consumed only at contact. This summary depends on available fresh
native evidence and includes no grade or estimated landing performance.

## Airline progress reporting

The private airline profile may specify a Hoppie recipient, a list of event
triggers, and a plain-text layout. The defaults are OFF and IN with one field
per line. Each packet carries the flight, route and cumulative UTC times through
its trigger. ETA is omitted when no verified ETA is available. An ON-triggered
report is held through IN, protecting against a later touch-and-go.

Enable reports explicitly in CONFIG → FLT PLANNING → OOOI for the configured
recipient. Changing the airline or enabling telemetry grants no permission.
Eligibility also requires a matching live Hoppie callsign and an owned
persistent record. An adopted OFP with a differing source ID retains that ID and inhibits automatic reporting when dispatch-leg association is unavailable. OFP adoption keeps the online callsign. Newly captured reports may wait for the matching connection
in the running session. The worker revalidates the record, recipient,
authorization and connection through request pacing. Pending reports recovered
from disk are suppressed. An attempt marked before transport is recovered as
uncertain after interruption. Corrections cancel affected queued packets and
never reissue a sent report.
A finished leg stays in FLT LOG while a report is pending or sending. Wait
for the original callsign to reconnect, or select and confirm **CANCEL
PENDING** on **PROGRESS REPORTS** before starting the next leg. In-flight
sends retain their actual outcome. Pending reports show their original
recipient. A restarted session still suppresses unsent reports.

`RELAYED` indicates that Hoppie acknowledged relay acceptance. Dispatch
receipt and interpretation require operator validation. Unsupported, rejected,
or uncertain attempts require review and have no automatic retry.


## v0.9.2 recovery and flight history

After a short outage the detector may automatically rebind when aircraft and
mapping are unchanged, both native runtime clocks advance plausibly, simulator
UTC and ground state agree, and valid positions support continuity. The detector
requires a fresh transition after a gap, except when its existing ON or IN
candidate can be corroborated across the shorter arrival window. Reload,
reposition, replay, clock discontinuity and uncertain evidence require manual
recovery. A hardware CDU bridge interruption does not rebase native telemetry.

Flight Log marks previously skipped events MISSING. For example, observed takeoff
can record OFF after a missed OUT. Add missing times in Event Times when known.
Totals are calculated only when their endpoint events exist. Automatic dispatch
does not send an incomplete event prefix.

At the next leg, the owning profile archives the completed current record
under its unique ID before replacing it. Flight History lists and retrieves
these files independently of the current leg. Optional
`oooi.enhanced_diagnostics` enables additional detector state and candidate
indications in the existing bounded communications journal. Initialization,
capture, recovery, completion and persistence errors are logged as lifecycle
events. Routine telemetry samples are excluded.
