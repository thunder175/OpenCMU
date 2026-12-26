# Changelog

## 0.9.9 Alpha development candidate

- Add opt-in PAC pilot sign-in, booked SimBrief OFP adoption and native company printer receipt using the shared flight initialization, FLT LOG and message review.
- Retain PAC booking identity in the existing local flight checkpoint. Support SoftCDU on Linux and Windows with independent ATC, AOC, weather and VA provider choices.
- Document upstream prerequisites for exclusive tracking, recorder export and recoverable PIREP submission. [PAC assessment](docs/V099_ASSESSMENT.md)

## 0.9.8 Alpha development candidate

- Add build-gated FF757, FF767 and Sparky747 route adapters through the existing read-only telemetry subscription. No installed aircraft mapping is enabled without verified evidence.
- Feed coherent route fields and independently observed passage history into Local ATC POS RPT. Preserve manual entry, both Boeing layouts and explicit crew review.
- Retain provenance, prediction status, freshness, leg/reload isolation and 32 events. Historical altitude and fuel require passage-aligned evidence; current values and copied ETA never stand in for history.
- Record unreachable installed-aircraft discovery and outstanding physical/live acceptance in the [assessment](docs/V098_ASSESSMENT.md).

## 0.9.7 Alpha development candidate

- Align the opt-in BeyondATC transport with API v1.1 and add departure clearances and unsolicited altitude replies.
- Keep assisted handover and independent provider selection. Adopt SimBrief flight legs without resetting OOOI records.
- Document offline verification and installed acceptance in the [assessment](docs/V097_ASSESSMENT.md).

## 0.9.5a Alpha candidate

- Clear DEMO agreements and pending reviews at leg end. Keep standalone exercises available.
- Freeze position reviews for up to 90 seconds while checking telemetry health separately.
- Accept explicit geographic points and show unavailable historical fuel on both Boeing profiles.

## 0.9.5 Alpha candidate

- Add reviewed Local ATC position reports and a bounded periodic ADS-C exercise for both Boeing profiles.
- Guard the offset page after capability loss. Preserve all live wire formats.
- Document native and clearance limits in the [assessment](docs/V095_ASSESSMENT.md).

## 0.9.4a Alpha candidate

- Limit shared local offsets and deviations to L/R 1–99 NM. Keep expanded composition, queries and reports in Local ATC.
- Align verification keys with their labels and show unresolved reports independently of unread messages.
- Preserve live request formats and document independent IAS parser results.

## 0.9.4 Alpha candidate

- Preserve live packets and bind prepared requests to their reviewed connection and peer.
- Add shared offline climb, descent, cruise climb, heading, offset, weather deviation and climb with weather. Add expectation and requested present altitude/speed fixtures with explicit review.
- Update both profile atlases and [candidate guide](docs/V094_ASSESSMENT.md). Keep new elements offline.
- Prioritize 747/757/767. Schedule ADS-C feasibility for 0.9.5 and optional Collins for 0.9.6.

## 0.9.3 Alpha

- Align 747 live ATC INDEX clearance and voice with 4R and 5R. Show actual FMC COMM status at 6R on both pages. See the [operator checks](docs/V093_ACCEPTANCE.md).
- Immutable terminal presentation profiles with staged CDU and SoftCDU selection.
- Backward-compatible Pegasus default and a 747-400 presentation with reference-based ATC index and two-page FMC COMM in SoftCDU.
- Profile-filtered CDU atlas and future Collins ACARS service mapping.
- Shared request, dialogue and transport behavior across profiles; no native 747 FMC integration, live position-report or ADS-C capability added by this increment.
- Pre-merge verification and remaining acceptance items are recorded in [PR #31](https://github.com/thunder175/OpenCMU/pull/31) and [the assessment](docs/V093_ASSESSMENT.md). Physical acceptance remains pending.

## 0.9.2a Alpha

- FCOM-informed ATC index and dedicated request-family pages.
- Graphical maintenance and read-only retrieval of completed and incomplete flight records.
- Coalesced CPDLC history persistence and focused runtime profiling.

## 0.9.2 Alpha

- Alphanumeric ATS facilities, stronger OOOI continuity and completed-flight history.
- Shared request catalog, normalized live altitude and Mach entries and read-only CPDLC history.
- SoftCDU settings and sanitized diagnostics export, plus Windows integration verification and reversible mapping repair.

## 0.9.1c alpha — TELEX usability

- Reply directly from eligible ACARS message reviews. The reply copies the sender's address, confirms before replacing unsent text and returns to the original review page.
- Cycle through up to five recent outbound TELEX recipients with 1R. Successful Hoppie relay updates the private history. Cycling preserves the text and scratchpad and clears any armed send confirmation.

## 0.9.1b alpha — event readiness

- Clear acknowledged TELEX text while retaining the recipient. Preserve failed and uncertain drafts and any new edits made during transmission.
- Mark unsupported ACARS controls INOP. Reach live CPDLC through MENU → ATC.
- Create a private offline configuration on first launch. Report access and file-format errors without overwriting user settings.
- Configure a SimBrief username or Pilot ID from the CDU. SoftCDU opens the active configuration folder from the Session menu and asks for an unsaved, masked Hoppie code when needed.
- Package the event guide, assessment, updated atlas and SHA-256 checksum. Aircraft, CPDLC, OOOI and hardware acceptance remain tracked in the existing operator procedures.

## 0.9.1 alpha — OOOI and flight lifecycle

- Automatic OUT, OFF, ON and IN from existing read-only native telemetry. Beacon status and native engine-running priority support shutdown confirmation.
- Shared CDU flight log with event times, fuel, durations, manual correction and current-leg recovery.
- Recipient-authorized cumulative Hoppie progress through the existing paced worker. Relay state and uncertain delivery are retained locally.
- Standalone Offline records real local simulator flights without Hoppie. Development Lab keeps synthetic state in memory.
- Offline regression and performance documented. FlightFactor, PFP-4 and live dispatch acceptance remain pending.

## 0.9.0 alpha — read-only native aircraft telemetry

- Add opt-in X-Plane 12 discovery and batched native subscriptions with one recent normalized snapshot per terminal runtime.
- Distinguish unavailable, missing, invalid and stale fields, with explicit replay, pause and aircraft context changes.
- Add shared telemetry diagnostics for the MobiFlight captain CDU and SoftCDU, plus deterministic offline scenarios.
- Recover partial native mappings after ambiguous filtered discovery responses with a single capped fallback.
- Add an opt-in, 50-observation landing window on the existing native stream and per-ACF field overrides. FlightFactor N1/N2 remain unavailable pending verified datarefs.
- Record significant telemetry lifecycle transitions in the bounded local journal. Physical aircraft and simulator acceptance remain pending.

## 0.8.9 alpha — shared runtime, CDU fidelity and efficiency

- Retire fixed controlled-peer, KUSA-trial and read-only manual CPDLC runtime branches. Keep supported selectable facilities and offline response-validation fixtures.
- Separate live protocol state from the synthetic service and share common log operations.
- Place ACT CTR and NEXT CTR at the Pegasus positions. Show UTC, direction, status and message previews in the ATC log.
- Offer normal CDU actions only in eligible states. Show RESET for session recovery and keep a confirmed ATC RECOVERY path in CONFIG diagnostics.
- Reuse SoftCDU canvas cells and retain recent reviewed history alongside unread entries and unresolved dialogues. Keep separate replay fingerprints and fail closed at replay capacity.
- Keep transmission eligibility and stale-confirmation checks aligned with the shared worker while leaving message review available.
- Add the local rotating communications journal and CDU diagnostics. Limit each file to 1 MiB, combined retention to 2 MiB and pending data to 64 KiB.
- Update the deployment ZIP and searchable CDU atlas. Live interoperability and physical acceptance remain separate from offline verification.

## 0.8.8b alpha — automated simulated CPDLC handoff

- Follow an exact Hoppie HANDOVER from the logged-on facility. Resolve its open dialogues, relay LOGOFF, then send REQUEST LOGON through the existing paced worker.
- Show current and next authority independently. Require a matching target acceptance before promotion. Handle rejection, timeout, cancellation and uncertain delivery with manual recovery.
- Keep internal KUSA controller changes on the existing hub logon. Keep ACARS and AOC active during facility transfers.
- Show correlated logon replies in the ATC log, recognize the operator-observed FLIGHT PLAN NOT HELD denial, and time out unresolved manual logons without retry.
- Cover successful and failed transitions offline and regenerate the deployment ZIP and searchable CDU atlas. Independent live and physical handoff acceptance remain pending.

## 0.8.8a alpha — unified Live Simulation CPDLC

- Use one Live Simulation profile for authorized CPDLC on SoftCDU and the captain CDU. Include KUSA and its separate service notices. Keep synthetic transports and response validation in offline Development Lab.
- Confirm and correlate supported WU, R and AN replies, flight-level and IAS or Mach requests, and direct-to-one-fix requests. Keep unsupported messages available for review.
- Allow ordinary station revisits after a fresh logon while filtering known replays. Lift the trial MIN cap, retain conflicting answers for review, and cancel affected queued responses.
- Back off Hoppie polling during sustained failures, resume normal polling after recovery and stop on known credential or callsign rejection. Preserve paced sends and independent reconciliation of uncertain delivery.
- Retain native FMC coexistence with the FlightFactor 757/767 and PFP-4 MobiFlight reference setup. Record future Boeing 767 FCOM presentation review in the roadmap.
- Separate normal CDU indications from opt-in diagnostic details. Record successful initial KUSA logon and the unavailable-service indication on SoftCDU. Staffed exchanges and physical acceptance remain pending.
- Refresh the deployment package and searchable CDU atlas.

## 0.8.8 alpha — CPDLC interoperability

- Add one explicit Live CPDLC profile for authorized simulation logon, uplink review and manual logoff on SoftCDU and the captain CDU. Retain legacy manual settings and keep external replies restricted to cooperating test peers.
- Check live sends again after Hoppie pacing. A conflicting uplink ID, service withdrawal or session change can cancel a queued response. A failed poll retires response eligibility even if ACARS later recovers on the same connection.
- Align live response selectors with Pegasus Figure 17-22 and require a displayed verification page before sending. Separate active center, link, session and service status. Add a contextual unread-log shortcut.
- Record operator acceptance of the v0.8.7g SoftCDU baseline and prepare independent CPDLC peer acceptance. Hardware-in-the-loop validation remains deferred.

## 0.8.7g alpha — final D-ATIS interface cleanup

- Reduce WX SOURCE to AUTO, VATSIM and REAL, and D-ATIS TYPE to DEP and ARR. Route a directional lookup through the common airport selector and at most one preferred directional selector.
- Remove historical retrieval, dedicated history shortcuts and editable weather age controls. Map saved BOTH to DEP and legacy named real-world sources to REAL. Existing provider authorization gates still apply.
- Accept correctly correlated VATSIM bulletins regardless of issuance time and preserve supplied timestamps. Apply the existing freshness check only to real-world reports.
- Decode METAR and TAF ACARS INFO envelopes before saving the bulletin. Use METAR, TAF and D-ATIS review labels with receipt time and viewed status. Keep the original bulletin and transport metadata separately.
- Keep received ACARS messages NEW until opened. Save VIEWED per message when its final page is reached, independently of the inbox status.
- Replace ATIS PENDING with the lookup result on completion. CLR dismisses the scratchpad notification and reveals any entry underneath. Diagnostics and station selection remain available.

## 0.8.7f alpha — D-ATIS selection and weather stabilization

- Treat DEP and ARR as preferences. An eligible general bulletin satisfies the lookup in one request and retains its COMBINED or UNSPECIFIED classification. An explicitly opposite-direction bulletin still uses bounded directional resolution.
- Simplify the request page around DEP and ARR. Default to DEP where no type is saved, retain BOTH, and show the historical request option for named sources. Add LATEST ATIS to WEATHER using the existing ACARS history and review.
- Show request status in the scratchpad and STATIONS only when the lookup needs a pilot choice. Move provider and selector results to CONFIG → DIAGNOSTICS. Open the dedicated METAR page from WEATHER.
- Record the December 7, 2026 v0.8.7e live results for KIAD, KRDU, KCLT and KIND. Track the remaining v0.8.7f live retest and physical CDU acceptance before v0.8.8.

## 0.8.7e alpha — directional ATIS header compatibility

- Accept compact arrival and departure headings with an exact ICAO match or an exact three-letter suffix of a K-prefixed ICAO identifier. Check the reported direction against the requested selector.
- Preserve the original heading and bulletin, information code, dayless UTC time and selector. Valid arrival and departure responses appear as separate ACARS inbox records.
- Record the December 7, 2026 live v0.8.7d envelope acceptance for KIAD and KRDU and the KCLT directional normalization failure that prompted this patch.

## 0.8.7d alpha — Hoppie ATIS envelope extraction

- Extract ATIS bulletins and multiline no-data notices from the `ok {acars info {…}}` reply envelope. Preserve the existing response correlation and bulletin classification rules.
- Include the ACARS protocol marker in weather diagnostic shapes. Credential masking still runs before protocol markers are retained.

## 0.8.7c alpha — directional weather interoperability

- Complete arrival and departure lookups when the initial VATSIM bulletin covers only one direction. A usable combined bulletin satisfies either direction or BOTH without another request.
- Keep each selector outcome in ATIS SOURCES and inbox metadata. Preserve a usable bulletin when the other selector fails.
- Show staged provider preferences alongside live access capability. Providers with the preference off show DISABLED.

## 0.8.7b alpha — weather interoperability and dynamic providers

- Decode ATIS-specific Hoppie framing with correlated request echoes, nested envelopes and validated station lists. Classify the observed KIAD wording as no data and resolve eligible directional selectors through the shared request worker.
- Replace static airport coverage and legacy per-airport opt-ins with staged provider settings and evidence-based access gates. Keep live ATIS.info and ATIS.guru disabled pending supported access and usage conditions.
- Show per-source lookup results on the CDU. Retain original bulletin text and distinguish directional query selectors from verified station identifiers.
- Add opt-in rotated weather diagnostics with redacted response framing for future live acceptance. Keep the existing hardware transport and desktop launcher unchanged.

## 0.8.7a alpha — D-ATIS interoperability

- Accept applicable live VATSIM bulletins with date-free or missing issue times and show AGE UNVERIFIED. Add bounded directional station lookup and a CDU selector for ambiguous replies.
- Keep strict real-world age checks by default. Add explicit opt-in for age-unverified real-world review and maintain the historical path for known stale reports.
- Improve combined and split coverage, bind status to all request options and the link generation, and show provider availability and actual airport/provider provenance.

## 0.8.7 alpha — weather sources and D-ATIS selection

- Add shared provider-based D-ATIS, automatic VATSIM-first selection, report-type and source overrides, coverage checks, and historical review.
- Preserve bulletin text and distinguish issue time, source reception/update and retrieval. Keep METAR and TAF separate.
- Add staged weather configuration and isolated international fixtures. Document atis.info opt-in limits and keep ATIS.guru live disabled.

## 0.8.6a alpha — unified desktop startup and configuration consistency

- Standardize Pagani preset defaults across CDU selection, legacy settings and portable import. Use PGI as the default network filing prefix and preserve explicit overrides and manual dispatch.
- Require a paginated before/after review of staged airline configuration before saving.
- Reference BlueBird v1.01 for supplementary AOC formatting. Align the ACARS message list and review header and clarify fixed D-ATIS settings.
- Add the unified Windows launcher, four desktop startup modes, isolated Development Lab fixtures, and a searchable offline atlas. Package one primary desktop launcher.

## 0.8.6 alpha — Pegasus interface and configurable airlines

- Align offline ATC request navigation with the Pegasus Section 17 LSK positions and fix clipping in loadsheet section navigation.
- Add a shared CONFIG index, staged airline editing with explicit save, optional PAC parsing, local message templates, and portable profile import/export.
- Publish the CDU page fidelity matrix and deterministic offline atlas with display and navigation regressions.

## 0.8.4 alpha — experimental CPDLC response validation

- Add a separate response-validation profile for explicitly allowlisted, consenting simulation test peers. Keep manual and KUSA modes response-disabled and preserve the existing controlled-peer trial.
- Correlate multiple dialogues within each session, distinguish queued and relayed responses from uncertain delivery and reconciled closure, and keep STANDBY pending. Require review and exact-message confirmation, invalidate stale confirmations and cancel unsent responses when their context changes.
- Cross-check the wire format against EasyCPDLC-Modernized. Send AFFIRMATIVE for the AFFIRM action and use the N attribute for live LOGOFF.
- Add synthetic peer, mixed-traffic and GUI regressions. Preserve the shared poller, native FMC, MobiFlight mappings and Lua transport.

## 0.8.3a alpha — integrated stabilization

- Restore the manual CPDLC documentation alongside structured loadsheets. Verify concurrent manual CPDLC, SimBrief, PACLD and generic ACARS in one offline runtime.
- Bind edition selection to the rendered list and require all summary pages to be displayed before review and acceptance. Separate accepted and latest valid editions from the latest reply. Validate issue stamps, warn about possible stale replies, display ambiguous aircraft identifiers as reported, and bound structured retention.

## 0.8.3 alpha — structured PAC loadsheets

- Parse PAC final loadsheet TELEX, retain the raw message, distinguish no-flight and unsupported replies, and require explicit flight and edition review before acceptance. Add paginated weight, fuel, balance and SimBrief comparisons.
## 0.8.2 alpha — manual CPDLC sessions

- Add opt-in four-character ATS station entry and explicit logon confirmation in a response-disabled profile. Support sequential sessions after verified closure, with separate logon and service states and read-only prior history. Retain controlled-peer, KUSA and offline request behavior.

## 0.8.1a alpha — flight data and loadsheet corrections

- Mark adopted OFP fuel and weights stale after manual flight or airport changes. Scope loadsheet state to the current flight and connection, preview its full request and recipient, and use the existing trusted local CA bundle for SimBrief HTTPS.
## 0.8.1 alpha — airline operations

- Add configurable load control, dispatch, maintenance and operations addressing. The Pagani Air Cargo preset sends REQ LS to PACLD. Review and identify the raw incoming TELEX before marking a loadsheet received.
## 0.8.0 alpha — SimBrief

- Add asynchronous OFP fetch and local cache, FLT INIT, SIMBRIEF, review and fuel pages with explicit adoption and existing weather shortcuts.

## 0.7.7 alpha — stabilization

- Record the FF767/PFP-4 acceptance of commit `171446d`. Correct shared display headings, enable captain DEMO structured requests, batch ACARS history writes and include the MIT license in deployment ZIPs.

## 0.7.6 alpha — offline structured ATC requests

- Correct native MENU blinking and inactive selectors under delayed Lua readback. Wait for the exact arming token, renew verification during publication, and add diagnostics and delayed-frame regressions.
- Add shared altitude, speed, route and voice contact request pages, with validated scratchpad entry, verification and pre-send cancellation.
- Record outgoing requests and correlated mock acceptance or rejection in the ATC log. Bind verification to the current session, prevent repeated confirmation, and close pending requests on local session end.
- Keep structured requests in the offline DEMO, mock and protocol-lab fixtures. Live Hoppie, KUSA and physical terminal behavior retain their existing scope.
- Fix overlapping headings in shared ATC pages without changing the existing golden display fixtures. The v0.7.4d and v0.7.5 physical acceptance requirements remain pending.

## 0.7.5 alpha — experimental networked ATC on the captain CDU

- Add an explicit private configuration for a single controlled peer or the response-disabled KUSA probe. The controlled trial requires entering the configured station at the CDU. Local ATC remains the default.
- Reuse the captain's ACARS link, dispatcher and polling loop with the shared SoftCDU ATC service and pages. The existing MSG output now includes unread experimental uplinks in these profiles, including while showing native FMC.
- Preserve stale-response protection, uncertain sends and explicit peer or local closure. A hardware-only outage leaves the Hoppie session running while physical routing returns to native.
- Retain the v0.7.4d hardware reliability changes and project mappings. The parked physical CDU checks for v0.7.4d and the v0.7.5 trial procedures still need physical acceptance.

## 0.7.4d alpha — physical CDU bridge reliability

- Verify the captain bridge with a bounded Lua challenge echoed on the subscribed X-Plane dataref stream. Loss of verification withdraws the overlay and returns routing to native FMC.
- Separate MENU page verification from selector arming. The single display writer must complete the enhanced frame send before Lua can arm 2L, 3L and 4R.
- Preserve the existing ring slots across sequence rollover and order them with a Lua lifetime cursor. Reconnect baselines and Lua restarts discard historical inputs.
- Keep the 10 Hz cap for normal native frames. A mode change or overlay transition can interrupt the throttle wait.
- Bound active display writes and withdraw hardware readiness on failure, including during a fast reconnect. Reserve enhanced MENU selectors between native verification and arming to prevent native activation during frame publication.
- Update the runtime and Lua script together. The existing captain project mappings are compatible. Physical CDU validation is pending.

## 0.7.4c alpha — CPDLC session recovery

- Retire the current trial and invalidate its open responses when Hoppie resets the connection. ACARS can reconnect without reactivating CPDLC.
- Show logon relay, peer acceptance, and evidence of service availability separately. Record response and logoff relay acceptance without claiming remote delivery. Logoff now requires independent peer verification for `PEER CLOSED`, or an explicit local reset for `LOCAL CLOSED`.
- Keep uncertain sends blocked without automatic retries. Preserve the response-disabled KUSA probe, offline profiles, and physical integration.

## 0.7.2c alpha — physical MSG and runtime watchdog
- Captain-only hardware status publishes one packed heartbeat/unread integer every 0.5 s, using the existing local X-Plane REST mechanism. No external network changes.
- Lua combines the original native MSG (`war/main/53`, read only) with the shared Session.msg indication, independent of the active CDU page. Only the existing captain MSG output source changes in the new MobiFlight project.
- Lua returns to native key mode and disables overlay/app entry when heartbeat expires (roughly 2–3 seconds, while Lua frames run). Clears only the OpenCMU contribution to MSG; native MSG remains independent.
- Display recovery depends on Python and MobiFlight being connected; a dead display process cannot render native frames. Restart the script/MobiFlight if needed. A silent socket stall may take longer to detect than an explicit disconnect.
- 33 unit tests, 41 legacy display snapshots, four GUI scenarios, and Lua mock passed. Actual native lamp dataref, timing, and hardware restart behavior require physical testing.

## 0.7.2b2 alpha — hardware feedback hotfix
- Route physical CONFIG as one sequence event (93), which selects bridge mode 2 and opens CONFIG atomically. Accept the previous paired-event protocol as well.
- Add targeted 4R press/routing diagnostics to Lua and CONFIG reception logging to Python.
- Wake MENU lease worker on native frame, display connection and bridge mode changes; retry acknowledgment at 50 ms while waiting, retain 250 ms steady-state renewal. Bypass ordinary native display throttle for acknowledged overlay updates.
- Preserve the verified native MENU checks, opt-in flag, lease expiry, existing project mappings and Hoppie backend.
- 30 Python unit tests, 41 legacy display snapshots, four GUI scenarios and Lua router mock passed. Physical CONFIG operation and latency still require validation.

## 0.7.2b alpha — layout preparation only
- Verify native FF767 MCDU MENU from physical capture: 1L FMC + ACT, 5R SETTINGS.
- Move system CONFIG to 4R in both previews; do not alter other 5R actions.
- Correct automatic capture title recognition and test exact captured frame.
- Physical overlay remains disabled pending exclusive hardware input routing.

## 0.7.2a alpha
- Keep the modular runtime outside MobiFlight Scripts to avoid recursive duplicate filename discovery.
- Preserve launcher filename and stock FlightFactor script/certificate lookup. No Lua, page or network protocol changes.
- 24 unit tests, 41 legacy display snapshots, four GUI scenarios passed; external runtime and stock loader tested in a synthetic install. Actual MobiFlight/Windows not tested.

## 0.7.2 alpha
- Route incoming Hoppie records through a shared dispatcher using the existing single polling loop.
- Preserve TELEX and information traffic in ACARS; retain unsupported inbound kinds in a separate bounded diagnostic inbox. No automatic replies or live ATC sessions.
- Keep the virtual ATC service isolated; explicitly reject unsupported transport request types.
- Preserve legacy histories, CDU pages, menu assignments, hardware and Lua adapter code.
- Add four synthetic dispatcher tests and mixed-message mock GUI coverage. 23 unit tests, 41 unchanged legacy frames and four desktop GUI scenarios passed. No external network or hardware test.

## 0.7.1 alpha
- Add a shared ATC service protocol and injectable local service.
- Add read-only session archive, optional persistent SoftCDU history and separate hardware history. Prior sessions never resume automatically.
- Keep multipage messages unread until every page is viewed; gate response prompts on complete review.
- Add information-only and multipage test cases; retain existing quick test action.
- Refine context-sensitive ATC access, page numbers and archive labels.
- 19 unit tests, 41 legacy frame checks and four GUI scenarios pass. No real network or physical hardware test. Hoppie and Lua bridge unchanged.

## 0.7.0 alpha
- Add dedicated Pegasus-inspired ATC pages and an in-process virtual ATC test service.
- Support local DEMO session start/end, separate paginated message log, local test injection, verified replies and verified free-text test messages.
- Share flight identification and aggregate unread indication with ACARS, without sending ATC traffic to Hoppie.
- Preserve menu positions, existing hardware routing and the Hoppie backend.
- Pass 14 unit tests, 41 unchanged legacy frames (ATC HOME replaced), and four local GUI scenarios.
- ATC is local simulation only, even when ACARS is live. No external CPDLC, real clearance handling, ADS, FMC uplinks or physical annunciator changes.

## 0.6.5 alpha
- Move OpenCMU CONFIG to 5R in both standalone and integrated preview.
- Leave standalone 1L and 6R blank; preserve native 1L FMC and 6R SETTINGS in the integrated preview.
- Shared CONFIG page links to existing link status; 6L returns to the parent.
- Extend native overlay collision and stale-frame checks to 5R.
- Retain physical menu passthrough pending real frame capture and exclusive hardware key routing.
- Pass eight unit tests (including all 42 golden frames) and three local GUI scenarios. No actual network traffic or hardware test.

## 0.6.4 alpha
- Add shared standalone system MENU: ACARS 2L, ATC 3L, SETTINGS 6R.
- Add SETTINGS entry to existing link status controls.
- Add synthetic FlightFactor integrated-menu preview, preserving native FMC and SETTINGS cells.
- Add fail-closed menu-frame identification and exclusive input routing model with stale-frame rejection.
- Capture native MENU frames locally, with scratchpad redacted; no hardware overlay enabled yet.
- Retain the v0.6.3 backend, MF launcher and Lua input protocol.
- Pass 42 golden-frame comparisons, four existing core tests, four new menu tests and three GUI scenarios (offline, mock live and synthetic integrated).

## 0.6.3 alpha
- Package the verified v0.6.2 page logic and SoftCDU v0.2 datalink implementation together.
- Extract renderer primitives, page catalog, keys and shared session facade.
- Isolate native stock script loading, FlyWithLua input bridge and GUI/display adapters.
- Preserve existing MF launcher filename and input protocol.
- Add optional private credential file and locate existing CA bundle without changing verification.
- Use unified version numbering in SoftCDU and MF launcher logging.
- Add repeatable golden-frame and mocked integration tests. No new operational functionality.

## 0.7.2b-router — opt-in physical MENU integration alpha
- Derive exact project mappings from supplied v050 project; four keys use a single unconditional Lua press/release router; disable eight duplicate mappings. MENU release now targets the actual MENU dataref.
- Captain only: native overlay requires explicit flag, connected display and bridge, verified captured frame, and a renewable Lua-acknowledged lease. Native text is checked again at press. Unverified raw text leaves native keys and display alone.
- New ordered event 93 opens CONFIG in physical AOC mode; 6L exits to AOC HOME; physical MENU restores native MENU. No changes to live Hoppie or offline ATC service.
- Actual FWL raw symbol representation, command release, REST write support and hardware responsiveness remain unverified. See docs/INSTALL.md (supersedes historical router instructions).

## 0.7.3 Alpha — mock ATC transport integration

- Added opt-in `--mock-atc` / `Start_Mock_ATC.bat` with an in-process mock server and a separate client session. No sockets or external CPDLC protocol implementation.
- Added synthetic session-bound message envelopes, remote/local ID correlation, duplicate suppression, mismatched session/station/flight rejection, and read-only previous session history.
- Added controlled link down/up, queued message recovery, replay and lost response acknowledgement tests. Failed responses remain unconfirmed locally; retrying the same response is idempotent in the mock server.
- Kept normal DEMO ATC, live Hoppie ACARS, physical display/routing, Lua, MobiFlight project and single polling dispatcher unchanged. Mock mode cannot be combined with live or persistent ATC history.
- Included the dual-layout SoftCDU launcher verified by the user at home.
- Validation: 40 Python unit tests, including the original 41 legacy frame comparisons; five desktop GUI scenarios. No live network or physical hardware test performed here.

## 0.7.4 - offline CPDLC protocol lab
- Added original experimental data2 codec and local fixture peer; reuse the existing Hoppie poll parser and ACARS dispatcher for mixed fixture records.
- Explicit local pending/accepted/rejected logon and pending/confirmed termination, correlated responses, response attributes, duplicate/conflicting record checks and uncertain-delivery lockout.
- Separate temporary SoftCDU --protocol-lab profile, no network access. KUSA is a local fixture label only.
- No live CPDLC requests enabled; real Hoppie backend, Lua, MF project and hardware adapter unchanged. Termination fixture is deliberately not a claimed Hoppie protocol command.
- 50 unit tests, 41 unchanged legacy ACARS display cases, six GUI scenarios passed on Linux; Windows and physical validation pending.

## 0.7.4a — opt-in controlled-peer external CPDLC trial
- Adds a separate live SoftCDU launcher with explicit, fixed cooperating peer selection; KUSA excluded.
- Reuses one serialized Hoppie link and dispatcher. Non-trial profiles still reject external CPDLC.
- Implements asynchronous logon, matching acceptance, explicit correlated response sends and experimental LOGOFF. Relay acceptance is not remote acknowledgement.
- Preserves unrelated traffic in diagnostics; no automatic retransmission or handoff; local reset is not remote logoff. One session per launch, bounded IDs, fresh test identity required.
- No synthetic traffic, free-text ATC sends, aircraft uplinks or changes to hardware adapter/Lua/MobiFlight mappings.
- Tests: 55 Python unit tests including 5 new controlled-trial tests; 7 GUI scenarios using mocked network only; legacy display comparisons unchanged. External interoperability untested.

## 0.7.4b — experimental KUSA logon probe

Separate opt-in SoftCDU profile; explicit KUSA peer, strict acceptance matching, read-only unverified reply log, no synthetic test injections or clearance responses. Includes the controlled-peer dialog fix. No changes to normal Hoppie transport or hardware adapters. External validation outstanding.

## Repository migration (v0.7.4b baseline)
- Source modules unchanged. Repository layout, launcher paths, documentation, CI and test fixture paths updated.
- Personal MobiFlight projects replaced by anonymous synthetic mapping fixtures; actual hardware mapping is not certified by these fixtures.
- User reported successful external KUSA logon and informational uplink; full CPDLC response handling and hardware watchdog/MSG remain unverified.
