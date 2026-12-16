# Native FMC interface inventory and installation validation

| Aircraft | Version evidence and owner | Candidate and access limits |
|---|---|---|
| FlightFactor 757 | Installed aircraft, plugin and X-Plane builds unknown. FlightFactor owns custom FMC | Existing Lua captain key routing and MobiFlight display coexistence establish a presentation boundary. Obtain permitted 757 read-only dataref list or plugin interface contract. Route fields, units, cadence and invalid sentinels unknown |
| FlightFactor 767 | Installed builds unknown. FlightFactor owns custom FMC. Rev 24 is a manual revision | Independently obtain the 767 variant and plugin reference. Verify active route, MOD and prediction behavior on this installation. Stock display and PFP-4 routing provide comparison evidence only |
| Sparky 747-400 | Source revision d7b75c000bd5afe9ecba7c7dbc8a8b7b76409e94. Installed release and selected FMS unknown | Aircraft ND strings under laminar/B747/nd/ include last_waypoint, current_waypoint, next_waypoint, waypoint_eta and waypoint_ata. Source copies a previous displayed ETA on fix change. ATA requires independent passage evidence. Check placeholder strings, clock format and actual publication interval |

See the [pinned aircraft sources and FlightFactor reference limits](NATIVE_FMC_DATA.md). For all three, the existing read-only X-Plane Web API client can discover published datarefs and subscribe to changes. Discover per session. The SDK getter family provides entry count, destination entry index and entry information for the simulator FMS. A destination entry index identifies a navigation target and needs independent comparison with the active waypoint and destination airport. SDK calls require an in-process plugin. Assess existing published data first. Record any hidden or unsupported field as unavailable. [Web API](https://developer.x-plane.com/article/x-plane-web-api/) and [navigation SDK](https://developer.x-plane.com/sdk/XPLMNavigation/)

### Proposed collection utility

Operator selects a synthetic leg, aircraft variant, aircraft/plugin/simulator versions, FMS selection and a permitted list of exact candidate names. Discover these names on the local simulator and record availability, declared type, array index, units reference and owner. Capture changed values through the existing reader with monotonic receipt time, simulator UTC, context generation and operator event markers. Compare against timestamped LEGS/PROGRESS observations and the independent simulator clock. Report observed min/median/max change intervals and unchanged periods separately from transport cadence.

Proposed limits per trial are 15 minutes or 10 MiB, whichever comes first. Stop subscriptions at exit. Export only the build manifest, selected synthetic values, validity transitions, timing summary and operator annotations. Use read and subscribe operations only. Exclude credentials, full filesystem paths, manuals, private routes and aircraft source. Measure baseline traffic with collection off. Add a candidate subscription only when an identified field in the ICD lacks a verified source.

### Installation validation matrix

Run every row independently on FF757, FF767 and Sparky. All three installations await operator capture. Record aircraft-specific pass, fail or unavailable per field with evidence ID and independent reviewer.

| Operator scenario | Acceptance observation |
|---|---|
| Normal passage through two fixes | Identify active, following, then last in order. Compare observed crossing UTC with clock and route progression |
| Edit, cancel MOD, then edit and EXEC | Keep executed and proposed routes identifiable. Only EXEC promotes changed predictions |
| Direct-to and manual sequencing | Mark skipped fixes and manual advances separately from passage |
| Hold and repeated identifier | Distinguish successive occurrences using route leg and sequence |
| Discontinuity | Inhibit following fix or ETA across the gap until resolved |
| Pause, replay, interrupt and recover | Show invalidity and discard ambiguous transitions. Measure recovery cadence |
| Aircraft reload and successive legs with identical callsign | Rebind identifiers and reject prior route, predictions and events |

Operator supplies permitted interface documents, exact installed versions, synthetic route and redacted time-aligned observations. Record expected and actual values, units, invalid markers, route state and timing uncertainty per field. An independent observer repeats the transition before enabling a mapping on that build.

### MCP reconnaissance evidence

The version-pinned upstream client exposes the X-Plane v2 catalogue and current values. On codex-dev, Codex discovered all three permitted tools and read a synthetic integer value of 42 through both single and batch calls. Fixture name fixture/fmc/active belongs exclusively to the mock. The live discovery attempt encountered an unresolved simulator hostname. TCP to the supplied static address timed out. Simulator power, application state and LAN policy are undetermined.

| Priority and aircraft | Installed build, native name, type and value | Provenance and next observation |
|---|---|---|
| 1 FlightFactor 757 | Pending | Collect from its own installation and compare normal passage, MOD and EXEC |
| 2 FlightFactor 767 | Pending | Repeat on the 767 and record vendor/version-specific differences |
| 3 Sparky 747 | Pending | Recheck source-derived ND candidates above, including ETA copied to displayed ATA |

Empty per-aircraft manifest templates live under development/xplane-mcp/manifests in the source checkout. The synthetic integer and source-only names are excluded from verified mappings.
