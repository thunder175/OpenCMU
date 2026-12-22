# OpenCMU design history through v0.9.5

v0.9.8 adds build-gated aircraft route adapters to the existing telemetry
subscription and Local ATC POS RPT workflow. Passage history requires
independent event evidence; current values never backfill history.
The production registry remains empty pending installed evidence.
[Current assessment](docs/V098_ASSESSMENT.md).

This is the cumulative design record; earlier sections describe historical releases, not current availability. See README.md for current status and docs/INSTALL.md for current paths. The private MobiFlight project is excluded; tests use synthetic mapping fixtures.

## v0.9.5 offline oceanic work

Local ATC owns one frozen review and one volatile periodic agreement.
Both use the same normalized observations. A profile flag selects current
or crossing altitude. Existing publication callbacks and the SoftCDU loop
drive updates. Only manual confirmation creates a local history entry.
No new network encoding. [Assessment](docs/V095_ASSESSMENT.md).

## v0.9.4 shared Boeing scope

747/757/767 FANS, company communications and cockpit usability drive the
design. One typed catalog indexes stable DM identifiers. Its explicit live
subset retains the established family interface. Only VirtualATC prepares
the expanded synthetic elements. Both layouts share request entry and
verification. Synthetic report obligations belong to the active local
service and disappear at session close. Review state stays terminal-local.
No new worker, subscription, persistence writer or aircraft coupling is needed.

v0.9.5 evaluates ADS-C and oceanic communications. Network contracts require
independent endpoint evidence. Local simulations, manual position reports
and network surveillance have distinct lifecycles and indications. Optional
Proposed v0.9.6 assesses read-only native FMC data for the 747, 757 and 767. Collins presentation remains an optional future expansion.

## Reference implementation

OpenCMU is hardware-first and MobiFlight-centric. The FlightFactor 757/767 with a Winwing PFP-4 captain CDU is the primary integration reference. Native FMC coexistence, the existing hardware mapping, Lua routing, the bridge probe and the heartbeat define the physical integration contract. Changes to shared communications pages use that contract through the captain runtime. SoftCDU provides a complementary standalone terminal with the same communications logic, synthetic cockpit preview, and an offline development and validation surface.

## CDU human-machine interface design principle

Use these design authorities in priority order, within their respective scopes.

| Priority | Design authority |
| --- | --- |
| 1 | Honeywell Pegasus FMS documentation for CDU layout, prompts and interaction |
| 2 | Boeing 757/767 FCOM for system behavior and operational indications |
| 3 | BlueBird 757 documentation for ACARS/AOC implementation and presentation |
| 4 | Hoppie protocol requirements and corroborated simulation implementations |
| 5 | OpenCMU design principles where reference documentation is silent |

Actionable line-select key (LSK) prompts shall appear only when the associated function is available and appropriate to the current system state, unless the applicable reference documentation explicitly specifies otherwise.

Documented avionics presentation and interaction conventions take precedence over OpenCMU-specific interface preferences. Where the references are silent, favor minimal visual clutter, contextual actions, consistent navigation, and separation of operational information from engineering diagnostics.

Record each intentional deviation from the reference documentation with its supporting rationale in [PAGE_FIDELITY.md](docs/PAGE_FIDELITY.md).

For the v0.8.9 presentation review and subsequent CDU work, prioritize reference fidelity first, intuitive implementation second, and software convenience third.

## v0.8.9 shared runtime boundaries

| Boundary | Current implementation |
| --- | --- |
| Session and communications | `core/session.py` composes shared application state, communications services and airline functionality. `services/hoppie.py` owns the serialized ACARS transport. `services/live_atc.py` owns CPDLC session identity, dialogue correlation, delivery and authority transitions. |
| Operational and synthetic ATC | CDU pages consume the common operations in `services/atc_interface.py`. `services/atc_log.py` provides common record creation and reading. VirtualATC owns synthetic behavior and optional local disk history. |
| Page definitions and logical display | `core/cdu.py` coordinates scratchpad and navigation. `pages/` owns shared action eligibility and presentation. `display/renderer.py` emits the logical 24 × 14 frame. |
| Aircraft integration | `aircraft/` provides the FlightFactor stock loader and MENU presentation contract. The Lua router preserves the captain device routes and native FMC fallback. FlightFactor 757/767 remains the supported aircraft family. |
| Terminal integration | `interfaces/mobiflight.py` owns hardware publication and lifecycle. `interfaces/softcdu.py` owns Tk UI, desktop keys and standalone lifecycle. Both hand off logical keys and render state to the shared session. |
| Airline and offline tooling | Airline profiles remain data and service definitions. `interfaces/development.py` composes offline fixtures and synthetic identities. |

Transport health, CPDLC recovery and hardware health remain distinct. A hardware bridge loss changes native routing and display eligibility. Only a network or dialogue event can invalidate a live CPDLC session. A successful poll restores transport, while old CPDLC dialogue actions require independent reconciliation. The live log can discard old reviewed and resolved entries while protocol replay and request correlation are retained within their safety limits. [Assessment and measurements](docs/V089_ASSESSMENT.md) · [Protocol evidence and limits](docs/HOPPIE_ICD.md)

## Runtime efficiency requirement

OpenCMU shall remain a lightweight, hardware-first aircraft communications application with minimal impact on its host environment. When operating within MobiFlight, OpenCMU shall avoid materially degrading MobiFlight performance, hardware responsiveness, simulator communication or native FMC functionality.

The MobiFlight captain installation is the primary reference. The shared runtime favors the standard library, the existing worker and event-driven publication. The diagnostic journal uses one event-driven storage writer so a slow filesystem never occupies the Hoppie executor or the MobiFlight event loop. The writer can outlive the bounded shutdown wait if storage stalls. Only significant events enter the journal. CDU rendering, key input, the heartbeat and display publication enqueue bounded in-memory data and read diagnostic counters. Existing ACARS review and private CONFIG saves still use their original local persistence paths. Physical performance acceptance requires the actual simulator and CDU. [Journal design and privacy](docs/COMMS_JOURNAL.md)

## Native-first aircraft telemetry

OpenCMU shall preferentially acquire aircraft telemetry through documented native simulator interfaces and standard simulation variables. Aircraft-specific datarefs, variables and adapters shall only be introduced where native simulator interfaces are unavailable, unreliable, insufficiently representative or incapable of providing required functionality.

Shared communications, airline reporting and future maintenance services consume normalized simulator-independent telemetry. Aircraft and terminal adapters own integration details. Acquisition is read-only and independent of avionics presentation and hardware routing. Missing telemetry is explicit and unrelated application functions continue. Acquisition and authorization to report aircraft data are separate. [Telemetry interface and evidence](docs/TELEMETRY_ICD.md)

The telemetry worker uses the existing native stream for both the approximately 1 Hz shared snapshot and opt-in temporary approach observations. The capture buffer exists only near a qualifying approach or just after contact. Aircraft definitions select limited mapped inputs by ACF path. Airline profiles describe optional progress reporting requirements. Operators control acquisition and reporting authorization independently. Detailed flight performance analysis belongs in airline ground-side software. [Capture, measurements and configuration](docs/TELEMETRY_ICD.md#optional-native-landing-capture)

## Shared flight lifecycle

The owning runtime feeds existing immutable snapshots to the lifecycle on publication. The flight service owns candidate timing, operational events, current-leg totals and manual correction. Both terminal adapters use the same flight log and CONFIG implementation. Secondary hardware terminal state shares the captain record while retaining its established native routing.

One private profile owns one bounded current or last completed record. File replacement happens through a coalesced writer on significant mutations. Recovery revalidates aircraft identity. The airline reporting service checks its policy and recipient-specific user permission and queues bounded, cumulative updates through the existing Hoppie worker. The durable attempt state and pacing guard prevent automatic retries of uncertain deliveries. [Lifecycle specification](docs/OOOI.md)

## Original design baseline — 0.6.5

For flight simulation only. One application, multiple terminals.

## Requirements
- Shared application and logical 24 × 14 display cells across hardware and SoftCDU.
- Pegasus visual standard; BlueBird-inspired airline menus. Original implementation.
- Physical and software interfaces own input capture, presentation, device management only.
- Use stock MF aircraft scripts unchanged. One display writer per physical CDU.
- FlyWithLua is replaceable transport, not application logic. Existing 16-slot protocol retained.
- Keep credentials and user data outside the replaceable application package.
- Offline by default; live communication explicitly selected. Verify TLS.
- Do not fabricate aircraft telemetry or advertise unavailable functionality as working.
- Future standalone hardware mode must not require an FMC.

## Implemented boundaries
`core/session.py`: common session construction, logical keys, mode, display and unread indication.
`core/cdu.py`: existing page controller and scratchpad behavior.
`core/keys.py`, `pages/catalog.py`: key mapping and page catalog.
`display/renderer.py`: common cell encoding and drawing primitives.
`services/hoppie.py`: asynchronous simulation-network backend.
`core/configuration.py`: local credential resolution.
`interfaces/softcdu.py`: Tkinter interface and offline test injection.
`interfaces/mobiflight.py`: single-writer display arbitration and native display consumption.
`interfaces/lua_bridge.py`: existing input transport.
`aircraft/flightfactor.py`: explicit stock script loading.

## Compatibility / limits
Existing captain-only hardware integration and mode codes 0/1/2 retained.
The SoftCDU runs without MobiFlight, X-Plane, FlyWithLua or websockets.
The MF interface still depends on its bundled websockets and stock aircraft script.
No additional hardware configuration changes. Application-level exceptions and
MF updates may still require remediation; this release does not guarantee failover.
No physical MSG indication or heartbeat changes in this release. Shared session
facade does not yet implement simultaneous terminals. Separate operating profiles
and per-domain page handlers are next-stage changes, not claimed complete.

## System-menu contract (0.7.2b, verified FF767 layout)
Standalone mode reserves 2L for ACARS, 3L for ATC, 4R for OpenCMU CONFIG. 1L, 5R and 6R remain blank.
6L is reserved for returning to the parent page. The CONFIG page currently
provides a functional LINK STATUS selection only. No future functions are advertised.
No FMC selection is displayed without a native FMC. The Python-only mode 3
is internal to the standalone terminal; the Lua protocol remains 0/1/2.
Integrated mode preserves FlightFactor 1L FMC including <ACT> and 5R SETTINGS. The overlay
helper in aircraft/flightfactor_menu.py consumes native 336-cell frames and
adds only ACARS/ATC/CONFIG cells when the expected layout is identified and the
target rows are blank. Stale injected-key routing must be suppressed, not
forwarded to the native FMC.
The integrated preview uses synthetic native frames; the native FMC and
SETTINGS destinations are explicitly labelled as not emulated. The actual
MobiFlight hardware adapter does not enable overlay or intercept keys yet.
A safe hardware router must own both press and release for 2L/3L/4R, preserve
native pass-through everywhere else (especially 1L and 5R), and fail closed on lost sync.
Captain native MENU diagnostic capture removes the scratchpad and writes only
local display cells. No network upload. The observed native title is MCDU MENU. The captured frame is a regression
fixture. Live exclusive routing still requires simulator validation.

## Local ATC test domain (0.7.0)
`pages/atc.py` owns local ATC page state, navigation, scratchpad field transfers
and display generation using the shared Frame renderer.
`services/virtual_atc.py` owns the local session, message identities, responses
and log. It has no network or simulator control dependency. Only DEMO is
accepted as a station. All ATC pages identify the local test scope. Existing
ACARS Hoppie functionality remains independently available.
The ATC log is in memory and reset on a new local session; no real ATC traffic
is generated. Both terminal adapters use the same CDU controller and ATC page
module. SoftCDU MSG aggregates ACARS and local ATC unread flags. No physical MSG
light change. Real aircraft integration and external protocol support are not
implemented. Reference: Honeywell Pegasus guide section 17, visual conventions
from figures 17-1, 17-20 and 17-21; local-only prompts and layouts are adaptations,
not exact reproductions or operational procedures.

## Local ATC refinements (0.7.1)
`services/atc_interface.py` defines the transport-independent local test contract.
The shared session injects the service into ATCPages; no new network behavior.
Historical sessions are read-only; pending items close on restart, message IDs
remain unique across the history, and archive entries carry date, flight and
session identity. Storage uses an atomic replacement; corrupt input is preserved
and reported. Persistence is opt-in in SoftCDU via --persist-atc, and enabled
for the hardware adapter in a separate file. Concurrent writers are unsupported.
Unread flags remain set until all pages are visited. Contextual ATC access opens
logon, a single outstanding message, the log, or index as appropriate. Test
scenario prompts and the archive are simulator adaptations, not exact Pegasus
features. Native menu, Lua routing and physical annunciator remain unchanged.

## Shared inbound message dispatch (0.7.2)
The existing Hoppie Link remains the sole owner of polling, request pacing,
credentials and network IO. `services/dispatcher.py` classifies received
records without interpreting unsupported message bodies. TELEX, INFO and
INFOREQ retain existing ACARS presentation and history; other kinds are
retained in a separate bounded, local diagnostic inbox. VirtualATC is not
a subscriber to external messages and cannot cause network sends. Outgoing
transport requests remain restricted to the existing ACARS functions.
The diagnostic inbox uses the same per-interface storage root as ACARS,
with atomic replacement and preservation of corrupt files. No migration
of prior ACARS records or concurrent writer support. This is a simulation
transport foundation, not external CPDLC support. No changes to page logic,
Lua interface, native menu overlay activation or physical annunciators.

## MobiFlight deployment boundary (0.7.2a)
MobiFlight recursively discovers Python files under Scripts and indexes their
basenames. Python packages with repeated __init__.py cannot reside there.
Keep the mapped launcher in Winwing; deploy the modular package to
%LOCALAPPDATA%\OpenCMU\runtime\opencmu. The launcher explicitly supplies
the external package search path and the stock-script directory. Certificate
lookup still supports the existing Winwing bundle. SoftCDU continues to use
its adjacent package. Never store backups containing .py files under Scripts.

### Physical MENU router alpha
Four captain keys (2L, 3L, 4R, MENU) are routed exclusively in Lua, independent of cached MobiFlight mode preconditions. Press and release are latched together. Native overlay is opt-in and requires Python frame matching plus a renewable Lua acknowledgment of exact native symbols. No raw dataref representation is assumed valid until checked. A stale verified lease suppresses ambiguous presses until expiry. Other hardware bindings remain unchanged. Physical CONFIG uses existing AOC bridge mode 2 with ordered event 93; physical MENU restores native MENU. This is not a complete process watchdog. See docs/INSTALL.md for physical test gate and rollback.

### 0.7.2b2 hardware feedback
CONFIG is a single ring event 93 selecting mode 2 and entering SYSTEM CONFIG. The native MENU handshake wakes on frame/bridge/display changes and retries acknowledgment after 50 ms while awaiting Lua verification. Ordinary lease renewal remains 250 ms. The native overlay is still opt-in and conditional on both native page recognition and a live lease. The actual simulator latency is not established by mock tests.

## 0.7.2c hardware status
The captain adapter publishes `opencmu/cdu/runtime_status`: zero if not ready, otherwise a changing positive token times two plus the shared unread flag. Lua derives `opencmu/cdu/msg_combined` by OR-ing native `war/main/53` (read-only) with a fresh OpenCMU unread flag. The captain physical MSG output has one writer in MobiFlight. A stale heartbeat resets mode to zero, removes overlay readiness, and blocks entering OpenCMU until a new heartbeat. This is key-mode recovery, not a process supervisor or independent display writer. Native data remains untouched. No change to Hoppie or local ATC transport.

## v0.7.3: mock ATC transport boundary

`MockNetworkATC` implements the existing ATC service contract using a separate in-process `MockServer` and synthetic `Envelope` records. The server owns its session token, queue and response ledger; the client owns local message IDs, display state and a session-scoped correlation table. Validated envelopes are acknowledged after recording; exact repeats are not displayed twice, and inconsistent or foreign-session records are rejected without acknowledgement. A response awaiting retry is locked to the same local message and response value. The server deduplicates identical retries after a simulated lost acknowledgement. Link outages do not end the session or affect ACARS; reconnection drains the queue. Ending the session requires the mock server to acknowledge termination. Mock-only controls exercise these paths via the shared ATC pages. They are not actual CPDLC protocol fields, and this implementation is not a network server or Hoppie adapter.

The mock service is selected only through the offline desktop launch option. It has no sockets, credentials, real station logons, automatic external traffic or persistent history. Ordinary ATC continues to use VirtualATC, including in live ACARS and physical hardware profiles. Existing network records still enter the isolated diagnostic inbox; they cannot enter the mock service. A real simulation-network adapter, protocol mapping, asynchronous network lifecycle, session resumption/timeout policy and KUSA interoperability remain future work. Hardware files from 0.7.2c are unchanged and physical MSG/watchdog acceptance remains separately pending unless confirmed by the user.

## 0.7.4 protocol boundary
The experimental cpdlc_codec.py handles data2 fields; cpdlc_lab.py consumes local Hoppie-format poll fixtures via the existing parse_response function. Other message kinds go to the ordinary dispatcher in demo mode. ProtocolLabATC is injected only by the opt-in SoftCDU lab profile. No live CPDLC route or outbound request is added. The previous virtual and mock service profiles remain available.

The mock peer controls are not pilot controls for actual stations. The session-end fixtures, response mapping and acknowledgement model remain provisional until verified with simulation-network documentation. Duplicate detection uses peer plus message ID for the lifetime of this local test service; real peers may reuse IDs, and late messages from a previous session require a validated policy. A lost local send acknowledgement locks sending until explicit lab reset; no automatic retry or implied remote confirmation. No structured clearance execution, handoff, real aviation use, or FMS uplink.

## 0.7.4a controlled-peer trial
The opt-in SoftCDU composition attaches LiveATC to the existing Link. The Link owns all HTTP requests and polling, with the CPDLC handler accepting only its fixed peer and current session. Other messages follow the existing dispatcher. The trial has independent local states, asynchronous send callbacks, no automatic responses, and no automatic retries. A server-success status means relayed, not acknowledged by a remote peer. A matching logon acceptance is required for ACTIVE. Explicit logoff is experimental; confirm at the peer. No KUSA, handoffs, free-text ATC or automatic aircraft control. One session per launch and no ID reuse during that session; peer ID reuse and old queued messages remain interoperability limitations. Hardware adapter is unchanged and still uses local-only ATC. See docs/LIVE_CPDLC_TRIAL.txt for scope and test procedure.

### KUSA logon probe (0.7.4b)
Separate temporary SoftCDU profile, one fixed peer. No automatic requests, clearance responses or handoffs. Unmatched or malformed hub replies are surfaced as inert diagnostic messages; strict correlation remains required for ACTIVE. Normal ACARS and controlled-peer trial remain available. See docs/KUSA_TRIAL.txt.

### v0.7.4c CPDLC session recovery and delivery status

- The serialized Hoppie Link still owns polling and all requests. When Link clears a connection, it informs the attached trial session. Open and standby uplinks become `STALE`, and the trial enters `RECOVERY REQUIRED`. ACARS can reconnect while the trial awaits review. A reconnect or delayed packet cannot revive the old trial, including under the original callsign. The current log remains readable.
- `LOGON RELAYED` records Hoppie's acceptance of the send. `LOGON ACCEPTED` requires a matching peer reply. The service indicator starts at `UNKNOWN`. For a controlled peer, a supported new response-required uplink provides evidence of `AVAILABLE` for this trial. Recognized informational unavailability notices set `UNAVAILABLE` for the rest of the trial and invalidate open responses. This heuristic does not verify general network service availability. KUSA has no response controls and does not infer availability from response attributes.
- The response log records `RELAYED` when Hoppie accepts the send. There is no wire-level confirmation of the peer's receipt. A relayed standby keeps the uplink open for a final response. An ambiguous send enters `UNCERTAIN` and blocks further CPDLC sends. No automatic retransmissions occur.
- Logoff progresses from `END SENDING` to `END RELAYED` on relay success. The operator can independently verify closure and record `PEER CLOSED`, or use RESET to record `LOCAL CLOSED` without claiming peer closure. Recovery after Link clears the connection uses local reset and a fresh identity on a new launch. The one-session-per-launch limit remains in effect.
- Offline ATC profiles, ordinary ACARS, and physical terminal routing retain their existing behavior. No live or physical validation was performed for this release.

### v0.7.4d physical CDU bridge and MENU handshake

- Python writes a changing nonce to `opencmu/cdu/bridge_probe` over local X-Plane REST. Lua echoes it via `opencmu/cdu/bridge_echo` on the same WebSocket subscription as the key ring. Python requires the exact current echo within one second of the write and normally probes again after 500 ms. A booting Lua instance replies negatively to the first probe and holds native routing until a second challenge. Bridge failure clears Python readiness and the overlay before socket teardown. The status publisher writes zero when the bridge is down. Lua also independently expires unattended probes and runtime heartbeat updates using its existing frame callbacks and coarse clock.
- `menu_lease` and `menu_ready` keep their existing names. A negative lease verifies the exact native MENU signature. Python publishes the enhanced frame through the single display writer. A positive lease can arm the selectors after the writer completes the send for that verification. Lua checks mode, liveness and native page identity again on press, and preserves the recipient of each held key until release. Native 1L FMC and 5R SETTINGS remain untouched.
- Once Lua verifies the native MENU, it reserves 2L, 3L and 4R and drops presses until the positive lease arms them. A press already held when verification starts keeps its original release route. Lua suppresses stale overlay presses until withdrawal or lease expiry. A short interval can remain between WebSocket transmission, Lua arming and the physical paint. A completed send cannot establish what is visible on the PFP-4 or detect a frozen display that still accepts data.
- Font and display writes have a one-second deadline. A failed send clears display readiness and the overlay before closing the socket. The single writer reconnects and sends the font and current frame again. The status publisher sends zero on display loss even after a fast reconnect, before publishing a new positive heartbeat. With no successful status write, Lua's heartbeat expiry remains the fallback. An idle display has no send deadline.
- `event_cursor` counts Lua publications across legacy `sequence` rollover. Existing `event01` through `event16` encodings are retained and their tail is preserved across rollover. Python waits for the cursor, sequence and required slot tags to agree before applying a batch. Reconnect adopts a baseline without replaying slots. A rollback of the lifetime cursor or a Lua boot echo forces revalidation. An overrun discards the stale batch.
- Offline mock timing with a native frame pending measured roughly 91 ms to send an urgent mode switch on v0.7.4c and under 1 ms on v0.7.4d. Ordinary native frames remained about 100 ms apart. The writer now wakes for an app-mode or overlay transition during the native throttle wait. These timings describe the test harness only.

### v0.7.5 experimental physical CPDLC

- The MobiFlight composition root attaches the existing `LiveATC` service only to the captain session when live ACARS and a valid `experimental_atc` profile are explicitly configured. Invalid experimental settings fall back to the local ATC service and leave the ACARS mode intact. The page controller, codec and session behavior remain shared with SoftCDU. The captain's single `Link` continues to own the request queue, dispatcher and polling.
- For controlled-peer tests, the configured peer is the sole allowed destination. The physical LOGON/STATUS page starts with a blank station field and requires entering that peer at 1L. The station is locked once the trial is queued. KUSA keeps a fixed station and disables responses. Neither profile enables automatic handoffs, retransmissions or FMC changes.
- The combined MSG continues to OR the native lamp with shared unread state. Switching pages or recovering a hardware-only bridge failure does not close the network session. Hoppie connection reset still retires the trial and invalidates pending uplinks before ACARS can reconnect. Relay acceptance, peer logon acceptance and inferred service availability retain separate indications.
- v0.7.4d Lua, mappings and watchdog behavior are retained. Offline tests exercise composed captain sessions with mocked Hoppie traffic and bridge transitions. Parked physical acceptance of the v0.7.4d foundation and v0.7.5 networked ATC is still pending.

### v0.7.6 structured requests in offline fixtures

SoftCDU DEMO, Mock ATC and Protocol Lab with station DEMO can open REQUEST from the shared ATC INDEX. The standalone live profiles, KUSA and the physical terminal retain their previous request capabilities. In Protocol Lab, the structured controls use an in-process fixture alongside the existing packet exercises. A structured send creates a local log entry without an encoded packet, transport send or additional poll.

| Page | Pegasus reference | Conceptual OpenCMU choices pending layout verification |
|---|---|---|
| ATC REQUEST index | Fig. 17-30 | First-release menu entries, row assignments and cancellation path |
| Altitude and speed | Figs. 17-31 and 17-32 | Single scratchpad field for each, abbreviated prompts and simulator input ranges |
| Route | Fig. 17-34 | Single short field for tokenized route text and simplified validation |
| Voice contact | Fig. 17-29 | A separate page for the current simulated station, followed by shared verification |
| Verification and outgoing history | Figs. 17-36 and 17-37 | Verify/send placement, simulation decision controls and correlation display |

These screens use the guide's title and line-select conventions. The layouts, request semantics and fixture responses are conceptual. They do not describe a supported external CPDLC format.

In a DEMO session, open ATC INDEX → REQUEST. Altitude accepts FL180–FL450 or 1,000–45,000 feet in whole hundreds. Speed accepts 100–400 knots or M.40–M.95. Route accepts up to 24 characters of space-separated, 2–5 character alphanumeric tokens containing at least one letter each. Voice uses the current simulated station and has no scratchpad field. Transfer entries with 1L, verify with 5R, then choose SEND or cancel with 6L.

Submitting records a pending downlink. Open that entry in the existing ATC log and select SIM ACCEPT or SIM REJECT to inject a fixture reply. The reply matches the request's local ID and current session, updates the downlink and creates an unread informational log entry. Only the current verified draft can be submitted, and another identical request is blocked while its first copy is pending. Session end or restart closes outstanding local requests. Archived log entries remain read-only.

The v0.7.4d bridge and watchdog and v0.7.5 physical captain CPDLC acceptance procedures remain outstanding. See docs/INSTALL.md.

### Native MENU lease acknowledgement correction

On the FF767/PFP-4, v0.7.6 physical feedback reported a blinking enhanced MENU and inactive selector keys while dedicated ATC and COMM worked. The original Python worker could advance the positive token after reading the previous negative acknowledgement. Lua requires the first positive token to match the verified negative token, so a later Lua frame could see only the newer, ineligible positive token. Python then withdrew the overlay, allowing the cycle to repeat.

The worker now keeps one outstanding token through verification, initial arming and renewal until the exact Lua readback arrives. Previous tokens and zero can be transient REST readbacks within the acknowledgement deadline. The worker renews negative verification while a frame is in flight, and uses the latest acknowledged negative token to arm after the writer reports send completion. Persistent acknowledgement loss revokes the overlay and backs off before a retry. Lua expires the previous lease before considering a late positive renewal. The independent runtime heartbeat and subscription probe still gate all OpenCMU input.

Python DEBUG logging records each request token and acknowledgement. INFO records verification, arming and withdrawal reasons. Lua logs reservation, arming, routed selectors and why reservation was cleared. Send completion still has no physical paint acknowledgement. During the transition, reserved selector presses can be dropped until armed.

The retest exposed a separate timing issue in the initial fix. The one-second REST PATCH and GET timeouts each applied to an individual operation, so a successful exchange could return an exact match after the 1.5-second retry budget. Python now writes a token once and polls readback without rewriting it. An exact matching acknowledgement can finish after the retry budget if less than 1.9 seconds have elapsed since PATCH began and the display, bridge, native page and publication ticket remain eligible. Readbacks use a fresh token and request an uncached GET. The 1.9-second budget stays below the earliest expiry of Lua's unchanged three-second, whole-second-clock lease. Mismatched readbacks stop retrying at 1.5 seconds. Python schedules renewal from the PATCH start, so a slow acknowledgement does not add another 250 ms before renewal. Lua still invalidates an expired lease even if a later renewal completes.

A later physical retest returned matching REST acknowledgements at 1.930 seconds. The MENU worker now sends the lease with the existing REST PATCH and receives `menu_ready` on the existing X-Plane dataref WebSocket. This removes the serial REST GET. The worker considers only matching subscription events received after PATCH starts, clears the cached value on disconnect, and retains the 1.9-second freshness limit and independent Lua watchdog. Subscribing to MENU readiness is optional for the input bridge so discovery of an older script does not affect basic ATC and COMM routing.

The PR #7 physical retest returned zero for positive tokens after successful negative verification. A healthy bridge probe alone cannot establish that the runtime heartbeat is still fresh or that Lua still sees the exact native MENU. A negative verification can also expire before a positive write reaches Lua. Python now runs probe writes independently of the WebSocket reader so an outstanding REST response cannot delay delivery of MENU or key updates. Probe, runtime heartbeat and MENU writes still use REST and can contend at X-Plane. DEBUG PATCH timings show the elapsed time for each operation. The offline contention fixture serializes writes and schedules Lua frames independently. Lua reports positive-token refusal at most once every two seconds, including the cause, tokens, lease ages, reservation, arming, runtime and native MENU state.

X-Plane's WebSocket `dataref_set_values` operation is listed as available in API v1 by the [community AsyncAPI specification](https://github.com/lyestarzalt/X-Plane-WebAPI-OpenAPI/blob/main/asyncapi.json). Its JSON schema describes numeric dataref IDs and correlated request results. Laminar's [official documentation](https://developer.x-plane.com/article/x-plane-web-api/) was inaccessible from the development environment. Switching the OpenCMU-owned writes to WebSocket is a candidate for a separate compatibility test on the installed X-Plane API. A write result would still require an independent Lua acknowledgement before arming. This patch retains REST writes, the existing lease deadlines, native fallback and display-send gating.

### v0.7.7 stabilization

Physical acceptance was reported on `171446d` with X-Plane 12, FlightFactor 767 and the Winwing PFP-4. It covered enhanced MENU stability, selector routing, native FMC and native fallback. This checkpoint retains the tested lease, Lua, bridge and heartbeat code. Separate live CPDLC acceptance remains outstanding.

The shared renderer replaces its header row and reserves room for the page count. The changed golden fixtures are limited to paginated ACARS headers. During review, ACARS history rewrites were identified as per-record work on the application loop. Inbound dispatch now writes once per received batch, preserving atomic replacement. ATC archive serialization remains synchronous and grows with retained history. Native display throttling and frame deduplication are retained.

### v0.8.0 SimBrief flight initialization

The shared runtime uses SimBrief's documented OFP fetch endpoint with a configured username or pilot ID. Only an explicit CDU fetch starts the bounded background request. An account-scoped local cache preserves the last successful OFP after fetch failures. Flight review, source-unit fuel and weights, and explicit adoption remain inside OpenCMU. The flight weather shortcuts use its existing METAR page.

API reference: https://developers.navigraph.com/docs/simbrief/fetching-ofp-data

### v0.8.1 airline operations

The airline profile is independent of aircraft adapters. The Pagani Air Cargo preset supplies PACLD and REQ LS. Optional dispatch, maintenance and operations recipients prefill their own generic editors. The existing link serializes loadsheet requests as TELEX. The current callsign and link mode scope the pending request. Inbound TELEX from the configured station can be reviewed as a candidate and explicitly marked received. OpenCMU retains the literal message in ACARS history and derives no weights or fuel from it. Send failures, a link reset or an operator ending the wait mark the request failed. Request state is local to the current runtime session.

### v0.8.1a flight-data and loadsheet scope

An actual manual change to the flight identity, origin, destination or alternate retires adopted fuel and weights. FUEL DATA reports stale until explicit re-adoption. The reviewed OFP and cache remain available. Loadsheet state and pending confirmation have a local scope token. Disconnect, reconnect and changes to flight identity or airports revoke that scope, while ACARS history retains the original messages. The send confirmation displays the configured station and full literal TELEX before queuing it. SimBrief and Hoppie use the same verified system trust and optional trusted CA bundle lookup.

### v0.8.2 manual CPDLC sessions

Manual is an opt-in, response-disabled LiveATC profile sharing the ACARS link and the same transport, dispatcher and pages as the fixed-peer profiles. The CDU confirms the requested four-character station and current flight identity. Display and hardware transport state is independent of the session. Relay acceptance, peer acceptance, availability evidence and uncertain delivery are distinct. Confirm remote closure independently after logoff relay or recovery. Local reset enters recovery and cannot unlock another manual logon. No automated handoff or retransmission occurs.

Each accepted send uses the existing experimental data2 codec. Outgoing message IDs monotonically advance within the existing 1–63 range throughout the launch, including across stations. No IDs are recycled and one is reserved for termination. A new logon starts a new local session, archives the previous records and clears the active correlation table. The archive identifies station, flight and local session. It is read-only and in memory. The current peer and flight gate all incoming packets. When revisiting a station during the same launch, only packets explicitly referencing the current logon ID can enter that session. Uncorrelated or old packets remain in the diagnostics inbox because the existing codec carries no independent session identifier. This policy can withhold valid unsolicited uplinks when a station is revisited. Use a fresh authorized flight identity after a restart to reduce risk from queued traffic. External interoperability and station availability remain unverified.

The Hoppie simulator API documents the relay transport. The 1–63 ceiling and no-reuse rule are OpenCMU compatibility safeguards for this experimental profile. They make no claim about remote ID reuse or session semantics. See https://www.hoppie.nl/acars/system/tech.html.

### v0.8.3 structured airline loadsheets

Format reference: Pagani Air Cargo's public source at [274575771a8d4c348ca4216dbf85fc0e026f12c7](https://github.com/joemcf09/pac-acars/tree/274575771a8d4c348ca4216dbf85fc0e026f12c7). Reviewed `hoppie.telex()` and `is_request()`, `app.uplink_loadsheet()` and `hoppie_watcher()`, and the meaning of `trip` from `dispatch.paperwork()`. The parser is independent and has no PAC runtime dependency. Fixtures are synthetic.

The airline profile selects the parser. The Link retains the literal TELEX in ACARS history, and the parser reads a separate normalized representation. Missing fields stay missing. Requests, replies, no-flight responses and unsupported formats are distinct. Only the latest recognized, associated, conflict-free and explicitly reviewed edition can be accepted. Receipt of a newer edition or an EDNO conflict never changes the previously accepted edition. Edition IDs are local to the current flight context. Structured edition state clears at flight or connection reset. Prior raw messages remain in ACARS history.

The CDU compares equivalent PAC and adopted OFP fields in source units, with explicit LB/KG conversion and PAC-minus-OFP differences. TIF is compared to SimBrief enroute burn because PAC's formatter sources it from trip fuel. PAC TOF and OFP block fuel have different definitions. Stale, absent or mismatched OFPs disable comparison. PAC-reported balance, trim and limits are displayed as text or source values. OpenCMU does not compute loading, trim or aircraft performance, and review and acceptance are local actions.

### v0.8.3a integrated stabilization

The CDU selects an edition from the last rendered page. If that edition has left the current scope or retention window, selection requires a fresh render. All summary pages must render for the selected edition before the REVIEWED action is offered. Acceptance uses a subsequent rendered confirmation and rechecks flight association, validity and edition conflicts. An incomplete or conflicting newer reply does not mask the latest valid edition. An older edition cannot replace an active acceptance.

The workflow keeps the accepted edition, latest valid edition, latest received TELEX and reply classification independent. It retains up to 24 structured editions per flight and connection, evicting the oldest received edition other than the active acceptance. ACARS raw history follows its existing retention rules. The parser validates the issue stamp in UTC and uses the nearest plausible year because PAC sends no year. At receipt it flags issues older than 24 hours or more than 15 minutes in the future for pilot verification. This is advisory because PAC does not supply the year and simulated flights can use a different date. Ambiguous aircraft identification is displayed without guessing a type or registration.

CPDLC station changes and peer closure leave adopted OFP and accepted loadsheet state intact. An ACARS connection reset or flight change still invalidates the loadsheet scope. Manual and KUSA response restrictions remain in force.

### v0.8.4 experimental external CPDLC response validation

The shared Link serializes Hoppie requests and uses its existing poll dispatcher for CPDLC, weather and TELEX. The declared relay reference remains the [Hoppie simulation API](https://www.hoppie.nl/acars/system/tech.html). Direct access to that reference returned HTTP 403 during this review. We cross-checked the form fields and mixed CPDLC/TELEX poll envelope against the open [VATSIM Italy simulation proxy implementation at 64cf4c3](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go) and reviewed OpenCMU's existing codec, controlled-peer profile and fixtures. Proxy code corroborates relay framing only. Neither source in this review independently establishes the full CPDLC message or dialogue semantics.

| Event | Meaning in OpenCMU |
|---|---|
| Transport acknowledgement | Hoppie's successful reply to the queued send. LOGON RELAYED, RELAYED and END RELAYED describe this event. |
| Logon acceptance | An expected informational acceptance from the configured peer referencing the current logon MIN. |
| Service availability | UNKNOWN after logon. AVAILABLE after an eligible response-attribute uplink. A recognized unavailable notice invalidates pending response actions for that session. |
| Message reception | The shared poller obtained a packet and OpenCMU accepted it for the current station, flight, session and reference. Pilot review is tracked separately. |
| Response delivery | OpenCMU marks a successful send RELAYED. Verify peer receipt separately. STANDBY stays pending after relay. A final relayed response disables further responses to that uplink. |
| Dialogue closure | In the validation profile, peer-closure reconciliation moves final relayed dialogues to CLOSED locally and unlocks subsequent logon. No generic remote dialogue-closure acknowledgement is recognized. |
| Uncertain delivery | An attempted send with no reliable result. Transmissions are blocked until independent reconciliation. No automatic retry. A guard cancellation before network I/O is NOT SENT. |

The new profile requires private configuration with an exact allowlist and declared peer consent. The OCMUT test callsign constraint is an OpenCMU namespace convention. The operator must independently verify ownership, consent and authorization. The configuration flag is no authentication mechanism. The profile accepts only messages with a positive peer MIN and an MRN matching the current logon MIN. This conservative correlation convention is specific to a cooperating validation endpoint. Unreferenced uplinks and packets referring to any other MIN go to diagnostics. Outbound responses use the existing controlled-peer data2 encoding with an N response attribute and the inbound MIN as MRN. WU permits WILCO, UNABLE and STANDBY. R permits ROGER and STANDBY. AN permits AFFIRM, NEGATIVE and STANDBY. Other attributes provide no response actions. These mappings and the peer's interpretation require actual coordinated interoperability testing.

EasyCPDLC-Modernized at [6e6d141](https://github.com/fresH229a/EasyCPDLC-Modernized/tree/6e6d141086cde345717d5c862be77b5cbcd43597) provides a second implementation reference. Its [reply encoder](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L28592-L28609) sends a new MIN, the uplink MIN as MRN, and N as the response attribute. Its [response selector](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L33660-L33702) confirms the WU, AN and R categories and uses the literal AFFIRMATIVE on the wire. OpenCMU keeps AFFIRM on the line-select key and shows AFFIRMATIVE on the confirmation page. Its [logoff builder](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L16029-L16035) uses N and a blank MRN. OpenCMU uses that form for live logoff and retains Y with a blank MRN for REQUEST LOGON. Form fields and POST encoding also agree. The reference includes unreferenced example uplinks, so a peer sending that form cannot drive responses in the strict validation profile. This was a source comparison only, with independent implementation and no reference code incorporated.

The received MIN distinguishes current dialogues. A byte-equivalent decoded repeat is ignored. A conflicting packet quarantines the affected pending dialogue and invalidates any confirmation. The same-session checks are repeated after the link pacing delay, before an exchange begins. A send already in progress cannot be recalled. Session reset or a failed poll invalidates response eligibility even if a later poll restores the link. Active and archived records are in memory. Message IDs are never reused within a launch and the existing range 1–63 reserves 63 for termination. The codec lacks a unique session identity across launches, so a fresh pilot callsign and coordinated queue handling are essential. Prior-session packets with other references cannot update a current dialogue.

Unsupported external functionality includes automatic handoff and data authority, arbitrary CPDLC message elements or free text, structured external requests, peer delivery receipts, generic remote closure receipts, and any FMC or aircraft action. A handoff or end notice asks the pilot to check with the peer. Offline structured requests and legacy profiles retain their existing behavior.

### v0.8.6 interface fidelity and airline configuration

A shared Python configuration index uses the existing CONFIG entry points. Unsupported aircraft, display and account edits are labeled unavailable. Airline settings are staged in the CDU, validated, confirmed and atomically saved outside active sessions. The running Session retains its configuration until restart. The persistence path preserves unknown keys and refuses malformed settings or a changed snapshot. It never reads or writes the credentials file.

The aircraft-independent registry uses the existing airline config object and supports generic, Pagani and custom profiles. Legacy address overrides infer services when none are declared. Custom parser selection is limited to the built-in PAC parser or raw TELEX. Templates prefill empty pilot drafts only. Portable profile files have an explicit allowlist of data fields and carry no response permissions.

The atlas invokes the shared renderer with deterministic clocks, synthetic records and an exchange function that fails if called. The fidelity matrix records source figure numbers, simplified behavior and unsupported controls. Section 17 of the supplied Pegasus excerpt is the ATC reference. The BlueBird guide was unavailable during the initial audit. The v0.8.6a reference follow-up records the subsequent comparison. Earlier operational and hardware acceptance requirements still apply.

### v0.8.6a desktop startup and consistency

Pagani settings resolve under the same registry defaults for legacy configuration, CDU selection and portable import. The default filing prefix is PGI. PAC is Pagani's internal website prefix. The prefix remains advisory and explicit overrides survive. The reference is Pagani's implementations of filing_icao, site_flight_number and atc_callsign at [9016ff2](https://github.com/joemcf09/pac-acars/blob/9016ff2ac20bf89d2fa0a90f59479259509346ae/app.py#L1251-L1284).

Shared CONFIG reviews before/after field values over several pages. Each page must render before SAVE. Switching out of CONFIG discards uncommitted edits. A saved profile applies on restart, while the current session retains its active snapshot. Save uses the existing active-session and configuration conflict guards.

The desktop startup selector always defaults to Development Lab. Transport and fixture airline preferences are the only remembered selector values. Live is a launch-time choice and requires consent before credential access. Opening the application never connects it. Configuration uses the same CDU and save path, and the desktop Session menu returns to startup.

The Development Lab composes Local ATC, Mock ATC, Protocol Lab or the existing response-validation stack with a fixture exchange. Synthetic SimBrief uses the same normalization, review and adopt flow with a temporary cache and no private account. A lab reset recreates runtime state without touching private settings or history. The response-validation mock marks its link OFFLINE FIXTURE and exercises the real queue, parser, dispatch and recovery transitions. The optional scenario menu is desktop-only and absent from live sessions. Simulated station closure still requires the appropriate CDU confirmation.

The release explicitly includes Start_OpenCMU.bat and excludes the historical desktop wrappers. The atlas has local category and state filters, search and per-frame links. Automatic v0.8.5 handoffs were deferred. Existing hardware transport, native FMC routing and live CPDLC permissions remain unchanged.

### AOC reference follow-up

The supplied BlueBird 757 ACARS User and Training Guide v1.01 supplements the Pegasus Section 17 review. BlueBird figures 03–04 inform the aligned ACARS message list and review header. Figure 39 informs the placement of the fixed weather source and single-report indication. The matrices and atlas record other applicable figures and intentional deviations. The underlying weather, TELEX, loadsheet, SimBrief and CPDLC behavior keeps its existing scope.

### v0.8.7 weather services

The shared weather manager normalizes provider output, selects applicable arrival/departure or combined reports, rechecks freshness at selection, and preserves raw text with provenance in ACARS history. Real-world candidates must cover the airport. AUTO tries VATSIM first and reports an unverified absence after provider errors. Explicit historical review requires a named source. Reception, source update and retrieval never substitute for issue time. METAR is a separate user-initiated product.

The Link owns a connection epoch and binds every weather action to the queued context. Weather failures leave the ACARS and CPDLC sessions intact. Bounded provider calls run asynchronously on the existing request path. No new Hoppie poller or automatic FMC behavior is involved. The desktop explicitly injects offline providers even for the validation mock, whose internal Link mode is live for protocol testing.

See [weather providers](docs/WEATHER_PROVIDERS.md) for the observed atis.info contract, the coverage opt-in, unsupported live ATIS.guru access, and the remaining first-party verification gaps.

### v0.8.7a weather interoperability

A successful Hoppie ATIS response supplies a live VATSIM source. A missing date remains unknown issuance age. The weather manager can use applicable date-free VATSIM reports and labels the age explicitly. Real-world unknown age requires the saved opt-in and cannot override an excessive known age. Neither source reception, provider update nor retrieval time establishes issuance. Historical requests remain explicit.

An airport query that produces directional identifiers can trigger one serialized request for the unique matching arrival or departure station. Other validated choices appear on the CDU. The displayed station list and last status are bound to the full request and the active connection epoch. A pilot station choice invokes only VATSIM. See [provider evidence](docs/WEATHER_PROVIDERS.md) for directional selector corroboration and remaining live uncertainties.


### v0.8.7b weather interoperability

Use an ATIS-only decoder at the Hoppie HTTP boundary. It validates response envelopes, separates an exact matching request echo, and preserves the original bulletin inside the framing. The ATIS provider distinguishes verified no data, a validated station list, malformed content, relay or transport error, and authentication failure. An airport lookup can follow verified no data with one request for each applicable directional selector, or resolve a uniquely identified direction in a station list. The existing Link queue, pacing and connection guard apply to each request. A selector used after no data is recorded separately when the relay has not confirmed the station identifier.

Provider registration separates operator enablement from supported access. An airport-specific lookup determines whether a provider can return data. An empty result leaves coverage unknown unless the provider supplies evidence about its geographic coverage. A short bounded cache stores real-world report and availability results and the manager rechecks issue age at selection. Legacy airport lists confer no provider-level authorization. ATIS.info and ATIS.guru retain their access gates. The CDU exposes per-provider results, and optional bounded diagnostics capture redacted ATIS wire framing and normalized outcomes. See the [weather provider evidence and acceptance limits](docs/WEATHER_PROVIDERS.md).

### v0.8.7c directional weather interoperability

The initial one-direction bulletin seeds the result. The shared Hoppie worker requests only a missing direction applicable to the pilot's choice. A usable combined reply ends directional resolution. The limit remains one plain request and up to one request per direction, with the existing pacing and connection guard.

Provider summaries and individual selector outcomes serve different purposes. An arrival report can remain usable when the departure request times out. The overall request shows PARTIAL ATIS and the selector outcomes retain both OK and TIMEOUT. The CDU shows those outcomes under ATIS SOURCES and retains them alongside the original bulletin in inbox history. The provider configuration page derives its live access labels from the staged preference and registered capability. Saving and restarting are still required to apply the preference.

### v0.8.7f D-ATIS selection

For a directional preference, the manager prefers a usable report of that direction within the source and accepts eligible general ATIS. The original classification remains available in inbox metadata. A usable general bulletin ends directional resolution, while an explicitly opposite-direction reply can trigger the existing bounded request for the preferred direction. Freshness is evaluated before a bulletin can satisfy the lookup.

The request page shows DEP, ARR and the OpenCMU BOTH option at 2L. Durable freshness policy remains in WEATHER CONFIG. When the pilot selects a named source, the request page offers a temporary historical lookup. The WEATHER menu reopens the latest D-ATIS for the current flight through the existing ACARS review.

The D-ATIS request page shows the lookup status and errors in the scratchpad. It offers STATIONS only when the active request requires a pilot selection. CONFIG → DIAGNOSTICS reads the last lookup in the current connection and shows its provider summary and selector outcomes. WEATHER opens the separate METAR request page.


### v0.8.7g weather scope reduction

Use three source categories and two direction preferences. A valid common VATSIM bulletin completes the lookup regardless of issuance age or missing timestamps. A no-data or opposite-direction reply can trigger one preferred-direction query. The real-world provider capability gate and fixed freshness checks apply to real-world sources.

The shared weather decoder removes Hoppie framing before saving METAR, TAF and D-ATIS in ACARS history. Review renders the raw bulletin with receipt time, product and review status. Transport and provenance metadata remain stored separately. This is the final weather feature milestone before v0.8.8.

ACARS review stores unread and fully reviewed as separate history flags. Received messages start NEW, become OLD on explicit open and become VIEWED when the operator reaches the final page. An opened multipage record with no saved review flag shows OPENED until the final page is reached. Rendering leaves both flags alone. VIEWED records local review progress.

On the D-ATIS request page, the scratchpad notification is dismissible independently of the retained lookup outcome. The pending notification gives way to the result, and each request can notify again. CLR reveals any typed entry underneath. The retained outcome still drives contextual station selection and CONFIG diagnostics.

### v0.8.8 CPDLC interoperability assessment

SoftCDU and the captain terminal reuse LiveATC, the existing data2 codec, and the shared Link queue and poll path. The new Live CPDLC selection uses the existing response-disabled manual station workflow. Local ATC remains the default. Presentation changes stay in the shared ATC pages.

| Profile | Scope and limits |
|---|---|
| Local, Mock ATC, Protocol Lab, Response Validation Mock | Development Lab fixtures. They cover local, synthetic or Hoppie-shaped trial dialogues. They have no external transport. |
| Live CPDLC (`live-sim`, formerly `manual`) | Explicit four-character station selection, logon verification, uplink review, logoff and sequential sessions with peer closure reconciliation. No pilot replies or requests. |
| KUSA probe | Fixed station, single trial. Review only. Unavailability notices leave peer acceptance visible while disabling service actions. |
| Controlled peer | Legacy single cooperating station per launch. Offers supported replies with the older unreferenced-uplink convention. |
| Response validation | Coordinated sequential tests with a private allowlist and declared consent. Requires a positive uplink MIN and the current logon MIN as MRN. |

The single-session controls, OCMUT test namespace, strict current-logon reference convention and fixed outgoing ID budget are trial choices. Revisit them only with independent evidence for peer behavior and a safe alternative. Station and flight association, session isolation, duplicate and conflicting-ID handling, explicit review and confirmation, connection-generation checks before I/O and fail-closed handling of uncertain delivery remain necessary safeguards.

Paced sends recheck connection generation, station, flight and reply eligibility for every live profile. Duplicate IDs with different content retire the affected open or queued dialogue. Poll failure retires old CPDLC actions even when the same ACARS session recovers. Peer closure and station changes preserve adopted SimBrief data, accepted loadsheets and ACARS history. A full ACARS connection reset retains its existing AOC scope rules.

The codec preserves opaque text. Supported trial replies cover WU, R and AN. N and NE can carry information, and unsupported response attributes expose no reply actions. External pilot requests, structured message-element interpretation, automatic handoffs, reporting, emergency functions, FMC load and peer delivery acknowledgements are outside the implemented set. A relay success is recorded as RELAYED, while receipt and closure require peer evidence. Peer software may differ on accepted logon text, reply attributes, identifier ranges and reuse, current-logon references, or closure. A new launch can reuse IDs, so coordinated trials require a fresh simulation identity and an agreed way to reconcile queued messages.

Pegasus Figures 17-1, 17-20 through 17-22 and 17-25 inform the active center display, ATC entry and reply positions. Live replies show STANDBY at 4L, negative at 5L and positive at 5R when eligible. The OpenCMU verify step remains explicit. The runtime can verify that it rendered the confirmation; physical display acknowledgement is unavailable. The [independent acceptance checklist](docs/INSTALL.md#v088a-independent-cpdlc-acceptance) covers the external assumptions. Hardware-in-the-loop verification and validation remain deferred.


### v0.8.8a Live Simulation and Hoppie recovery

Live Simulation uses one externally connected CPDLC service. SoftCDU requires per-launch consent before loading credentials. The captain runtime requires an explicit private setting. Both require an explicit ACARS connection and a verified logon with the current flight and station. The Development Lab retains Local ATC, protocol, mock network, and response-validation fixtures.

New uplinks may omit MRN at any currently logged-on station. Logon replies and pilot-request replies require the corresponding reference. Returning to a station requires a fresh correlated logon. Known prior unreferenced packets for the same flight and station are filtered. The Hoppie envelope carries neither a timestamp nor a session identifier, so previously unseen delayed uplinks remain ambiguous. Outgoing MINs advance across logons through the supported codec range without reuse during the launch.

KUSA uses the same pilot-facing Hoppie transport. The shared hub login and its availability signal have distinct state. The vUSAlink service notices can withdraw or restore supported CPDLC actions without another logon. A successful manual logoff closes the local dialogue at END RELAYED. RESET and independently reconciled closure remain available if a pending dialogue prevents END or a send is uncertain.

The service supports one pending flight-level, speed or direct-to request. Unsolicited uplinks and correlated answers use the same reviewed WU, R and AN controls. Competing answers are retained for review. The session moves to recovery and cancels queued responses even when the competing answer has its own MIN. Unsupported forms have no send action.

The serialized link keeps its 15-second HTTP timeout and three-second pacing. Sustained failures extend only polling. A successful poll resumes the usual interval and leaves previously invalidated CPDLC actions retired. Station, flight, connection generation, connection epoch and action eligibility are checked before a queued CPDLC send goes to the exchange. Recovery after an uncertain transmission requires independent reconciliation. [Hoppie interface and evidence](docs/HOPPIE_ICD.md)

The Boeing 767 FCOM Revision 9, sections 5.40, 5.45, 5.50 and 11.34, provides supplementary presentation references identified for later review. The roadmap records dialogue terminology, acceptance and rejection prompts, ATC LOG summaries, interface and configuration distinctions, dedicated terminals, and alert categories. The v0.8.8a changes use the existing shared pages and Pegasus references. [Presentation review milestones](ROADMAP.md#boeing-767-presentation-review)


### v0.8.8a operational presentation cleanup

The shared CDU keeps operational state on the ACARS link and ATC pages. The ATC scratchpad uses current send errors while the session or message line reports progress. KUSA appears as the ATS unit with a separate service indication and a blank ACT CTR because the hub does not identify a specific controller. The operator confirmed this distinction in an initial live SoftCDU KUSA logon with unavailable controller service. Staffed exchanges and physical CDU acceptance remain pending.

CONFIG → DIAGNOSTICS persists the display-only setting, default OFF. Its details pages use allowlisted status text, numeric protocol counters, and read-only captain integration flags. Offline identification remains present independently. The separate v0.8.9 FCOM presentation review remains on the roadmap.


### v0.8.8b automated simulated CPDLC handoff

The shared live service follows an exact Hoppie HANDOVER from the current facility with its existing flight identity and accepted session. The link worker evaluates the transfer after processing the complete poll batch, then waits for source replies and requests to settle. It relays LOGOFF before sending the target's new REQUEST LOGON. Both transmissions use the existing connection epoch, queue, pacing and delivery guards. Timeout wakes are local and preserve the poll schedule.

The source retains dialogue ownership until its LOGOFF is relayed. The target is shown separately until its matching logon acceptance, and prior messages remain attributed to their original session. A known remote rejection releases the local session for a manual logon. An unanswered relayed logon or uncertain send requires reconciliation. KUSA service and controller changes remain part of one hub session unless a supported HANDOVER explicitly names a different facility.

Pegasus §17, especially figures 17-8 through 17-11, distinguishes ACT CTR from NEXT CTR during transfer. The CDU puts both identifiers on the same line to retain separate link, service and recovery controls in the existing frame. This uses the project’s Boeing 767 FCOM Revision 9 notes for concise dialogue and alert presentation. The broader FCOM review remains on the v0.8.9 roadmap. [Hoppie protocol evidence and limits](docs/HOPPIE_ICD.md#automated-facility-handoff)

## Avionics profiles

The terminal presentation registry controls shared menu rendering and
navigation. Simulator adapter, CDU hardware, airline configuration and
communications transport remain independent. Pegasus remains the compatibility
default; 747-400 is a selectable presentation in the v0.9.3 baseline.
[Presentation architecture](docs/AVIONICS_PROFILE_ARCHITECTURE.md)

### Planned oceanic services (not implemented)

Keep manual CPDLC reports in the common request/dialogue service. An ADS-C
contract service, if supported by a verified simulation endpoint, should have
its own lifecycle and status independent of CPDLC logon. It should reuse the
existing read-only telemetry snapshot and serialized transport rather than
adding duplicate subscriptions or a second poller. Presentation profiles
should render only verified capabilities and actual contract state. Offline
fixtures must not claim live contracts. Native FMC fields remain optional
until supported by a verified aircraft adapter. No unsupported automatic
transmissions should occur. See [roadmap](ROADMAP.md#oceanic-datalink-follow-on).
