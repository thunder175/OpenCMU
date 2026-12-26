# Installation — v0.9.6 alpha

See the [position and periodic lab walkthrough](V095_PAGES.md) and [offline CPDLC walkthrough](V094_ASSESSMENT.md) for both Boeing presentations.

For PAC account connection and current booking adoption, use the [PAC operator guide](PAC_OPERATOR_GUIDE.md).

## Desktop quick start

1. Install Python 3.11 or newer with Tkinter. On Windows, open `Start_OpenCMU.bat` beside `softcdu.py`. On other systems run `python softcdu.py` in the source checkout or extracted ZIP. SoftCDU needs no pip packages. For hardware or the complete regression suite, install the dependencies listed in `requirements.txt` manually.
2. Choose **Development Lab** for an offline session. **Advanced options** selects Protocol Lab, Local ATC, Mock ATC, or Response Validation Mock. Select **Pagani fixture** or **Raw loadsheet fixture** to override the test airline for that launch. Configured airline uses your saved profile.
3. Choose **Integrated Preview** for the synthetic native MENU or **Configuration** to open the shared CONFIG pages offline. Use **Session → Back to startup selector** when finished. The selector remembers the offline transport and test-airline preference.
4. Choose **Standalone Offline** (`--standalone-offline`) to record flights using enabled local X-Plane telemetry and the private flight record without a Hoppie credential.
5. Choose **Live Simulation** for an authorized simulation session and confirm permission for that launch. Use the connected flight callsign and close any other runtime using it before connecting. Use an authorized station and keep voice available.

The desktop reads its usual private settings directory. Use `--settings-dir PATH` to inspect or configure a separate local directory. Live launches use the standard private credential lookup, with a masked prompt when no credential is available. TLS verification stays enabled. Install a trusted local CA for your environment if needed. SoftCDU history is temporary by default. `--persist-atc` enables local legacy history explicitly.

On first launch, SoftCDU and the MobiFlight captain runtime create a private `config.json` with `"mode": "demo"` if the file is absent. Existing files are preserved. For `CHECK CONFIG FILE`, fix the JSON object or its mode value (`demo` or `live`). For `CONFIG FILE ACCESS ERROR`, check permission to read and create files in the settings folder. In SoftCDU use **Session → Open configuration folder** to locate the active folder, including a custom `--settings-dir`. The Hoppie prompt keeps the entered code only for the current launch. See the [event quick start](EVENT_QUICK_START.md) for the complete first flight workflow.

### Historical desktop launcher equivalents

| Previous batch file | Current startup choice or CLI equivalent |
|---|---|
| Start_SoftCDU.bat | Development Lab → Local ATC, or `python softcdu.py --offline` |
| Start_Live.bat | Live Simulation, or `python softcdu.py --live` |
| Start_Integrated_Preview.bat | Integrated Preview, or `python softcdu.py --preview-integrated` |
| Start_Mock_ATC.bat | Development Lab → Mock ATC, or `python softcdu.py --mock-atc` |
| Start_Protocol_Lab.bat | Development Lab → Protocol Lab, or `python softcdu.py --protocol-lab` |

Use `--configuration` for direct offline setup. The old CPDLC trial launchers and profile flags were retired. Deployment includes one desktop batch file, and the MobiFlight integrated entry point is separate.

### Development Lab quick start

- Use **Development → Flight and airline → Fetch synthetic OFP**. In FLT INIT → SIMBRIEF, review and ADOPT before connecting the fixture callsign. The lab uses a temporary synthetic OFP cache, even when private settings contain a SimBrief account or live preference.
- Connect offline at LINK STATUS. Use the usual CDU paths to compose TELEX, request weather and review message history. The scenario menu can deliver a test TELEX or weather message. For loadsheets, choose the matching airline fixture and confirm a LOADSHEET request first. Then inject a raw reply, PAC issue, revision, conflict, or flight-not-found reply.
- In Protocol Lab, use the synthetic DEMO station and confirm fixture acceptance. For external-style dialogue and recovery checks select Response Validation Mock, open the offline ACARS link, and use OCMUT1 or OCMUT2 as fixture stations. Accept or reject from the developer menu, then deliver one or several uplinks. Exercise replies, duplicates, conflicts, unavailability and interruption. To test uncertainty, withhold the next acknowledgement before confirming a response. Confirm peer closure in the CDU after the synthetic peer has been reconciled.
- Use **Development → Reset synthetic session** to reopen the same lab selection with fresh temporary state. Use **Documentation → Open offline page atlas** if the generated file is present. The atlas also opens directly from `docs/opencmu-page-atlas.html` in the ZIP.

## Existing physical installation (Windows, captain FF767 PFP-4)

For an upgrade from 0.9.1 or 0.9.1b, replace only the `runtime/opencmu` package using the procedure below. The launcher, Lua bridge and mapping reference match 0.9.1. Keep the working MobiFlight project and private settings.

1. Close MobiFlight and XP12. Back up the working runtime, launcher, Lua script and private `.mfproj` outside the entire MobiFlight Scripts tree and outside the repository.
2. Copy the **opencmu** directory into `%LOCALAPPDATA%\OpenCMU\runtime`, replacing the old package. Do not merge stale files. Keep private credentials, CA bundle, configuration and history at the user data root.
3. For a first install or when needed, copy `hardware/mobiflight/flightfactor_75_76_opencmu.py` to `%LOCALAPPDATA%\MobiFlight\MobiFlight Connector\Scripts\Winwing`. Keep the original `flightfactor_75_76.py` provided by MobiFlight. Configure MobiFlight to use the OpenCMU launcher as appropriate for your setup. Do not place the package, desktop launchers or backups of Python files inside Scripts; MobiFlight recursively indexes filenames.
4. Copy the v0.7.4d `hardware/flywithlua/OpenCMU.lua` to `X-Plane 12\Resources\plugins\FlyWithLua\Scripts`, keeping only one copy there. Update the Python runtime and Lua script together. The new probe and cursor datarefs are internal to the bridge and need no MobiFlight mapping.
5. Use your existing private captain MSG project. New hardware installations require manual configuration. See `hardware/mobiflight/README.md`. A full .mfproj is intentionally not included. Do not import the synthetic fixtures as projects.
6. Start XP12 with FF767 and MobiFlight. Check native FMC, 1L FMC, 5R SETTINGS, physical key routing and FMC COMM. To enable the verified native menu overlay create the flag using PowerShell:
   ```powershell
   New-Item -ItemType File -Path "$env:LOCALAPPDATA\OpenCMU\enable_native_menu.flag" -Force
   ```
   Remove that flag to disable. With default settings, check 2L ACARS, 3L local ATC and 4R CONFIG. CONFIG uses physical mode 2. MENU returns to the native MENU.
7. Run the parked CDU checks below using DEMO mode. A frozen display may require restarting its MobiFlight script.
8. Rollback by closing both applications and restoring the corresponding runtime, Lua and project together.

Hardware credential resolution supports the `OPENCMU_HOPPIE_CODE` environment variable or private `%LOCALAPPDATA%\OpenCMU\credentials.json` with `{"hoppie_code":"YOUR_PRIVATE_CODE"}`. For live hardware ACARS set private `config.json` to `{"mode":"live"}`. Never commit these files. Offline remains the default.

### Parked physical CDU acceptance

FF767/PFP-4 enhanced MENU, selector routing, native FMC and native fallback passed at commit `171446d`. Use these DEMO checks for deployment regression and before attempting Live Simulation CPDLC. Structured requests are available on the captain CDU in DEMO mode.

1. Select DEMO in the private configuration before starting. With the overlay flag absent, open native MENU and verify 1L FMC, 5R SETTINGS, MENU return and native scratchpad keys. Confirm the Python log reports a verified Lua probe even while the CDU is idle. Compare the native MSG lamp with its stock behavior.
2. Enable the flag and return to the verified native MENU. Check 2L ACARS, 3L local ATC and 4R CONFIG, one activation per physical press. Hold and release a selector while the MENU changes. Verify the release goes to the press recipient and no native button remains stuck. Repeat 1L FMC and 5R SETTINGS with the enhanced MENU visible. Use MENU to return from each OpenCMU page.
3. In an isolated test copy, suppress Lua probe echoes after the bridge has verified, while X-Plane continues running and the local WebSocket stays open. One way is to add a temporary elapsed-time guard to `echo_probe()` in the installed test Lua copy. Confirm a probe timeout appears in the Python log, the overlay disappears, native keys work, and native MSG still works while the OpenCMU MSG contribution clears. Check that an idle healthy session survives several probe cycles in the control run. Restore the original Lua script, reload it, wait for verification, and confirm fresh key presses work without replay.
4. Stop the Python script while an OpenCMU page is active. Verify native key routing returns after the Lua probe or heartbeat expires, typically about 2–3 seconds while Lua frames run. Restore the Python script and confirm native display recovery separately.
5. In a disposable test Lua copy, initialize both `sequence` and `event_cursor` to `99998` instead of zero. After verification, enter AOC with COMM (event 99999) and press A then B. Verify `AB` appears once, the legacy sequence wraps through 100000 to 1, and the cursor reaches 100001. Reload the original Lua script and confirm its zero baseline does not replay those keys. Do not ship the seeded Lua copy.
6. During frequent native frame updates, film or timestamp the physical key press and visible mode change. Compare v0.7.4c and v0.7.4d under the same conditions. Check transitions into and out of the enhanced MENU and record missed or double activations. WebSocket send completion does not confirm that the physical CDU has painted the frame, so press once and retry only after the display settles if a transition press is missed.
7. With an isolated display transport mock, hold an active frame send for more than one second while the socket stays open. Check that the writer withdraws the overlay and the status publisher sends zero before reauthorizing OpenCMU routing. Restore the transport and confirm the same writer reconnects and resends the font and frame. Keep the healthy display unchanged for several seconds as a control. During MENU publication, verify 2L, 3L and 4R presses are suppressed until armed and that a native press held before verification still releases to its original recipient.

### Live Simulation on the captain CDU

Local ATC is the default captain configuration. To opt into Live Simulation CPDLC for an authorized simulation session, merge these keys into private `%LOCALAPPDATA%\OpenCMU\config.json` and restart the MobiFlight script.

```json
{
  "mode": "live",
  "experimental_atc": {"profile": "live-sim"}
}
```

Replace the whole `experimental_atc` object from old controlled-peer, KUSA-trial, manual or response-validation configurations. The private key name is retained for compatibility. Remove any old peer, consent or allowlist members from that object. Legacy values leave the captain CDU in local ATC. To return to local ATC, remove `experimental_atc` or set its profile to `local` and restart. Use the installed Lua, mapping, and bridge described in the physical installation above. [Independent acceptance](#v088a-independent-cpdlc-acceptance)

## Shared home SoftCDU runtime

Copy root `softcdu.py` to `%LOCALAPPDATA%\OpenCMU` and launch it there; it automatically finds `runtime/opencmu`. For use beside that file, copy the batch launchers from a deployment ZIP generated by `tools/build_release.py` (rather than source-layout batch files which expect a parent directory). See README in the deployment ZIP.

## Read-only X-Plane telemetry

Telemetry defaults to off. In the same private `config.json` as your airline or network settings, merge the following section and restart OpenCMU.

```json
{
  "telemetry": {"enabled": true}
}
```

Use a literal JSON boolean. Set `enabled` to false or remove the section to disable acquisition. A malformed telemetry setting is reported as unavailable. X-Plane 12.1.1 or later must allow local Web API access on default loopback port 8086. SoftCDU telemetry uses the same `websockets` dependency as the captain runtime. Install `requirements.txt` if the library is missing.

The captain runtime and SoftCDU **Configuration**, **Standalone Offline** and **Live Simulation** can acquire enabled local telemetry. In configuration mode Hoppie stays offline. Development Lab and Integrated Preview can use synthetic telemetry without connecting to X-Plane. The secondary MobiFlight display does not open a telemetry connection. The setting governs acquisition alone.

On either CDU, open **CONFIG → DIAGNOSTICS**, enable **DIAGNOSTIC MODE** and select **TELEMETRY** at 2R. Page through aircraft status, position and environment, aircraft state and flight parameters. **UNSUP**, **MISSING**, **INVALID** and **STALE** distinguish unavailable readings. On the desktop, Development Lab offers **Flight telemetry** and **Telemetry edge cases** in the Development menu. [Telemetry interface](TELEMETRY_ICD.md) · [Physical acceptance checklist](TELEMETRY_ACCEPTANCE.md)

Optional `"landing_capture": true` inside the telemetry section enables a short native-frame observation window for testing. It defaults to false. Use **FLIGHT PARAMETERS** to inspect status, occupancy, raw vertical velocity and normal G. Aircraft-specific mappings, when backed by verified evidence, may be configured per relative ACF path. [Landing capture and private aircraft definition format](TELEMETRY_ICD.md#optional-native-landing-capture)

## Flight log and progress reporting

Enter or adopt flight initialization, then open **FLT LOG** and confirm **NEW LEG**
at 5R before pushback. Review all four pages with PREV and NEXT. On **OOOI EVENT
TIMES**, enter a UTC time in the scratchpad and press the applicable left line
key twice to capture or correct the event. Confirm **COMPLETE** after IN. An
interrupted flight needs **RESUME** with its matching aircraft context. Use
**CLOSE LEG** to preserve an incomplete record and allow a different flight.

Configure the brake and beacon predicates under **CONFIG → FLT PLANNING → OOOI**.
Each defaults to ON. Propulsion engine shutdown always gates automatic IN. The
same page explicitly authorizes automatic progress reports for the configured
recipient. To disable authorization, select **REVOKE**. Use only simulation
services and recipients for which you have the required software and network
permissions. [Reporting setup and payload](AIRLINE_PROFILE.md#automatic-flight-progress) ·
[Network usage](HOPPIE_ICD.md#operational-requirements)

The private `current_flight.json` stores the current or last completed flight.
Keep it with the private configuration during updates. It can include flight
identity, aircraft identity, fuel and position. Share only manually sanitized
excerpts. Development Lab never writes this operational file.

## Diagnostics

Open **CONFIG → DIAGNOSTICS** and select **DIAGNOSTIC MODE** at 1L. It defaults to OFF and saves immediately in the private display settings. With it ON, **DETAILS** at 5R opens the link, CPDLC, hardware and communications journal pages. Use PREV and NEXT to move among them. The same controls work on the captain CDU and SoftCDU. The hardware page reports current bridge, display transport, and native FMC frame availability on the captain runtime. The pages show fixed states and counters without credentials, paths, or raw network responses. **ATIS RESULTS** remains available at 4R in either mode.

Ordinary CDU pages keep operational status, review and recovery indications. Development Lab and other offline sessions retain fixture identification independently of the setting. On ATC LOGON/STATUS, KUSA appears as the ATS unit. ACT CTR shows dashes after hub acceptance because the logon and service notices do not identify a controller.

**ATC RECOVERY** at 3R is available from CONFIG → DIAGNOSTICS for a locked, idle CPDLC session, in either diagnostic mode. Review RESET LOCAL SESSION before confirming. It retires local actions and sends no LOGOFF. Confirm PEER CLOSED on ATC LOGON/STATUS after independent reconciliation. For a healthy session use END on ATC LOGON/STATUS.


The captain runtime and Live Simulation SoftCDU share the local journal directory `%LOCALAPPDATA%\OpenCMU\logs` on Windows. Only one runtime owns it at a time. The COMMS JOURNAL details page reports file capacity, discarded events, pending bytes and write failures. Support requests should contain only manually sanitized excerpts. [Journal lifecycle and privacy](COMMS_JOURNAL.md)

Native MENU capture is local at `%LOCALAPPDATA%\OpenCMU\native_menu_capture.json`. Scratchpad removed; inspect and redact before sharing. For an explicit manual capture create `capture_native_menu.request` in that directory while the native MENU is visible. Do not share credentials, private history or full cockpit projects.

### Native MENU acknowledgement regression check

Deploy the Python runtime and matching `OpenCMU.lua` from the same checkout. In DEMO, hold the native MENU visible for at least 30 seconds. Check for stable entries, then try 2L, 3L and 4R one at a time, returning with MENU between checks. Verify native 1L FMC, 5R SETTINGS, and dedicated ATC/COMM. Repeat after withdrawing and restoring bridge health. With the overlay disabled, verify native selector fallback and that held keys release to their original recipient.

For a reproduction, launch MobiFlight with `LOGLEVEL=DEBUG` in its environment and collect the OpenCMU and X-Plane/FlyWithLua log lines around the transition. Expect negative verification, a positive request with the same absolute token after the overlay send, and exact Lua acknowledgement before the next positive token. If it fails, include the request, readback and withdrawal reason with the Lua reservation and arming lines. Redact any identifying simulator data.

The trace shows PATCH duration, delivery time for the WebSocket acknowledgement and total time from PATCH start. The MENU lease uses no separate REST GET. An exact match arriving after 1.5 seconds may be logged as accepted if it arrives before the 1.9-second freshness cutoff and the current MENU remains eligible. A missing, mismatched or expired readback still leads to withdrawal. The Lua watchdog limits are unchanged.

For a zero readback on a positive token, capture the FlyWithLua line beginning `OpenCMU MENU positive not acknowledged` along with Python's lease, bridge probe and runtime heartbeat PATCH timings. The Lua diagnostic is rate-limited and includes the previous lease age, observed and verified tokens, heartbeat and probe ages, and native MENU validity. Use the Python and Lua from the same checkout to get both traces.

### SimBrief flight initialization

To configure an account in the app, open **CONFIG → FLT PLANNING → SIMBRIEF (1L)**. Transfer a username at 1L or numeric Pilot ID at 2L. Choose **VERIFY**, review the value, and choose **CONFIRM SAVE** at 5R. In SoftCDU return to the startup selector and start a new session. On the physical captain CDU restart the MobiFlight script. A numeric Pilot ID works for usernames that exceed the CDU scratchpad or require characters it cannot enter.

Add `"simbrief": {"username": "YOUR_SIMBRIEF_NAME"}` or `"simbrief": {"pilot_id": "123456"}` to the private OpenCMU `config.json`. This is an account identifier, not a password. The same settings root applies to desktop and captain hardware. Restart the application. Open ACARS OPERATIONS → PREFLIGHT → INIT FLT, then SIMBRIEF → FETCH OFP. The fetch uses the SimBrief service even if ACARS is in DEMO. Review the route and estimates, then select ADOPT OFP to update OpenCMU flight fields. If the source OFP ID differs from the active ACARS callsign, review both IDs and select ADOPT KEEP ACARS, then confirm. The plan retains its source ID, route and estimates. Active or locked ATC sessions block adoption. FUEL DATA shows the adopted plan's estimates in source units. Native aircraft state and FLT LOG show live and recorded fuel quantities in pounds. FLT WEATHER opens the existing METAR page for each entered airport. The local account-scoped cache can contain flight details.

### Airline profile and loadsheets

For Pagani Air Cargo add `"airline": {"preset": "pagani-air-cargo"}` to private `config.json`. Add optional `dispatch`, `maintenance` and `operations` callsigns supplied by the airline. A custom profile can specify `name`, `load_control` and `loadsheet_request` instead. Preserve your existing Hoppie and SimBrief settings in the same JSON object. Restart OpenCMU after editing.

Connect ACARS with the intended flight callsign. Open OPERATIONS → PREFLIGHT → LOADSHEET. Select REQUEST and CONFIRM. The Pagani preset sends a single TELEX with literal body `REQ LS` to `PACLD`. REQUESTED indicates a sent request awaiting review. REVIEW opens raw TELEX from the configured station received during that wait. Read it and select MARK RECEIVED only if it is the intended loadsheet. A different TELEX from the same sender can appear as a candidate. The inbox retains the original message. END WAIT marks the local request failed so you can deliberately start another. There is no automatic retransmission. Generic AIR-TO-AIR TELEX still accepts manual recipients.

### Cargo-sprint physical acceptance checklist

1. Deploy the versioned archive and matching runtime using the existing MobiFlight and Lua layout. Keep the last working archive for rollback. With ACARS in DEMO, verify native FMC, enhanced MENU stability, 2L/3L/4R, held-key release, MSG and native fallback. Verify the captain DEMO still offers the offline structured ATC requests.
2. Open FLT INIT. Test manual entry, then fetch an approved SimBrief OFP. Review all route pages and confirm the fields change only after ADOPT OFP. Check source-unit fuel and estimated times against the OFP, and try origin, destination and alternate METAR shortcuts. With SimBrief unavailable, verify manual entry and any cached plan remain usable.
3. On an approved simulation account, connect with the intended test callsign. Verify the configured recipient and request before confirming one loadsheet request. Compare the raw reply with the sender's record and mark it received. Verify wrong-sender replies remain in the inbox, a failed send stays failed, and ordinary TELEX still works.
4. Keep the independent Live Simulation CPDLC procedure separate. No live SimBrief, Hoppie or cargo loadsheet exchange was exercised by the automated tests.

### v0.8.1a flight-data checks

Changing the flight identity or any airport manually invalidates adopted OFP fuel and weights. Reopen OFP REVIEW and adopt the relevant plan to restore FUEL DATA. Disconnecting or changing flights clears the previous confirmed loadsheet from the workflow. Its raw message remains in ACARS history for the original callsign. The LOADSHEET SEND page displays the full literal request and recipient before CONFIRM.

SimBrief HTTPS uses the same trusted local `cacert.pem` lookup as Hoppie, including the OpenCMU data directory and the MobiFlight script directory. Install only a trusted CA bundle. Certificate and hostname verification remain enabled.

### v0.8.3 PAC loadsheet acceptance

The `pagani-air-cargo` airline preset selects the structured parser. A custom PAC profile can set `"loadsheet_format": "pagani"`. Other profiles keep the raw TELEX workflow.

1. Run the parked DEMO checks for native MENU, FMC, MSG and the existing ACARS screens. In an authorized simulation test, connect with the intended callsign and enter origin and destination. Review the existing LOADSHEET SEND preview before sending one request.
2. Open LOADSHEET STATUS and select REPLY or the latest valid edition. Confirm source station, flight, airports, issue and edition against the publisher's copy. Check pagination using PREV/NEXT. Use SECTIONS to inspect fuel, payload, balance, OFP comparison and the unmodified raw message. Missing values display as dashes or review issues.
3. Display every summary page, select REVIEWED when it appears, then explicitly select ACCEPT for a matching complete edition. Verify an airport or flight mismatch cannot be accepted. Verify that an identical repeat, conflicting edition or newer edition leaves the last acceptance in place until a valid new edition is reviewed and accepted. Check prior editions through EDITIONS. A NO PAC FLIGHT FOUND reply remains a separate status.
4. Adopt the matching SimBrief OFP and check source and converted units in OFP COMPARISON. Edit a flight airport to confirm the old scope clears. Reconnect on another callsign and verify old messages remain under the original callsign in ACARS history. Confirm ordinary TELEX still works and the aircraft FMC and loading are unaffected.

The structured edition list is in memory for the current flight and connection. The raw ACARS history persists under existing retention rules. This release was tested offline only.

### v0.8.3a combined acceptance

1. Adopt a matching SimBrief OFP and accept a complete PAC edition. Open EDITIONS and introduce a new reply between display and selection. Verify the selected row still identifies the edition shown, or is rejected if evicted. Check that PREV/NEXT must display every summary page before REVIEWED is available.
2. With an accepted edition, review an incomplete higher edition, a conflicting reply, and a no-flight reply. Verify that the latest reply, latest valid edition and accepted edition remain distinguishable. An out-of-window issue stamp should show CHECK ISSUE AGE. An impossible issue stamp must prevent acceptance.
3. With the accepted loadsheet and adopted OFP still active, perform the Live Simulation station transition during an authorized simulated flight. Verify both AOC records remain intact and generic TELEX still works. An ACARS reconnect should still clear the structured scope and preserve the historical TELEX. Combined physical acceptance remains pending.

### Physical CDU acceptance checklist

- Recheck parked native MENU stability, enhanced selectors, native FMC and SETTINGS routing, key latching, bridge watchdog and native fallback with the current simulator setup.
- Verify MSG annunciation from an offline fixture or an authorized uplink while displaying native FMC, AOC and ATC. Verify review and confirmation on the hardware, including PREV/NEXT, LSK selection after list updates, displayed peer and uplink MIN, STANDBY and final relay indications, and the read-only archive.
- Verify SimBrief OFP adoption and a structured PAC loadsheet remain available through logoff and the next CPDLC logon. Verify generic TELEX and weather remain available and native FMC data stays untouched.
- Record simulator, aircraft, hardware and runtime revisions. Physical display acknowledgement is unavailable. A rendered list snapshot tracks the runtime frame, while hardware delivery can lag. Independent physical and external interoperability acceptance remain pending.

### v0.8.6 offline configuration acceptance

1. Launch SoftCDU offline and open CONFIG. Check all ten entries and 6L return. Use ACARS LINK for existing link setup and FLT PLANNING for the existing flight-init shortcut.
2. At PROFILES, stage Generic, Pagani Air Cargo or Custom. AIRLINE contains addresses, ICAO prefix, request text, parser and templates. AOC OPTIONS toggles enabled services and indicates missing addresses or request text. Use the scratchpad and LSKs to transfer values. Use VERIFY and SAVE to persist, or DISCARD to leave settings intact.
3. Confirm RESTART REQUIRED, then restart. Verify Generic offers no default addresses, Pagani provides PACLD and REQ LS, and a custom loadsheet can use raw TELEX. Check that an empty recipient stays empty and no template transmits without the ordinary send confirmation. Attempt a save with ACARS connected or a locked ATC session and verify it is blocked.
4. Use `tools/airline_profile.py` to export to a new local file and import a synthetic profile with the application closed. Verify only airline values are transferred. See the [airline schema](AIRLINE_PROFILE.md).
5. Open `docs/opencmu-page-atlas.html` from the ZIP, or build it from a source checkout with `python tools/build_page_atlas.py`. Compare offline states and known deviations with the [page fidelity matrix](PAGE_FIDELITY.md).

No hardware setup change is needed for this milestone. The existing overlay, bridge, native FMC routing and MobiFlight mappings stay compatible. The earlier physical acceptance procedures remain applicable.

### v0.8.6a acceptance

In standalone and Integrated Preview CONFIG, stage a profile with changed addresses and templates. Attempt an early SAVE, inspect every before/after review page, and confirm the final SAVE or cancel. Check active, staged, and restart-required indications. Verify an active link or locked ATC session blocks save. On restart confirm the Pagani default PGI prefix, PACLD loadsheet service and manually addressable dispatch. The prefix must leave the active flight callsign unchanged.

Verify launch from a directory containing spaces and confirm that the extracted archive contains only Start_OpenCMU.bat as its desktop launcher. Exercise the startup selector and the offline reset with synthetic data. Physical acceptance of the new configuration pages remains pending. Follow the parked hardware procedures above without changing the Lua router, hardware mappings, or MobiFlight startup.

### v0.8.7g weather acceptance

1. In Development Lab, open D-ATIS from WEATHER. Enter the airport at 1L, cycle AUTO, VATSIM and REAL at 1R, select DEP or ARR at 2L and send at 5R. Verify that ATIS PENDING gives way to the result. Dismiss ATIS RECEIVED with CLR, check that any typed entry reappears, and leave and reopen the page. Repeat the same request and check for a new notification. Read the report through RCVD MSGS or MSG when shown.
2. Exercise the unavailable and ambiguous fixtures. STATIONS appears at 4R only when a pilot choice is required. Use CONFIG → DIAGNOSTICS → ATIS RESULTS and NEXT to inspect provider and selector outcomes. Use WEATHER 1L for a separate METAR request.
3. On an existing installation, confirm saved BOTH is read as DEP and old provider-specific source preferences are read as REAL. Save a weather preference in CONFIG → FLT PLANNING → WEATHER to persist the migrated values and remove obsolete age and history keys. Provider flags stay in the private backend JSON. [Weather configuration reference](WEATHER_PROVIDERS.md)
4. In an approved live simulation retest, request KIND with DEP and ARR while general ATIS is available. Verify one selector per lookup and the original classification in retained metadata. At KCLT, send separate requests for DEP and ARR and verify at most two selectors per request. Verify KIAD no-data feedback and KRDU general retrieval when the corresponding conditions apply. Check that an older or undated VATSIM bulletin, when available, reaches the inbox with its original timestamp text.
5. Request METAR and TAF and review their inbox records. Check the product labels, UTC receipt time, punctuation and remarks. Verify repeated inbox visits keep messages NEW. Open one explicitly and confirm its row becomes OLD and MSG stays on while another message is unread. A multipage bulletin shows OPENED until NEXT reaches the final page. Reopen it after restarting and verify it still shows VIEWED.
6. On the physical captain CDU, confirm weather request controls, inbox navigation, MSG and native MENU/FMC return. Record the simulator, aircraft, CDU and OpenCMU revisions. Retest bridge fallback and recovery using the hardware procedures above.

For diagnostic capture, set `"diagnostics": true` inside the private `"weather"` object in `config.json` and restart. SoftCDU and MobiFlight write `weather-diagnostics.jsonl` in the active settings directory. It rotates at 128 KiB with one backup. See the [weather diagnostic reference](WEATHER_PROVIDERS.md).

December 7, 2026 v0.8.7e live simulation testing confirmed KIAD bounded no-data handling, KRDU general ATIS and independent KCLT arrivals and departures. KIND's general bulletin was rejected under DEP during v0.8.7e selection. Live v0.8.7f testing also exposed a METAR ACARS INFO wrapper in the inbox. The operator accepted the v0.8.7g SoftCDU baseline after the message review and scratchpad corrections. Physical verification and validation remain deferred.

### v0.8.8a independent CPDLC acceptance

Verify Live Simulation during an ordinary authorized simulated flight on SoftCDU or the opted-in MobiFlight captain CDU. Use your own flight callsign and Hoppie code, with the correct account network affiliation. Confirm the facility offers CPDLC for your flight, the network authorizes the software and service, and voice is available. Use ordinary flight communications. Run fault injections, artificial conflicts and playback in Development Lab or the offline regression suite. [Hoppie and network requirements](HOPPIE_ICD.md#operational-requirements)

1. Connect at LINK STATUS. Enter the four-letter ATS UNIT, select START, review the displayed station and flight and confirm. LOGON RELAYED records Hoppie's acceptance. LOGON ACCEPTED follows the station's correlated reply. Use KUSA when it is the facility offered for your flight. Its hub can accept logon while no ATC service is staffed. Wait for service before requesting anything, and stay on the same KUSA logon through internal center transitions.
2. When ATC uses CPDLC, open the message and review all pages. If the message offers a supported response, verify and confirm the one you intend. STANDBY keeps the dialogue open. Use voice to clarify an unexpected message, an unavailable service, or a message that needs a reply the CDU does not offer.
3. When an actual flight need arises, open ATC INDEX → REQUEST. Enter a flight level, IAS or Mach, or one direct fix. Review the literal request, ATS unit and flight before SEND. A correlated STANDBY keeps the request pending. A final denial or accepted exchange closes it. A conflicting answer stays in the log and triggers recovery. Continue on voice to resolve it.
4. When leaving the station's service, resolve pending dialogues, select END and confirm. END RELAYED records the successful submission of LOGOFF. A new confirmed logon can follow. Check that prior messages archive and ACARS, the adopted OFP and accepted loadsheet remain available. When revisiting an ATS unit, verify that new uplinks may arrive without a reference after a correlated logon.
5. If END is blocked by an unresolved request or reply, use RESET and confirm the local reset. It retires local actions without transmitting LOGOFF. Keep voice available and confirm PEER CLOSED only after resolving remote state. If delivery was uncertain, reconcile via voice before any repeat or new logon.
6. Record the software, simulator and terminal revisions, facility, observed results and redacted protocol references for independent review. Document discrepancies separately from successful flows. The offline suite verifies the implemented behavior. Independent KUSA, other live facility and physical CDU acceptance remain pending. [Protocol evidence and limits](HOPPIE_ICD.md)


#### Partial KUSA acceptance

The operator reported a successful live KUSA logon on SoftCDU v0.8.8a. The Hoppie message log and CDU showed REQUEST LOGON, LOGON ACCEPTED, and CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION. The CDU showed an accepted logon with unavailable controller service. The operator later observed the FF767/PFP-4 integrated menu, ACARS LINK READY, fresh native telemetry and live KUSA LOGON ACCEPTED with controller service unavailable. Staffed two-way CPDLC, full hardware OOOI and authorized live dispatch receipt and timestamp interpretation remain pending. [Operator acceptance](TELEMETRY_ACCEPTANCE.md#v091-gate-to-gate-flight-and-reporting)


### v0.8.8b simulated handoff acceptance

Verify the feature during an authorized simulation session only after any required software approval. Use an independently implemented facility that supports explicit Hoppie HANDOVER. Keep the existing voice link available and follow the network and controller procedures. [Protocol and network requirements](HOPPIE_ICD.md#automated-facility-handoff)

- Confirm that ACT CTR shows the old facility and NEXT CTR shows the named target while a source dialogue is open. Review and respond to any actual source traffic normally. Verify that a response goes to the source.
- With the source dialogues finished, verify LOGOFF is relayed to the source and REQUEST LOGON to the target. The target becomes current only after a matching acceptance. Check that the ACARS connection, flight plan, and accepted loadsheet continue across the transfer. Repeat on the MobiFlight captain setup with native FMC displayed during the transition.
- Use offline fixtures for conflicting notifications, cancellation, timeout, a failed poll, and uncertain sends. On the CDU, CANCEL is available while waiting for source dialogues or a target reply. After a relayed target logon, reconcile its state through ATC before confirming closure and starting manually. An unsupported transfer can be completed using the existing manual workflow.
- Verify ordinary controller changes within KUSA without initiating another KUSA logon. Record endpoint and terminal versions and redacted observations. Independent live and physical handoff acceptance remain pending.

## v0.9.2 configuration, maintenance and rollback

Use SoftCDU **Session** to save a masked private Hoppie code or configure
local telemetry and landing observations. Restart after telemetry changes.
The Hoppie environment variable keeps its existing precedence. **Open
configuration folder** opens the active private settings directory.
**Export sanitized diagnostic summary** writes a fixed set of status
indicators. Keep raw journals and history local unless manually reviewed.

For Windows integration maintenance, run `python tools/integration.py verify`
from the extracted package. Use `--mobiflight` or `--xplane` to identify a
non-default installation. Verify lists component presence or package
differences and both script associations. Close X-Plane and MobiFlight
before explicitly invoking `repair`. The utility changes only the verified
757/767 association rows and creates a backup outside the Scripts tree.
Use `rollback --backup PATH` to restore the original bytes while current
mappings still match the repair. Missing runtime files follow the installation
procedure above. Unknown or duplicate mappings require separate review.
[MobiFlight mapping format](https://github.com/MobiFlight/MobiFlight-Connector/blob/b217f13aa0f1b6be992d8ce832706b1ebb394afa/src/MobiFlightConnector/Scripts/ScriptMappings.json)

Before upgrading, back up the runtime, simulator integration scripts and
the private OpenCMU directory. v0.9.2 reads version 1 flight records and
writes version 2 to support missing events. When rolling back the runtime,
restore the pre-upgrade current-flight file to use it on v0.9.1c. Keep the
v0.9.2 archive separately for later retrieval. List completed archive IDs
with `python tools/flight_history.py` and supply an ID to print its record.
The archive stores private flight data.

For hardware acceptance, verify actual FF757 and FF767 mapping detection,
exercise explicit repair and rollback with both applications closed, and
check native FMC coexistence after startup. Repeat a staffed session, transfer,
short native telemetry outage and two legs with a reused callsign. Verify
ENO6 syntax offline first and attempt a real logon only during authorized
operation with that facility. Confirm dispatch receipt and time interpretation
separately. [Detailed operator evidence](TELEMETRY_ACCEPTANCE.md)

### 0.9.2a graphical maintenance and flight history

Open SoftCDU **Configuration**, then **Session → Installation maintenance**.
Verify the detected folders or select the installed MobiFlight and X-Plane
directories. Review the associations and installed component status.
**Repair** requests confirmation before backing up and changing the 757/767
association rows. **Rollback** asks for a backup and confirmation, and
refuses mappings changed since the repair. Both operations require Windows
and check that X-Plane and MobiFlight have stopped.

Select **Session → Flight history** to review archived legs. Closed partial
legs are preserved when a new leg starts, including completed flights with
missing OOOI events. The reader labels these records INCOMPLETE and displays
known observations alongside missing events. Existing archives and private
settings stay in place on upgrade.

## Avionics presentation and rollback

In SoftCDU Configuration, open **Session → Avionics presentation**, or open
**CONFIG → AIRCRAFT** on the CDU. Choose the next-launch preset and save.
The running terminal retains its active preset and session until normal
restart. Existing profile-free settings default to Pegasus, with no
manual migration. To roll back the presentation, select **757/767
PEGASUS**, save and restart. Older OpenCMU versions ignore the new
`cdu` section.

The 747-400 preset can be exercised independently in SoftCDU. Native 747
FMC integration is outside this candidate. The selected simulator adapter,
telemetry, aircraft mappings, credentials and airline settings are separate.
[Avionics architecture](AVIONICS_PROFILE_ARCHITECTURE.md)

For v0.9.6 installation evidence see the [opt-in native FMC diagnostic procedure](NATIVE_FMC_DIAGNOSTIC.md).
