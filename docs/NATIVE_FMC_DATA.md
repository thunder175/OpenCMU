# Native FMC data availability

Simulation-only source assessment for 0.9.5. No installed simulator build
or plugin was tested here. No new aircraft adapter or subscription.

| Aircraft and applicability | Interface and owner | Cadence | Sequencing, estimates and history |
|---|---|---|---|
| Shared X-Plane 12.1.1+ Web API target | Existing read-only [native telemetry](TELEMETRY_ICD.md) owned by the enabled runtime | Sparse stream with approximately 1 Hz publication, stale at 4 s | Kinematics and UTC time of day only. Clock has no date. Heading, track, selected and assigned altitude are absent from this snapshot |
| FlightFactor 757, installed revision unknown | Stock MobiFlight FMC display and captain key bridge. Aircraft owns route state | Display events, no verified route cadence | No supported route, predictions or ATA feed established. Require 757 plugin and installation evidence separately |
| FlightFactor 767, installed revision unknown | Same bridge boundary. 767 Rev 24 reference describes a particular installation | No verified route cadence | Cannot establish crossing altitude from present pressure altitude. Require separate 767 evidence |
| Sparky 747-400 XP12, source d7b75c0 | Aircraft XTLua FMS and ND strings. No OpenCMU Sparky adapter | Display calculation invoked from after_physics. No measured Web API availability or stable rate | Candidate LAST, TO, following fix and estimates. No verified sequenced crossing record |

[Laminar navigation SDK](https://developer.x-plane.com/sdk/XPLMNavigation/)
offers indexed route entries and a [destination index](https://developer.x-plane.com/sdk/XPLMGetDestinationFMSEntry/).
Those plugin interfaces do not establish synchronization with a custom FMC
or availability over the existing Python transport. The
[FlightFactor control guidance](https://forums.x-plane.org/forums/topic/336467-use-commands-instead-of-direct-datarefs/)
concerns controls. It supplies no read-only route contract.

Sparky [dataref declarations](https://github.com/mSparks43/747-400/blob/d7b75c000bd5afe9ecba7c7dbc8a8b7b76409e94/plugins/xtlua_keysystems/scripts/B747.68.xt.fms/B747.68.xt.fms.lua#L302-L313)
include last_waypoint, waypoint_ata, current_waypoint, waypoint_eta,
next_waypoint and next_waypoint_eta under laminar/B747/nd/.
[Update logic](https://github.com/mSparks43/747-400/blob/d7b75c000bd5afe9ecba7c7dbc8a8b7b76409e94/plugins/xtlua_keysystems/scripts/B747.68.xt.fms/B747.68.xt.fms.lua#L918-L995)
uses placeholders and assigns the previous displayed ETA to the ATA field
when the fix changes. Treat this as a display estimate until passage is
independently demonstrated. The [update call](https://github.com/mSparks43/747-400/blob/d7b75c000bd5afe9ecba7c7dbc8a8b7b76409e94/plugins/xtlua_keysystems/scripts/B747.68.xt.fms/B747.68.xt.fms.lua#L1202-L1268)
does not guarantee external publication on every frame.

Apply the [per-build test matrix](POSITION_DATA_REQUIREMENTS.md#native-evidence-required-before-expansion)
before accepting any source. Capture normal passage against a clock,
direct-to, discontinuity, manual sequencing, route edits, reload and
missing data on each installed aircraft. Keep crew fixes and estimates
manual. Do not derive waypoint names, historical fuel, time or assigned
clearance from an OFP, display scrape or a present observation.
