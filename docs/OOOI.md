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
