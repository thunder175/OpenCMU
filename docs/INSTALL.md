# Installation — v0.8.8 alpha

## Desktop quick start

1. Install Python 3.11 or newer with Tkinter. On Windows, open `Start_OpenCMU.bat` beside `softcdu.py`. On other systems run `python softcdu.py` in the source checkout or extracted ZIP. SoftCDU needs no pip packages. For hardware or the complete regression suite, install the dependencies listed in `requirements.txt` manually.
2. Choose **Development Lab** for an offline session. **Advanced options** selects Protocol Lab, Local ATC, Mock ATC, or Response Validation Mock. Select **Pagani fixture** or **Raw loadsheet fixture** to override the test airline for that launch. Configured airline uses your saved profile.
3. Choose **Integrated Preview** for the synthetic native MENU or **Configuration** to open the shared CONFIG pages offline. Use **Session → Back to startup selector** when finished. The selector remembers the offline transport and test-airline preference.
4. Choose **Live Simulation** only for an authorized simulation session. Local ATC with live ACARS is the default. Advanced options offers **Live CPDLC** for manual logon and uplink review, plus Controlled peer, KUSA probe and Response validation for coordinated testing. Confirm live permission for each launch before connecting. Close any other live runtime using the same callsign.

The desktop reads its usual private settings directory. Use `--settings-dir PATH` to inspect or configure a separate local directory. Live launches use the standard private credential lookup, with a masked prompt when no credential is available. TLS verification stays enabled. Install a trusted local CA for your environment if needed. SoftCDU history is temporary by default. `--persist-atc` enables local legacy history explicitly.

### Historical desktop launcher equivalents

| Previous batch file | Current startup choice or CLI equivalent |
|---|---|
| Start_SoftCDU.bat | Development Lab → Local ATC, or `python softcdu.py --offline` |
| Start_Live.bat | Live Simulation → Local ATC, or `python softcdu.py --live --local-atc` |
| Start_Integrated_Preview.bat | Integrated Preview, or `python softcdu.py --preview-integrated` |
| Start_Mock_ATC.bat | Development Lab → Mock ATC, or `python softcdu.py --mock-atc` |
| Start_Protocol_Lab.bat | Development Lab → Protocol Lab, or `python softcdu.py --protocol-lab` |
| Start_Live_CPDLC_Trial.bat | Live Simulation → Controlled peer, or `python softcdu.py --live --live-cpdlc` |
| Start_KUSA_Trial.bat | Live Simulation → KUSA probe, or `python softcdu.py --live --kusa-trial` |

`--live --live-sim-cpdlc` selects Live CPDLC. The older `--live --manual-cpdlc` spelling still selects it. For direct offline setup use `--configuration`. The historical batch wrappers remain in source for reference. Deployment includes one desktop batch file. The MobiFlight integrated entry point is separate.

### Development Lab quick start

- Use **Development → Flight and airline → Fetch synthetic OFP**. In FLT INIT → SIMBRIEF, review and ADOPT before connecting the fixture callsign. The lab uses a temporary synthetic OFP cache, even when private settings contain a SimBrief account or live preference.
- Connect offline at LINK STATUS. Use the usual CDU paths to compose TELEX, request weather and review message history. The scenario menu can deliver a test TELEX or weather message. For loadsheets, choose the matching airline fixture and confirm a LOADSHEET request first. Then inject a raw reply, PAC issue, revision, conflict, or flight-not-found reply.
- In Protocol Lab, use the synthetic DEMO station and confirm fixture acceptance. For external-style dialogue and recovery checks select Response Validation Mock, open the offline ACARS link, and use OCMUT1 or OCMUT2 as fixture stations. Accept or reject from the developer menu, then deliver one or several uplinks. Exercise replies, duplicates, conflicts, unavailability and interruption. To test uncertainty, withhold the next acknowledgement before confirming a response. Confirm peer closure in the CDU after the synthetic peer has been reconciled.
- Use **Development → Reset synthetic session** to reopen the same lab selection with fresh temporary state. Use **Documentation → Open offline page atlas** if the generated file is present. The atlas also opens directly from `docs/opencmu-page-atlas.html` in the ZIP.

## Existing physical installation (Windows, captain FF767 PFP-4)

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

FF767/PFP-4 enhanced MENU, selector routing, native FMC and native fallback passed at commit `171446d`. Use these DEMO checks for deployment regression and before attempting the separate v0.7.5 networked profile. Structured requests are available on the captain CDU in DEMO mode.

1. Select DEMO in the private configuration before starting. With the overlay flag absent, open native MENU and verify 1L FMC, 5R SETTINGS, MENU return and native scratchpad keys. Confirm the Python log reports a verified Lua probe even while the CDU is idle. Compare the native MSG lamp with its stock behavior.
2. Enable the flag and return to the verified native MENU. Check 2L ACARS, 3L local ATC and 4R CONFIG, one activation per physical press. Hold and release a selector while the MENU changes. Verify the release goes to the press recipient and no native button remains stuck. Repeat 1L FMC and 5R SETTINGS with the enhanced MENU visible. Use MENU to return from each OpenCMU page.
3. In an isolated test copy, suppress Lua probe echoes after the bridge has verified, while X-Plane continues running and the local WebSocket stays open. One way is to add a temporary elapsed-time guard to `echo_probe()` in the installed test Lua copy. Confirm a probe timeout appears in the Python log, the overlay disappears, native keys work, and native MSG still works while the OpenCMU MSG contribution clears. Check that an idle healthy session survives several probe cycles in the control run. Restore the original Lua script, reload it, wait for verification, and confirm fresh key presses work without replay.
4. Stop the Python script while an OpenCMU page is active. Verify native key routing returns after the Lua probe or heartbeat expires, typically about 2–3 seconds while Lua frames run. Restore the Python script and confirm native display recovery separately.
5. In a disposable test Lua copy, initialize both `sequence` and `event_cursor` to `99998` instead of zero. After verification, enter AOC with COMM (event 99999) and press A then B. Verify `AB` appears once, the legacy sequence wraps through 100000 to 1, and the cursor reaches 100001. Reload the original Lua script and confirm its zero baseline does not replay those keys. Do not ship the seeded Lua copy.
6. During frequent native frame updates, film or timestamp the physical key press and visible mode change. Compare v0.7.4c and v0.7.4d under the same conditions. Check transitions into and out of the enhanced MENU and record missed or double activations. WebSocket send completion does not confirm that the physical CDU has painted the frame, so press once and retry only after the display settles if a transition press is missed.
7. With an isolated display transport mock, hold an active frame send for more than one second while the socket stays open. Check that the writer withdraws the overlay and the status publisher sends zero before reauthorizing OpenCMU routing. Restore the transport and confirm the same writer reconnects and resends the font and frame. Keep the healthy display unchanged for several seconds as a control. During MENU publication, verify 2L, 3L and 4R presses are suppressed until armed and that a native press held before verification still releases to its original recipient.

### Experimental networked ATC on the captain CDU

Local ATC remains the default, including with live ACARS. To enable the controlled trial, add the following to the private `%LOCALAPPDATA%\OpenCMU\config.json` and restart the MobiFlight script. Replace `TESTPEER` with the callsign of a private, consenting test endpoint. Use the profile only where the simulation network permits controlled tests.

```json
{
  "mode": "live",
  "experimental_atc": {"profile": "controlled-peer", "peer": "TESTPEER"}
}
```

For the response-disabled KUSA profile, use `"experimental_atc": {"profile": "kusa-probe"}` with `"mode": "live"`. KUSA is preselected. To return to local ATC, remove `experimental_atc` or set its `profile` to `"local"`, then restart. Invalid trial settings leave local ATC available and preserve the configured ACARS mode. The Lua script, bridge datarefs and MobiFlight project are the same as in v0.7.4d.

1. **Connect and log on.** From ACARS HOME select 5R LINK STATUS. Enter your fresh pilot test callsign at 1L and connect at 5R. Open ATC with the existing ATC binding or native MENU 3L. In the controlled trial, enter the configured station at 1L. Confirm a different station is rejected, then select 1R START for the configured station. Verify `LOGON RELAYED` precedes `LOGON ACCEPTED` and that SERVICE remains `UNKNOWN` until there is service evidence. Keep the network's normal simulation communications available.
2. **Verify mixed traffic and MSG.** Have the cooperating peer send a benign uplink while you display native FMC. Verify MSG lights without changing the FMC page. Send or receive a benign ACARS TELEX through the same link. Enter ATC, review every uplink page, and confirm MSG clears only after all OpenCMU unread messages are reviewed, unless the native MSG lamp remains active. In the controlled trial only, choose and explicitly confirm one test response. Verify `RELAYED` locally and check receipt independently at the peer.
3. **Verify hardware and network recovery separately.** Interrupt the local bridge using the parked checks and verify native routing returns. Restore the bridge and confirm the session and unread log remain available when Hoppie stayed connected. In a controlled fault test, clear the Hoppie connection while reviewing an uplink, then reconnect ACARS. Verify `RECOVERY REQUIRED`, that the old response is unavailable, and that no message is resent. Use a fresh identity and relaunch for another trial after reconciling peer state.
4. **Verify termination and the KUSA guard.** In the controlled trial, close pending messages and select END, then CONFIRM. Verify `END RELAYED` and record `PEER CLOSED` only after independent verification. Local RESET records local closure and sends no logoff. In a separate approved KUSA trial, verify the logon and SERVICE indications are independent, including if the hub reports service unavailable. Verify that received messages can be reviewed and that no response controls are offered.

## Shared home SoftCDU runtime

Copy root `softcdu.py` to `%LOCALAPPDATA%\OpenCMU` and launch it there; it automatically finds `runtime/opencmu`. For use beside that file, copy the batch launchers from a deployment ZIP generated by `tools/build_release.py` (rather than source-layout batch files which expect a parent directory). See README in the deployment ZIP.

## Diagnostics

Native MENU capture is local at `%LOCALAPPDATA%\OpenCMU\native_menu_capture.json`. Scratchpad removed; inspect and redact before sharing. For an explicit manual capture create `capture_native_menu.request` in that directory while the native MENU is visible. Do not share credentials, private history or full cockpit projects.

### Native MENU acknowledgement regression check

Deploy the Python runtime and matching `OpenCMU.lua` from the same checkout. In DEMO, hold the native MENU visible for at least 30 seconds. Check for stable entries, then try 2L, 3L and 4R one at a time, returning with MENU between checks. Verify native 1L FMC, 5R SETTINGS, and dedicated ATC/COMM. Repeat after withdrawing and restoring bridge health. With the overlay disabled, verify native selector fallback and that held keys release to their original recipient.

For a reproduction, launch MobiFlight with `LOGLEVEL=DEBUG` in its environment and collect the OpenCMU and X-Plane/FlyWithLua log lines around the transition. Expect negative verification, a positive request with the same absolute token after the overlay send, and exact Lua acknowledgement before the next positive token. If it fails, include the request, readback and withdrawal reason with the Lua reservation and arming lines. Redact any identifying simulator data.

The trace shows PATCH duration, delivery time for the WebSocket acknowledgement and total time from PATCH start. The MENU lease uses no separate REST GET. An exact match arriving after 1.5 seconds may be logged as accepted if it arrives before the 1.9-second freshness cutoff and the current MENU remains eligible. A missing, mismatched or expired readback still leads to withdrawal. The Lua watchdog limits are unchanged.

For a zero readback on a positive token, capture the FlyWithLua line beginning `OpenCMU MENU positive not acknowledged` along with Python's lease, bridge probe and runtime heartbeat PATCH timings. The Lua diagnostic is rate-limited and includes the previous lease age, observed and verified tokens, heartbeat and probe ages, and native MENU validity. Use the Python and Lua from the same checkout to get both traces.

### SimBrief flight initialization

Add `"simbrief": {"username": "YOUR_SIMBRIEF_NAME"}` or `"simbrief": {"pilot_id": "123456"}` to the private OpenCMU `config.json`. This is an account identifier, not a password. The same settings root applies to desktop and captain hardware. Restart the application. Open ACARS OPERATIONS → PREFLIGHT → INIT FLT, then SIMBRIEF → FETCH OFP. The fetch uses the SimBrief service even if ACARS is in DEMO. Review the route and estimates, then select ADOPT OFP to update OpenCMU flight fields. Manual entry on FLT INIT remains available. FUEL DATA shows the adopted plan's estimates in source units. FLT WEATHER opens the existing METAR page for each entered airport. The local account-scoped cache can contain flight details.

### Airline profile and loadsheets

For Pagani Air Cargo add `"airline": {"preset": "pagani-air-cargo"}` to private `config.json`. Add optional `dispatch`, `maintenance` and `operations` callsigns supplied by the airline. A custom profile can specify `name`, `load_control` and `loadsheet_request` instead. Preserve your existing Hoppie and SimBrief settings in the same JSON object. Restart OpenCMU after editing.

Connect ACARS with the intended flight callsign. Open OPERATIONS → PREFLIGHT → LOADSHEET. Select REQUEST and CONFIRM. The Pagani preset sends a single TELEX with literal body `REQ LS` to `PACLD`. REQUESTED indicates a sent request awaiting review. REVIEW opens raw TELEX from the configured station received during that wait. Read it and select MARK RECEIVED only if it is the intended loadsheet. A different TELEX from the same sender can appear as a candidate. The inbox retains the original message. END WAIT marks the local request failed so you can deliberately start another. There is no automatic retransmission. Generic AIR-TO-AIR TELEX still accepts manual recipients.

### Cargo-sprint physical acceptance checklist

1. Deploy the versioned archive and matching runtime using the existing MobiFlight and Lua layout. Keep the last working archive for rollback. With ACARS in DEMO, verify native FMC, enhanced MENU stability, 2L/3L/4R, held-key release, MSG and native fallback. Verify structured ATC requests are offered in captain DEMO and absent from live CPDLC.
2. Open FLT INIT. Test manual entry, then fetch an approved SimBrief OFP. Review all route pages and confirm the fields change only after ADOPT OFP. Check source-unit fuel and estimated times against the OFP, and try origin, destination and alternate METAR shortcuts. With SimBrief unavailable, verify manual entry and any cached plan remain usable.
3. On an approved simulation account, connect with the intended test callsign. Verify the configured recipient and request before confirming one loadsheet request. Compare the raw reply with the sender's record and mark it received. Verify wrong-sender replies remain in the inbox, a failed send stays failed, and ordinary TELEX still works.
4. Keep the v0.7.5 controlled-peer physical CPDLC procedure separate. No live SimBrief, Hoppie or cargo loadsheet exchange was exercised by the automated tests.

### v0.8.1a flight-data checks

Changing the flight identity or any airport manually invalidates adopted OFP fuel and weights. Reopen OFP REVIEW and adopt the relevant plan to restore FUEL DATA. Disconnecting or changing flights clears the previous confirmed loadsheet from the workflow. Its raw message remains in ACARS history for the original callsign. The LOADSHEET SEND page displays the full literal request and recipient before CONFIRM.

SimBrief HTTPS uses the same trusted local `cacert.pem` lookup as Hoppie, including the OpenCMU data directory and the MobiFlight script directory. Install only a trusted CA bundle. Certificate and hostname verification remain enabled.

### v0.8.2 manual CPDLC profile

Use only an authorized cooperating simulation endpoint. In private OpenCMU settings, use `"experimental_atc": {"profile": "manual"}`. On the captain runtime also configure `"mode": "live"`. In SoftCDU the profile requires the explicit live launcher or `python softcdu.py --live --manual-cpdlc`. The default profile remains local. The existing controlled-peer and KUSA launch modes retain their behavior.

1. Complete the parked DEMO checks for native FMC, enhanced MENU and combined MSG. Connect ACARS under an authorized fresh simulation callsign. Check that generic TELEX and PACLD still work.
2. Enter the four-character ATS UNIT at 1L. Select START, review the station and flight, and confirm at 5R. Verify LOGON RELAYED, LOGON ACCEPTED or LOGON REJECTED, and the separate SERVICE field. Confirmation cancellation should leave the link idle.
3. Review a benign uplink and verify MSG across native FMC, AOC and ATC. Manual mode offers review without response controls, including at KUSA. Verify service-unavailable messages leave logon acceptance separately visible.
4. Select END and confirm the logoff. At END RELAYED, independently check that the peer closed the session before selecting PEER CLOSED and confirming. Enter a second ATS UNIT and verify that ACARS stays connected, old messages appear in the archive, and delayed traffic from the former station does not enter the current session.
5. In a controlled recovery check, verify that link reset or uncertain logoff prevents a new logon until the peer state is reconciled. Local RESET never confirms remote closure. A revisited station requires incoming packets to reference the current logon ID. Uncorrelated traffic remains in diagnostics. Physical and external interoperability have not been verified for this milestone.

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
3. With the accepted loadsheet and adopted OFP still active, perform the manual CPDLC station transition above with an authorized cooperating simulator endpoint. Verify both AOC records remain intact, generic TELEX still works, and manual CPDLC remains response-disabled. An ACARS reconnect should still clear the structured scope and preserve the historical TELEX. Combined physical acceptance remains pending.

### v0.8.4 experimental CPDLC response validation

| Profile | Where | Response capability | Session changes |
|---|---|---|---|
| Local | Default SoftCDU and captain CDU | Local simulation only | Local DEMO |
| Mock ATC or protocol lab | Offline SoftCDU | Synthetic responses. The lab also exercises ROGER, AFFIRM and NEGATIVE | Local fixture |
| Controlled-peer | Explicit existing live trial | Existing experimental responses to one cooperating endpoint | One trial session per launch |
| KUSA probe | Explicit existing live probe | Response-disabled | One trial session per launch |
| Manual | Explicit live profile | Response-disabled | Four-character stations, with independent closure reconciliation |
| Response validation | Explicit live profile | WILCO, UNABLE, STANDBY, ROGER, AFFIRM and NEGATIVE for eligible dialogues with consenting allowlisted test peers | Sequential sessions with independent closure reconciliation |

Run the offline checks from a source checkout. The same validation service can be tested without credentials or a network endpoint.

```sh
python -m unittest tests.test_response_validation -v
xvfb-run -a python -m tests.test_softcdu
```

Deploy the v0.8.4 runtime as described above. Keep the existing MobiFlight project and FlyWithLua script. Leave default operations on local ATC. For a separately coordinated test, merge the following keys into private OpenCMU settings. Replace the examples with actual test identifiers controlled by the cooperating parties. Each peer identifier must start with OCMUT followed by one to three uppercase letters or digits. Confirm consent and network authorization before setting `peer_consent`.

```json
{
  "mode": "live",
  "experimental_atc": {
    "profile": "response-validation",
    "peer_consent": true,
    "peers": ["OCMUT1", "OCMUT2"]
  }
}
```

SoftCDU requires `python softcdu.py --live --response-validation`. The captain CDU reads the configured profile on runtime startup. Credentials follow the existing private workflow. Remove `experimental_atc` or select `local` and restart to return to local ATC.

#### Coordinated simulation peer procedure

1. Agree on private test identifiers, benign synthetic text, an independent contact channel and a stop condition. Use a fresh pilot callsign for each launch. Never direct these exchanges to public ATC stations. Confirm the peer can reference the current logon MIN on its acceptance and subsequent uplinks.
2. Connect ACARS and enter the allowlisted peer in ATC LOGON/STATUS. Select START, verify peer and flight, and confirm. At the peer, capture the outbound logon MIN. Return a synthetic N or NE logon acceptance referencing it. Verify LOGON RELAYED, LOGON ACCEPTED and the separate SERVICE field. Repeat as a separate trial with a rejection and verify that no response is offered.
3. Send distinct WU, R and AN uplinks with positive unique MINs and the current logon MIN as MRN. Review all CDU pages and confirm a permitted response. Exercise STANDBY followed by a final response on one dialogue and another confirmation on a second pending dialogue. Verify each received downlink's body, N attribute and MRN against the originating uplink in the peer logs. The AFFIRM key previews and sends AFFIRMATIVE. Note the CDU's relay status separately from receipt at the peer.
4. Replay an identical uplink and then a conflicting pending MIN using benign text. Check that no duplicate response is possible. On a dedicated test session, send the exact informational unavailability notice, verify SERVICE UNAVAILABLE, and check that pending actions are withdrawn. Use offline mocks for lost acknowledgements and network failures.
5. Resolve pending dialogues, send END, check for N and a blank MRN on LOGOFF, and verify closure at the peer before selecting PEER CLOSED. Start the next allowlisted session and verify archived details are read-only. Try a previous reference only between the cooperating test endpoints and confirm that it cannot alter the current dialogue. Stop and reconcile through the independent contact channel if delivery is uncertain. Do not retry.

#### Physical CDU acceptance checklist

- Recheck parked native MENU stability, enhanced selectors, native FMC and SETTINGS routing, key latching, bridge watchdog and native fallback with the current simulator setup.
- Verify MSG annunciation from the mock or coordinated peer while displaying native FMC, AOC and ATC. Verify review and confirmation on the hardware, including PREV/NEXT, LSK selection after list updates, displayed peer and uplink MIN, STANDBY and final relay indications, and the read-only archive.
- Verify SimBrief OFP adoption and a structured PAC loadsheet remain available through peer closure and the next CPDLC logon. Verify generic TELEX and weather remain available and native FMC data stays untouched.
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

Verify launch from a directory containing spaces and confirm that the extracted archive contains only Start_OpenCMU.bat as its desktop launcher. Exercise the startup selector and the offline reset with synthetic data. Physical acceptance of the new configuration pages remains pending. Follow the parked hardware procedures above without changing the Lua router, hardware mappings, or MobiFlight startup. External automatic handoffs remain deferred and independent peer interoperability still needs validation.

### v0.8.7g weather acceptance

1. In Development Lab, open D-ATIS from WEATHER. Enter the airport at 1L, cycle AUTO, VATSIM and REAL at 1R, select DEP or ARR at 2L and send at 5R. Verify that ATIS PENDING gives way to the result. Dismiss ATIS RECEIVED with CLR, check that any typed entry reappears, and leave and reopen the page. Repeat the same request and check for a new notification. Read the report through RCVD MSGS or MSG when shown.
2. Exercise the unavailable and ambiguous fixtures. STATIONS appears at 4R only when a pilot choice is required. Use CONFIG → DIAGNOSTICS → ATIS RESULTS and NEXT to inspect provider and selector outcomes. Use WEATHER 1L for a separate METAR request.
3. On an existing installation, confirm saved BOTH is read as DEP and old provider-specific source preferences are read as REAL. Save a weather preference in CONFIG → FLT PLANNING → WEATHER to persist the migrated values and remove obsolete age and history keys. Provider flags stay in the private backend JSON. [Weather configuration reference](WEATHER_PROVIDERS.md)
4. In an approved live simulation retest, request KIND with DEP and ARR while general ATIS is available. Verify one selector per lookup and the original classification in retained metadata. At KCLT, send separate requests for DEP and ARR and verify at most two selectors per request. Verify KIAD no-data feedback and KRDU general retrieval when the corresponding conditions apply. Check that an older or undated VATSIM bulletin, when available, reaches the inbox with its original timestamp text.
5. Request METAR and TAF and review their inbox records. Check the product labels, UTC receipt time, punctuation and remarks. Verify repeated inbox visits keep messages NEW. Open one explicitly and confirm its row becomes OLD and MSG stays on while another message is unread. A multipage bulletin shows OPENED until NEXT reaches the final page. Reopen it after restarting and verify it still shows VIEWED.
6. On the physical captain CDU, confirm weather request controls, inbox navigation, MSG and native MENU/FMC return. Record the simulator, aircraft, CDU and OpenCMU revisions. Retest bridge fallback and recovery using the hardware procedures above.

For diagnostic capture, set `"diagnostics": true` inside the private `"weather"` object in `config.json` and restart. SoftCDU and MobiFlight write `weather-diagnostics.jsonl` in the active settings directory. It rotates at 128 KiB with one backup. See the [weather diagnostic reference](WEATHER_PROVIDERS.md).

December 7, 2026 v0.8.7e live simulation testing confirmed KIAD bounded no-data handling, KRDU general ATIS and independent KCLT arrivals and departures. KIND's general bulletin was rejected under DEP during v0.8.7e selection. Live v0.8.7f testing also exposed a METAR ACARS INFO wrapper in the inbox. The operator accepted the v0.8.7g SoftCDU baseline after the message review and scratchpad corrections. Physical verification and validation remain deferred.

### v0.8.8 independent CPDLC acceptance

For SoftCDU, select **Live Simulation → Advanced options → Live CPDLC** for read-only CPDLC review. For a captain CDU trial, merge `"mode": "live", "experimental_atc": {"profile": "live-sim"}` into the private settings and restart. The previous `manual` profile value is still supported. The profile sends confirmed logon and logoff messages and blocks all pilot replies and pilot-initiated requests. Use the existing Lua, MobiFlight and native MENU installation. Local ATC is still available on both terminals.

Use the [response-validation configuration](#v084-experimental-cpdlc-response-validation) for the following coordinated tests. Exchange only benign synthetic text with independently implemented, explicitly consenting endpoints. First agree on the authorized simulation network, endpoint and fresh pilot identifiers, an independent contact channel and a stop condition. Use distinct endpoint and pilot logs so receipt can be compared with the relay result.

1. On SoftCDU, connect ACARS and verify the pilot identity. Cancel one logon at VERIFY, then send a confirmed logon. At the peer, record the received reference. Return a matching acceptance or rejection. Confirm that LINK, LOGON RELAYED, peer acceptance and SERVICE show distinct states. Send an informational message and verify review and MSG.
2. Send two concurrent dialogues, then exercise each supported reply family with WU, R and AN fixtures. Review all pages. Test STANDBY and a final reply on one dialogue while the other is pending. Check the downlink at the peer for literal response text, N, and MRN equal to the selected uplink MIN. Record RELAYED and peer receipt as separate results.
3. Replay an identical packet, then send a conflicting packet with the same pending MIN. Verify one displayed dialogue and blocked replies after conflict. Check that recognized service withdrawal removes outstanding reply prompts. Use the offline suite to exercise queued sends, interrupted delivery and recovery without retransmission.
4. Close the dialogues and send a confirmed LOGOFF. Check N with blank MRN at the peer. Verify remote closure through the independent channel before selecting PEER CLOSED. Log on to a second authorized station, try a delayed packet with the old reference, and verify isolation, read-only archive access and continuity of the ACARS link, adopted OFP and accepted loadsheet. After link loss or uncertain delivery, reconcile the remote session before any new logon.
5. Record both software revisions, profile, outcomes and redacted message references. Where peer behavior differs, retain the restriction pending review and applicable simulation-network authorization. KUSA remains a separate response-disabled probe.

Hardware-in-the-loop verification and validation are deferred. When scheduled, repeat the parked hardware checks above on the target FlightFactor 757/767 setup. Check the three reply LSK positions, page-by-page review and displayed verification, combined MSG in native FMC and OpenCMU modes, watchdog fallback and recovery. The bridge does not acknowledge the physical display contents to OpenCMU.
