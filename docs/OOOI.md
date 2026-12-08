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
| OUT | A stopped ground baseline followed by ≥1.5 kt for 3 receipt seconds. Released brake (≤0.05) and beacon ON by default. | First qualifying movement |
| OFF | An observed ground-to-air edge and 3 receipt seconds airborne. | First airborne sample |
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

Pauses, replay, bad required telemetry and publication gaps greater than
2.5 receipt seconds reset transient candidates. Ground-contact edges must be
observed on both sides after an interruption. A changed provider generation or
discontinuous clock requires explicit recovery of the matching aircraft.
The parking baseline prevents OUT from being invented on an already moving
aircraft. The detector unwraps nearby simulator UTC around midnight and uses
receipt-time dwell so accelerated simulator time does not skip confirmation.
