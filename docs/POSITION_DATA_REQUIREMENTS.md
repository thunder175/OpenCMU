# Position data requirements

[0.9.4a telemetry ICD](TELEMETRY_ICD.md) and
[quality model](../opencmu/services/telemetry/model.py) are the starting
point. Inventory below covers normalized inputs and synthetic verification.
[Flight observations](TELEMETRY_ACCEPTANCE.md) do not validate every field.
Recommend **zero additional subscriptions** for initial offline work.

| Data needed | Available source and units | Decision |
|---|---|---|
| Present position | latitude_deg, longitude_deg, signed decimal degrees | Validate ±90/±180, hemisphere, zero, rounding carry and antimeridian. Never substitute for last sequenced fix |
| Observation time | utc_seconds, simulator time of day | No date. Keep receipt age monotonic. Test midnight and backwards jumps. Block date-dependent formats until date source verified |
| Current level | pressure_altitude_ft and geometric altitude_msl_ft separately | Validate pressure reference and conversion before FL use. Neither establishes cleared level or earlier crossing level |
| Motion | mach, indicated_airspeed_kt, true_airspeed_kt, ground_speed_kt, vertical_speed_fpm | Select exact speed kind, preserve precision until formatting. Verify vertical rate semantics and cadence before events |
| Weather | oat_c, wind_from_true_deg, wind_speed_kt | Ambient temperature and local true wind. Verify reference and units, never substitute forecasts or magnetic direction |
| Identity and continuity | aircraft_id, icao_type, pause, replay, simulation_rate, simulator uptime and flight clock in transport | Match aircraft, current leg, flight ID, service and generation. ICAO type alone cannot select an adapter |
| Fuel at LAST | fuel_kg is current total only | Neither historic value nor verified lesser of calculated and totalizer quantities. Hold autofill |
| Last fix, ATA, crossing level and speed | No sequenced history in the snapshot | Manual synthetic entry with explicit source or omit if permitted. Require time-aligned history for future autofill |
| TO fix and ETA, following fix, destination ETA | No verified active FMC leg or prediction source | Crew entry in fixtures only. OFP order and distance over ground speed cannot establish active predictions |
| Cross-track error, navigation quality and intent | No verified route geometry, integrity group or trajectory | Hold corresponding events and groups. Never synthesize default accuracy |

## Proposed validity rules

1. Read one immutable snapshot from the owning runtime. Record field origin
   (native, mapped, crew or fixture), units, quality, context, sample time
   and age where available. Treat missing metadata as unknown. A sparse
   unchanged value can be valid within a healthy stream. Publication time
   alone cannot establish a field-specific observation time.
2. Require valid mandatory readings and healthy context. The current
   snapshot expires at age ≥4 seconds. The roughly 1 Hz shared publication
   cannot guarantee subsecond event detection. Apply stricter limits if
   required by an eventual peer. Block unsupported, missing, invalid, stale
   or unavailable required fields. Preserve valid zero. Omit optional
   groups only with a schema allowing omission.
3. Freeze a manual review. Mark overrides and their scope. Editing, expiry,
   session change or invalidation requires renewed review. Never silently
   refresh reviewed numbers. Keep historical crossing observations distinct
   from expiring present-position data. A manual-only fixture may use
   explicit entries without native input. No crew value feeds a contract.
4. Exercise sparse deltas, pause, replay, acceleration, relocation, reload,
   partial discovery, disconnect, clock reset and aircraft swap. Prevent
   interpolation across gaps. Keep fixtures outside real aircraft sessions.

## Native evidence required before expansion

- FlightFactor 757 and 767 separately. Current stock loader and MENU overlay
  provide display coexistence. No validated route feed follows from screen
  access. Obtain permitted read-only plugin interface documentation and
  compare active leg, sequencing, prediction and revision data against
  contemporaneous LEGS and PROGRESS observations on each installed build.
- Sparky 747. The [aircraft project](https://github.com/mSparks43/747-400)
  describes custom FMS changes. Record exact release, selected FMS and plugin
  versions. Verify whether standard X-Plane data matches that selection.
  The 747 profile alone provides no native route adapter.
- For each aircraft record X-Plane version, ACF variant, plugin build,
  candidate path, type, units, indexing, update rate, validity sentinel,
  permitted use and redacted observations during sequencing, direct-to,
  discontinuity, hold, route modification before/after EXEC and reload.
  Distinguish a route edit from actual passage. No scraping or FMC writes.
- Only propose a new field after demonstrating a required gap, checking
  native discovery first, measuring sparse update and CPU cost, and proving
  loss of that field cannot disrupt existing telemetry or the CDU bridge.
  Keep disabled features free of extra acquisition. Separate approval required.

## Candidate implementation

[Position](../opencmu/services/position.py) retains the original immutable
snapshot, simulator and mapping, generation, monotonic sample time and
per-field quality. The UTC field carries seconds since midnight. Simulator
uptime and flight clock serve transport continuity only. Observations
include current signed coordinates, MSL and pressure altitude, speed kinds,
vertical speed, ambient temperature and true wind. No heading, track,
selected or assigned altitude is subscribed. None substitutes for another.

The local paper exercise uses derived pressure FL on 747, indicated speed,
temperature and wind where valid. Overrides remain manual. ETA and destination
ETA carry a prediction flag and manual origin. No provider supplies verified
fixes, predictions, passage times or waypoint-level history. The manual
record excludes raw aircraft paths, observed aircraft coordinates and
unverified fuel. Crew-entered geographic points are manual waypoint
data and do appear in local history. Use synthetic points only.

## Review timing

VERIFY starts a 90-second monotonic window for every report. This local
limit allows time to scan six CDU rows and operate physical keys while
bounding the age of the decision. It is provisional pending hardware
trials. It is neither an operational deadline nor a peer requirement.
The sample can already be just under four seconds old at freeze, so
derived values can approach 94 seconds old at confirmation. Reverify
sooner if the frozen observation no longer represents the intended report.

Keep the original sample timestamp separate from review start. At each
observed update and confirmation, derived inputs must remain available
on a connected stream younger than four seconds with sample time at
least that of the frozen source. An observed failure invalidates the
review even if service recovers. Gaps between checks may go undetected.
Manual-only reviews need no stream. ATA describes a past crossing and
does not advance with the timer. Only the outstanding review in the same
session, flight, station, leg and telemetry context can be recorded once.

Present coordinates and UTC are inputs to the separate in-memory periodic
sample. See [native availability](NATIVE_FMC_DATA.md).
