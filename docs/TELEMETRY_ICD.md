# Aircraft telemetry interface

OpenCMU v0.9.0 acquires read-only simulation telemetry. X-Plane 12.1.1 or later is the initial native target. FlightFactor 757/767 with the MobiFlight captain PFP-4 remains the reference installation. Mapping verification against an actual aircraft is a separate acceptance step.

## Architecture and transport assessment

Shared consumers read the latest normalized snapshot from a provider. Simulator transport owns discovery, subscriptions, connection health and reconnection. The X-Plane adapter validates native types and converts units. Unknown or invalid fields have no numeric substitute. Snapshot age uses a monotonic clock. Simulator UTC remains a separate time-of-day field with no inferred date or year.

The installed FlightFactor script owns the native FMC display stream. The Lua WebSocket owns key events and a half-second bridge probe. Bundling optional datarefs into either subscription would couple telemetry to the hardware lifetime and its failure paths. A native subscription request is all-or-nothing, and changing telemetry streams can publish up to 10 Hz. A separate read-only local connection per enabled owning runtime therefore isolates telemetry failures and load from both critical subscriptions and also lets SoftCDU run without the stock FlightFactor script or Lua. The captain owns the integrated telemetry client. Secondary displays and offline fixture modes open no native telemetry connection.

Use a filtered REST discovery GET per connection and one batched WebSocket subscription. Native IDs are scoped to the simulator lifetime. The first update contains the baseline values and later updates are sparse. Merge only the selected datarefs, coalesce normalized snapshots at about 1 Hz, and keep a single current snapshot. Use changes to the native simulator uptime as an independent indication of simulation data delivery. A ping response alone cannot validate telemetry values. X-Plane pause and replay are explicit states. Identity changes, flight-clock resets and detected discontinuities invalidate the baseline before reading fresh values. [Laminar Web API](https://developer.x-plane.com/article/x-plane-web-api/)

## Mapping basis

Use the Laminar native catalog names, units, metadata and descriptions. Aircraft-local `wind_now` and ambient-temperature fields take precedence over layer, station and cockpit indications. Geometric MSL elevation stays separate from pressure altitude. Convert native SI speed, altitude and engine flow into the shared field units. Aircraft identity is the simulator-relative ACF path. No aircraft-specific overrides have been selected. [Laminar native dataref catalog](https://developer.x-plane.com/datarefs/)

MSFS SimVars can inform a later adapter. The current API and candidate mappings confer no tested compatibility. [Microsoft SimVars index](https://docs.flightsimulator.com/html/Programming_Tools/SimVars/Simulation_Variables.htm)
