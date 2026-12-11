# Aircraft telemetry interface

OpenCMU v0.9.1 acquires read-only simulation telemetry. X-Plane 12.1.1 or later is the initial native target. FlightFactor 757/767 with the MobiFlight captain PFP-4 remains the reference installation. Mapping verification against an actual aircraft is a separate acceptance step.

## Architecture and transport assessment

Shared consumers read the latest normalized snapshot from a provider. Simulator transport owns discovery, subscriptions, connection health and reconnection. The X-Plane adapter validates native types and converts units. Unknown or invalid fields have no numeric substitute. Snapshot age uses a monotonic clock. Simulator UTC remains a separate time-of-day field with no inferred date or year.

The installed FlightFactor script owns the native FMC display stream. The Lua WebSocket owns key events and a half-second bridge probe. Bundling optional datarefs into either subscription would couple telemetry to the hardware lifetime and its failure paths. A native subscription request is all-or-nothing, and changing telemetry streams can publish up to 10 Hz. A separate read-only local connection per enabled owning runtime therefore isolates telemetry failures and load from both critical subscriptions and also lets SoftCDU run without the stock FlightFactor script or Lua. The captain owns the integrated telemetry client. Secondary displays and offline fixture modes open no native telemetry connection.

Use a filtered REST discovery GET per connection and one batched WebSocket subscription. Native IDs are scoped to the simulator lifetime. The first update contains the baseline values and later updates are sparse. Merge only the selected datarefs, coalesce normalized snapshots at about 1 Hz, and keep a single current snapshot. Use changes to the native simulator uptime as an independent indication of simulation data delivery. A ping response alone cannot validate telemetry values. X-Plane pause and replay are explicit states. Identity changes, flight-clock resets and detected discontinuities invalidate the baseline before reading fresh values. [Laminar Web API](https://developer.x-plane.com/article/x-plane-web-api/)

## Mapping basis

Use the Laminar native catalog names, units, metadata and descriptions. Aircraft-local `wind_now` and ambient-temperature fields take precedence over layer, station and cockpit indications. Geometric MSL elevation stays separate from pressure altitude. Convert native SI speed, altitude and engine flow into the shared field units. Aircraft identity is the simulator-relative ACF path. No aircraft-specific overrides have been selected. [Laminar native dataref catalog](https://developer.x-plane.com/datarefs/)

MSFS SimVars can inform a later adapter. The current API and candidate mappings confer no tested compatibility. [Microsoft SimVars index](https://docs.flightsimulator.com/html/Programming_Tools/SimVars/Simulation_Variables.htm)

### Native mapping matrix

The following mappings are documented native candidates and exercised with synthetic Web API frames. FlightFactor 757/767, other aircraft, and specific simulator builds require operator verification. No aircraft-specific overrides are installed. A fallback is selected only during metadata discovery when the primary with the expected type is unavailable. A primary that supplies invalid values is shown as invalid. Every scalar is validated after conversion, and flight data remains partial when individual fields are unavailable. [Laminar native dataref catalog](https://developer.x-plane.com/datarefs/) · [Web API schema and native wire types](https://developer.x-plane.com/article/x-plane-web-api/)

| Normalized field and units | X-Plane dataref | Native type, units and conversion | Candidate Microsoft SimVar |
| --- | --- | --- | --- |
| `aircraft_id`, simulator identifier | `sim/aircraft/view/acf_relative_path` | Byte string, base64 on wire. Decode the simulator-relative ACF path. CDU shows the filename | TITLE, aircraft title only |
| `icao_type`, identifier | `sim/aircraft/view/acf_ICAO` | Byte string, base64. Decode, trim and uppercase the author-entered type | ATC TYPE, candidate advisory metadata |
| `latitude_deg`, decimal degrees | `sim/flightmodel/position/latitude` | Double, degrees. Signed north positive | PLANE LATITUDE |
| `longitude_deg`, decimal degrees | `sim/flightmodel/position/longitude` | Double, degrees. Signed east positive | PLANE LONGITUDE |
| `altitude_msl_ft`, feet MSL | `sim/flightmodel/position/elevation` | Double, metres MSL ÷ 0.3048 | PLANE ALTITUDE |
| `ground_speed_kt`, knots | `sim/flightmodel2/position/groundspeed` | Float, m/s × 3600 ÷ 1852 | GROUND VELOCITY |
| `true_airspeed_kt`, knots | `sim/flightmodel2/position/true_airspeed` | Float, m/s × 3600 ÷ 1852 | AIRSPEED TRUE |
| `mach`, ratio | `sim/flightmodel/misc/machno` | Float, dimensionless Mach | AIRSPEED MACH |
| `on_ground`, boolean | `sim/flightmodel/failures/onground_any` | Int, 0/1 native ground contact. Only this ground-contact field is used from that namespace | SIM ON GROUND |
| `parking_brake`, 0–1 | `sim/cockpit2/controls/parking_brake_ratio` or `sim/flightmodel/controls/parkbrake` | Float, ratio. Primary represents requested parking brake | BRAKE PARKING POSITION |
| `engine_running`, per-engine booleans | `sim/flightmodel/engine/ENGN_running` or `sim/flightmodel2/engines/engine_is_burning_fuel` | Int array, 0/1. Installed engine count selects active indices. PAC-ACARS uses the primary mapping. Runtime-invalid primary values remain invalid | GENERAL ENG COMBUSTION, indexed |
| `beacon_on`, boolean | `sim/cockpit2/switches/beacon_on` or `sim/cockpit/electrical/beacon_lights_on` | Int, 0/1. Primary is the beacon switch. Legacy beacon light signal is a discovery fallback | LIGHT BEACON |
| `engine_count`, count | `sim/aircraft/engine/acf_num_engines` | Int, 0–16 | NUMBER OF ENGINES |
| `fuel_kg`, kilograms | `sim/flightmodel/weight/m_fuel_total` | Float, kg total | FUEL TOTAL QUANTITY WEIGHT |
| `gross_weight_kg`, kilograms | `sim/flightmodel/weight/m_total` | Float, kg total | TOTAL WEIGHT |
| `oat_c`, Celsius | `sim/weather/aircraft/temperature_ambient_deg_c` or `sim/weather/temperature_ambient_c` | Float, ambient °C at aircraft altitude | AMBIENT TEMPERATURE |
| `wind_from_true_deg`, degrees true | `sim/weather/aircraft/wind_now_direction_degt` or `sim/weather/wind_direction_degt` | Float, local wind-from direction clockwise from true north. Normalize 360 to 0 | AMBIENT WIND DIRECTION |
| `wind_speed_kt`, knots | `sim/weather/aircraft/wind_now_speed_msc` or `sim/weather/wind_speed_kt` | Float, m/s × 3600 ÷ 1852 for both, including the misleading legacy suffix | AMBIENT WIND VELOCITY |
| `paused`, boolean | `sim/time/paused` | Int, 0/1 | — |
| `replay`, boolean | `sim/time/is_in_replay` | Int, 0/1 | — |
| `utc_seconds`, seconds since UTC midnight | `sim/time/zulu_time_sec` | Float, simulator seconds since UTC midnight. The shared field carries no date | — |
| `vertical_speed_fpm`, ft/min | `sim/flightmodel/position/vh_ind_fpm` | Float, signed ft/min | VERTICAL SPEED |
| `engine_fuel_flow_kgph`, kg/h per engine | `sim/cockpit2/engine/indicators/fuel_flow_kg_sec` or `sim/flightmodel/engine/ENGN_FF_` | Float array, kg/s × 3600 for each active index | ENG FUEL FLOW PPH, indexed and converted from lb/h |
| `indicated_airspeed_kt`, knots | `sim/flightmodel/position/indicated_airspeed` | Float, KIAS | AIRSPEED INDICATED |
| `pressure_altitude_ft`, feet | `sim/flightmodel2/position/pressure_altitude` | Double, feet in the standard atmosphere | — |
| `simulation_rate`, ratio | `sim/time/sim_speed` | Int, requested real-time multiplier. 0 can mean paused. Use the explicit pause flag | — |
| Transport context only | `sim/time/total_running_time_sec`, `sim/time/total_flight_time_sec` | Float seconds. Uptime supports sparse stream liveness. A flight-clock reset helps detect reload | — |

The Microsoft column lists documented candidates, with native differences in units, indexing or semantics to verify before a future adapter. Microsoft describes generalized environmental and aircraft SimVars separately. [Microsoft aircraft SimVars](https://docs.flightsimulator.com/html/Programming_Tools/SimVars/Simulation_Variables.htm) · [Microsoft environmental and simulation state variables](https://docs.flightsimulator.com/html/Programming_Tools/SimVars/Miscellaneous_Variables.htm)

### Snapshot quality and lifecycle

A provider exposes a single immutable snapshot per read. Each field reports **VALID**, **UNSUPPORTED** (no matching native discovery entry), **MISSING** (no sample or required engine count), **INVALID** (bad type, range or array) or **STALE** (expired previously valid sample). **UNAVAILABLE** accompanies a disabled provider or a context with no current baseline. Unavailable values carry no operational number. Engine arrays require a verified count and at least that many elements. Unused padding is ignored. For actual zero fuel, speed, or coordinates, the value is explicitly valid.

The timestamp is monotonic and publication is approximately 1 Hz. With a healthy sparse stream, a native uptime update is sufficient to retain unchanged subscribed values. Four seconds without usable native updates triggers a refresh. Connection recovery uses a new discovery and full baseline. Connection state and pause and replay indications describe the current snapshot. Replay values are recorded simulation values presented as **REPLAY** diagnostics. OOOI accepts connected operational samples with explicit pause/replay flags and the required valid fields. It clears transient detection across telemetry gaps.

Reference changes, a backward native reset clock, replay transitions and large time or position discontinuities invalidate the sparse cache. The next baseline starts a fresh context. A same-ACF reload with no observable flight-clock reset, time or position jump cannot be distinguished from regular native updates by this API. A simulator or plug-in that supplies plausible but incorrect native values requires operator comparison. The adapter also cannot infer an unfilled parameter solely from a valid numeric zero, so compare native/aircraft behavior especially for brake, ground contact and the engine array. Pause and replay update behavior and true-north wind semantics require confirmation in the reference installation.

Availability and aircraft-context events enter the existing communications journal when a terminal owns it. Telemetry samples, positions, fuel, aircraft paths and dataref payloads remain outside the journal. The existing 1 MiB per file, 2 MiB combined and 64 KiB pending limits apply. [Journal lifecycle and privacy](COMMS_JOURNAL.md)

### Deferred acquisition and reporting

The provider covers the required and recommended fields. Optional tail identifiers and wheel-level corroboration remain deferred. Doors, failure flags, EICAS and detailed systems are outside this release. OOOI uses brake, movement, beacon, ground contact and verified propulsion engine state. A single normalized beacon field adds one native subscription when supported. The lifecycle opens no simulator connection. Airline profiles can describe eligible reports within explicit user authorization. [OOOI specification](OOOI.md) The telemetry enable setting controls acquisition only. It carries no reporting authorization.

## Discovery with partial native support

An ordinary connection performs one filtered GET for the selected names. A successful response is authoritative for discovery and may contain only a subset. Laminar documents exact-name filters combined with OR and an `invalid_dataref_name` 404 before loading the first flight. A filtered 404 alone is ambiguous when some names are absent. OpenCMU then issues one unfiltered GET for metadata only, capped at 4 MiB, and retains only matching names. An empty unfiltered catalog identifies the no-flight case. A nonempty catalog with no matching fields leaves the requested telemetry unsupported. A failed fallback remains a discovery error. There is no per-dataref retry or continuous REST polling. Check mixed-name behavior and preflight availability on the installed X-Plane version. [Laminar Web API](https://developer.x-plane.com/article/x-plane-web-api/#list-datarefs)

## Optional native landing capture

With telemetry enabled, set the private `telemetry.landing_capture` boolean to true and restart to test capture. It defaults to false. Ordinary normalized telemetry publication remains approximately 1 Hz. Capture consumes only received frames from the same sparse WebSocket stream, at up to the native 10 Hz. It adds three native subscriptions. Existing contact, speed, UTC, position, weight and fuel readings are reused. The air data and environment fields in routine telemetry remain independent of capture.

| Normalized field | Native dataref | Type and conversion |
| --- | --- | --- |
| `raw_vertical_speed_fpm` | `sim/flightmodel/position/local_vy` | Float, local OpenGL Y velocity in m/s × 60 ÷ 0.3048. Signed positive along local +Y |
| `normal_g` | `sim/flightmodel/forces/g_nrml` | Float, total normal load in multiples of G. Preserve the published sign |
| `agl_ft` | `sim/flightmodel/position/y_agl` | Float, geometric metres AGL ÷ 0.3048 |

The raw Y component and indicated `vertical_speed_fpm` are distinct. Local +Y points up at the simulator reference point. It can diverge from the local geodetic vertical away from that point. Confirm raw and displayed flight-model behavior on the reference aircraft. The three mappings are documented native candidates exercised offline. [Laminar native dataref catalog](https://developer.x-plane.com/datarefs/) · [Laminar OpenGL coordinate frames](https://developer.x-plane.com/article/screencoordinates/)

The rolling window arms on known airborne contact state at or below 500 ft AGL with explicit unpaused and non-replay flags. It retains up to five seconds of observations, with a strict 50-sample ceiling. The first explicit ground-contact transition preserves the recent airborne samples and reserves up to ten further received observations within one second. A subsequent airborne sample within that window is an observation of the flag, with no bounce count assigned. The window is hidden when expired and released on the next frame, stall or invalidation. Pause, replay, stale data, context changes and detected discontinuities invalidate it. At accelerated time the observation interval still uses local monotonic receipt time. Simulator UTC and the reported rate remain separate.

Each observation carries a receipt time, field validity and a flag per field showing whether that value appeared in the current frame. Values inherited from the sparse cache keep their provenance. Context is shared by the window. Unsupported and invalid core measurements stay explicit, and contact capture can still proceed when the velocity or acceleration reading is unavailable. Development verification includes subsecond contact and acceleration, a variable-interval bounce sequence and a full-buffer case. The journal keeps only existing significant telemetry lifecycle events.

### Future measurement and reports

Use the first observed contact and its sample interval, the last valid airborne raw vertical velocity, the normal acceleration on the available contact frame, and the highest observed normal load in the defined window as distinct measurements. Later consumers should use actual receipt intervals and update flags, including uncertainty when contact or load was inherited. Native cadence, transport delay, aircraft modeling and different observation windows limit comparisons between tracking clients. A brief load spike between frames may be unobserved. There is no interpolation, exact touchdown time, instantaneous peak inference or numerical equivalence claim. [Native sparse update behavior](https://developer.x-plane.com/article/x-plane-web-api/#subscribe-to-dataref-value-updates)

Prospective core reports can summarize UTC, position, raw touchdown vertical speed, observed peak normal load, ground and indicated airspeed, landing weight and remaining fuel. Airline-specific extensions may add pitch and bank, heading and track, OAT and wind, flap and spoiler deployment, axial and lateral loads, verified bounce count and per-engine N1, N2, EPR or reverser deployment. Use incremental peaks and timestamps if later work needs reverser-window engine maxima or rollout events. Wheel, braking, distance, thrust, score, exceedance and FOQA-style analysis stay deferred. Actual signed thrust would require a separately validated mapping. Reverser travel alone carries no reverse-thrust magnitude.

## Aircraft definitions

Private aircraft definitions select native-dataref replacements by exact simulator-relative ACF path with case and slash normalization. Matching ICAO type alone would also match aircraft from other vendors. An active definition replaces only the selected fields. One fresh baseline is requested when the mapping changes. Unaffected fields continue using the native map. A configured dataref whose advertised type is missing or incompatible reads unsupported. A malformed field is ignored and reported in diagnostics. The following example names a synthetic fixture and demonstrates a per-engine ratio conversion.

```json
{
  "telemetry": {
    "enabled": true,
    "landing_capture": false,
    "aircraft_definitions": [
      {
        "acf_path": "Aircraft/Training/Example.acf",
        "fields": {
          "engine_n1_pct": {
            "dataref": "training/engine/n1_ratio",
            "type": "float_array",
            "native_unit": "ratio",
            "unit": "percent",
            "first_index": 0,
            "limitations": "Synthetic example. Confirm semantics and indexing in the aircraft."
          }
        }
      }
    ]
  }
}
```

Use `int`, `float`, `double`, `int_array` or `float_array` as appropriate for the target. The target determines the normalized unit and permitted type. The converter supports explicit matching units and a small set of linear unit pairs, including SI speed and altitude, fuel mass and flow, and ratios to percent. A per-engine `first_index` defaults to zero and skips leading entries when needed. The adapter then takes exactly the verified engine count from the available array. An incomplete or invalid array is unavailable as a usable value. Identity, pause, replay and simulator context controls retain their native sources. Landing-only overrides enter discovery only with landing capture enabled.

Laminar documents `sim/flightmodel2/engines/N1_percent` and `N2_percent` under the same namespace as per-engine percentage fields. FlightFactor 757/767 may recalculate these indications independently. N1 and N2 are unavailable by default, including on FlightFactor, and acquire values only through an explicit aircraft definition. Operator-supplied DataRefTool evidence will determine verified FlightFactor overrides. Optional EPR, throttle and reverser subscription defaults remain deferred pending representative aircraft evidence and airline requirements. OAT and wind continue in routine telemetry. [Laminar per-engine native mappings](https://developer.x-plane.com/datarefs/)

Aircraft definitions describe origins, units and indexing. Future airline operations profiles will request report categories, required fields, capture need, intervals, formats and recipients. A basic landing report can therefore use core observations without extended engine or rollout data. User configuration controls whether collection is active and whether reporting is authorized. Airline profiles cannot authorize transmissions over a user's decision. The only new user-facing acquisition control in this refinement is opt-in landing capture.
