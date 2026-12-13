# Avionics presentation architecture

One terminal session owns a profile and its navigation, scratchpad and review
state. The registry contains immutable, built-in Python definitions. The
profile selects labels, supported menu entries, LSK positions and destinations.
The system and ATC menu renderers and key handlers read the same items. AOC
menu routing and rendering share the same immutable lookup. Stateful request
entry, field transfer, choices, verification and error handling remain shared
controllers.

The default Pegasus preset exports the existing menus. The 747-400
preset reuses Boeing FANS entry and dialogue pages with its own ATC index,
archive placement and two-page FMC COMM menu. It retains access to the
shared OpenCMU company services. See the reference
limits and differences in the [747 comparison](747_PROFILE_COMPARISON.md).

## Configuration

```json
{
  "cdu": {
    "profile": "boeing-747-400",
    "atc_layout": "boeing-fans-747",
    "aoc_layout": "boeing-747-fmc"
  }
}
```

Only the profile is normally required. Legacy settings select
`boeing-757-767-pegasus`. The optional overrides must match the registered
components compatible with the selected preset. The registry rejects unrelated
or unknown layouts and uses Pegasus for that launch with a CONFIG diagnostic.
It preserves the saved file. Explicit preset selection saves atomically and
clears layout overrides, retaining other settings. Activation happens on
normal restart. Saving does not terminate, restart or initiate a connection.

## Capability and service ownership

| Source | Responsibility |
| --- | --- |
| Reference material | Documents avionics behavior and evidence limits |
| Presentation definition | Offers supported actions in a layout and identifies unavailable entries |
| Shared services and runtime state | Determine availability and readiness, validate input and guard transmission |
| Aircraft adapter and telemetry provider | Establish actual simulator aircraft identity, native FMC capability and engine count |
| Airline profile | Controls optional airline services and addressing |
| Transport and CPDLC catalog | Determine supported wire messages, pacing, response handling and isolation |
| Hardware integration | Delivers logical CDU frames and keys and manages the native FMC bridge |

A visible item grants no capability. ATC readiness and the message catalog
still gate preparation and transmission. Route loading, position reporting,
winds and forecasts that require native FMC data stay unavailable. Generic
weather and company services retain their existing interfaces. Profile
selection neither identifies an aircraft nor changes its telemetry, engine
count, hardware mappings, callsign, credentials, installed adapter or airline.

Each terminal can own independent presentation state in a later multiple-CDU
architecture. v0.9.3 keeps the existing service composition and ownership.
No additional poller, subscription, history writer or native adapter is
created by a profile selection.

## Adding a preset

Add a frozen definition based on reference evidence, reuse equivalent
components, and override only the presentation differences. Register compatible
components and maintain capability guards. Add representative atlas states
and compare normalized requests and wire packets with another preset. Add
native aircraft support separately if it is required. Keep executable
third-party profile loading outside the registry.
