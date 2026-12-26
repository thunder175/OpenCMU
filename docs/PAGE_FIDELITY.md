# CDU page fidelity matrix

Honeywell's Pegasus FMS Pilot's Guide for Boeing 757/767 is the primary reference for ATC. The supplied OCR excerpt contains Section 17. BlueBird's 757 ACARS User and Training Guide v1.01 supplements the AOC page families that the supplied Honeywell excerpt does not document. BlueBird identifies its page figures as illustrative reconstructions. The layouts below are independently rendered for OpenCMU. Native FMC and SETTINGS frames belong to the simulator. The SoftCDU preview uses placeholders for them. The [generated page atlas](opencmu-page-atlas.html) inventories individual screens and states, shows visible LSKs and entry assignments, and includes the 24-column by 14-row frame for each.

The v0.8.9 comparison used the supplied Pegasus Section 17 excerpt for the Boeing 757/767 Pegasus installation and the existing BlueBird v1.01 figure audit for AOC. The BlueBird guide itself and Boeing 767 FCOM Revision 9 sections 5.40, 5.45, 5.50 and 11.34 were unavailable in this workspace. The prior project notes identify FCOM topics for later review. Configuration-specific datalink, dedicated terminals, distinct alert categories, and FCOM-specific dialogue terminology remain open. Existing ACARS, ATC and FMC COMM paths remain distinct, with native FMC controls left to the simulator. Network status wording is checked against the documented Hoppie transport and independent implementation evidence. [Hoppie interface and evidence](HOPPIE_ICD.md)

All layouts use original OpenCMU text and rendering. Green values and prompts, smaller labels and amber ACARS/config alerts use existing runtime colors. Entry fields use boxes or dashes where the application has no value. The shared scratchpad uses the bottom row, with line selection for transfer, CLR and DELETE. PREV/NEXT changes pages in lists and message review. Reviewed pages, network status and local verification are separate. Physical luminance, fonts, and timing are outside this offline assessment.

| Implemented screen family | Basis | Positions, page flow and intentional deviations |
|---|---|---|
| ATC LOGON/STATUS, all profiles | Pegasus 17-1 through 17-8 | Station at 1L and flight at 2L. Live pages show ACT CTR at 3R and NEXT CTR at 4R when known. The KUSA hub remains in ATS UNIT and ACT CTR shows dashes after hub acceptance because no controller identifier is available. Separate LINK, SERVICE and ATC SESSION fields represent Hoppie transport, station service and pilot session independently. These are simulation indications since Pegasus DATALINK STATUS at 6R describes avionics modes READY, NO COMM, VOICE and FAIL. 1R starts or ends when eligible, and 6L returns to INDEX. Live Simulation and the response-validation fixture verify logon separately. 6R opens the log when a live uplink is unread. Tail number, ADS and native FMC position gates are omitted. |
| CANCEL ATC TRANSFER | OpenCMU extension | Confirm cancellation from ATC LOGON/STATUS. A relayed target logon requires reconciliation before another logon. |
| ATC INDEX | Pegasus 17-20 | REQUEST at 2L, LOG at 4L and LOGON/STATUS at 5L. Requests appear in enabled offline fixtures and eligible Live Simulation sessions. Archive, test data and the local free-text tools are OpenCMU extensions. Live simulation shows INOP categories for functions awaiting simulator compatibility evidence. Printing and unavailable data-authority controls are omitted. |
| ATC LOG and archive | Pegasus 17-51 and OpenCMU extension | Right LSKs select the rendered entry. Each small header gives UTC, direction and status. Each large data row gives the first 21 characters and a right-LSK review prompt. RX/TX use the shared character set in place of arrow glyphs. Archive headers add the facility or date. Existing simulation status terms preserve distinctions such as relay delivery, uncertainty and confirmed pilot actions. Erasing, printing and automatic SEND status conversion are deferred. |
| ATC UPLINK / DOWNLINK | Pegasus 17-21, 17-22 and 17-37 | UTC heading, message body and page count. On the final reviewed page, eligible live replies use 4L for STANDBY, 5L for a negative reply and 5R for a positive reply. The label names the reply and opens a verification page. 6R opens the log. RELATED MSG follows a retained same-session MIN/MRN counterpart. Unsupported FMC loading, printing and armed reports are omitted. |
| VERIFY RESPONSE | Pegasus 17-25 | 5R confirms the reviewed action, 6L cancels. OpenCMU confirms supported responses with the ATS unit and local message ID. Diagnostic details report the latest uplink MIN. Reject reasons and free-text replies are omitted. |
| ATC REQUEST and request entry | Pegasus 17-30, 17-31, 17-32, 17-34 | Altitude 1L, speed 2L and route 4L. The shared draft groups request elements. Individual live elements use normalized flight-level, IAS, Mach and single-fix entry. Live offset is shown INOP. Verification pages cover every displayed offline draft page. No live offset, procedures, performance reasons or combined elements. |
| Voice request | Pegasus 17-28, 17-29 | OpenCMU keeps its 1R shortcut on the request menu and an offline entry/verify step. Pegasus accesses voice from the INDEX. |
| VERIFY ATC REQUEST | Pegasus 17-36 | Request review with SEND at 5R and return at 6L. Live Simulation displays the flight and station with the supported wire text. Offline fixtures retain their synthetic request forms. |
| VERIFY LOGON, END VERIFY, PEER CLOSED, SESSION RESET, LAB RESET | OpenCMU extensions | Explicit verification, cancellation and separate peer-reconciliation paths. RESET appears when a locked session has a recovery condition or a dialogue prevents ordinary closure. CONFIG → DIAGNOSTICS → ATC RECOVERY deliberately exposes local reset when eligible, including with diagnostic mode off. RESET requires explicit review and separate remote reconciliation. It sends no LOGOFF. |
| ATC TEST SCENARIOS, FREE TEXT, VERIFY TEXT | OpenCMU extensions | Offline synthetic scenarios and local test text. Live Simulation omits these actions. |
| ACARS MENU, MAIN OPS, PREFLT, INFLT, POSTFLT, COMMS, WX and ATS | BlueBird 01, 02, 06, 36, 41, 49, 55, 56 | Existing left/right LSK navigation with 6L return, including gated DISPATCH and LOADSHEET. Generic TELEX remains available with a manually entered recipient. |
| FLT INIT | BlueBird 07–09 | Flight, origin and destination use the documented entry rows. OpenCMU uses separate SimBrief review and explicit adoption. No crew entry or automatic aircraft initialization. |
| ACARS LINK STATUS, SIMBRIEF, OFP REVIEW, FUEL DATA and FLT WEATHER | OpenCMU extensions | Link state and planned data remain independent. ACARS link controls respect worker activity and CPDLC closure. Loadsheet and airline configuration actions follow availability and review. No FMC write. |
| METAR, TAF and D-ATIS | BlueBird 37–40, printed pages 290–292 for D-ATIS | Airport at 1L, WX SOURCE at 1R, DEP and ARR at 2L, SINGLE REPORT at 3L and SEND at 5R follow Figure 39. OpenCMU uses AUTO, VATSIM and aggregate REAL for the source categories. Either directional preference accepts common ATIS as described on page 291. CLR dismisses scratchpad results. STATIONS at 4R appears only when the reply requires a pilot choice. |
| Weather message review | BlueBird 40 and shared OpenCMU ACARS review | Review METAR, TAF and D-ATIS in the ordinary received-message inbox. Show receipt time, weather product and review status above the decoded bulletin. NEXT and PREV page through the bulletin. |
| Diagnostic mode and details | OpenCMU extension | CONFIG → DIAGNOSTICS saves a default-off display preference. DETAILS shows link and polling, protocol counters, hardware integration states and local journal status. Transmission confirmation reflects shared worker eligibility while message review remains available. |
| ATIS results diagnostics | OpenCMU extension | CONFIG → DIAGNOSTICS → ATIS RESULTS shows the last lookup's provider outcomes in the current connection. NEXT opens the VATSIM selector outcomes when available. |
| TELEX, OPS COMM, MX COMM, DISPATCH and message entry | BlueBird 42–45, 47 | Recipient at 1L, optional template at 2L and text editor at 2R. Editing and confirming are separate. Templates populate drafts only. Relay acceptance clears the submitted text and keeps the recipient. |
| Received, sent and message review | BlueBird 03–04 | Five rows with aligned category, UTC and status. The right LSK explicitly opens the record and changes NEW to OLD. The review header shows OPENED until the first visit to the final page, then keeps VIEWED across reopening and restart. VIEWED is local. D-ATIS review includes the original bulletin and CONFIG diagnostics shows selector outcomes. Sent history is an OpenCMU addition. |
| LOADSHEET STATUS, SEND, raw review, editions and sections | Airline-specific, PAC format optional | Explicit request confirmation and edition review. The raw message shortcut is 2R on SECTIONS to avoid crowding the summary label. All summary pages must render before acceptance. |
| LOADSHEET SUMMARY, FUEL DATA, PAYLOAD DATA, BALANCE DATA, OFP COMPARISON and RAW MESSAGE | Airline-specific, PAC parser | Source, edition and units remain visible across paginated sections. Raw history is separate. No computed loading or balance approval. |
| FLIGHT LOG, OOOI EVENT TIMES, FLIGHT TOTALS, PROGRESS REPORTS | BlueBird 34–35 and OpenCMU operational extension | Uses ACARS/AOC navigation and existing scratchpad and line-select conventions. Adds an event review and correction page, computed flight totals and relay outcomes for the active leg. Prompts depend on flight state. |
| OOOI CONFIG | OpenCMU configuration | Independent OUT/IN brake and beacon preferences, mandatory IN engine status and explicit authorization for the configured report recipient. |
| COMMS CONFIG | OpenCMU configuration | Shared provider selection on Pegasus and 747. CONFIG 6R and FLT INIT 5L open the page. ATC LOGON/STATUS identifies the selected operational link. Provider assignment is an OpenCMU control. |
| DEP CLEARANCE and VERIFY PDC | OpenCMU simulator extension | Shared departure entry and verification for BeyondATC on both Boeing layouts. The existing ATC uplink review presents the full clearance and explicit reply controls. This extension has no installed avionics page fidelity claim. |
| Crew fields, PERFORMANCE/WGTBAL, delay, closeout, diversion, in-range and ATS placeholders | BlueBird 09–30, 46, 48–54, 57–58 | The figures document context for unavailable functions. Inactive controls display INOP at the original menu positions. The ATS menu points pilots to the dedicated MENU → ATC interface for CPDLC. |
| System MENU, CONFIG index, AIRLINE, ACARS LINK, FLT PLANNING, ATC CONFIG, AIRCRAFT, DISPLAY, AOC OPTIONS, PROFILES, DIAGNOSTICS and ABOUT | OpenCMU extensions | Shared Python screens. ACARS LINK retains 1L. Airline edits use staged scratchpad values, verification and explicit save. WEATHER CONFIG provides staged source, direction and fallback editing. Provider flags live in private backend settings. Unsupported edits are visibly unavailable. Native MENU and hardware routing are unchanged. |

| AIRCRAFT STATUS, POS / ENVIRONMENT, AIRCRAFT STATE and FLIGHT PARAMETERS | OpenCMU engineering diagnostics | CONFIG → DIAGNOSTICS → TELEMETRY. 2R enters, PREV and NEXT page, 6L returns. Shows read-only values with explicit quality. Aircraft State displays live fuel and gross weight in LB and total fuel flow in LB/H. FLIGHT PARAMETERS shows optional capture state and occupancy alongside raw vertical speed and normal G. These pages use the shared logical display and do not model Pegasus operational functions. |

Generate the atlas with `python tools/build_page_atlas.py`. It includes original synthetic populated, empty, pending, accepted, error and recovery examples. Automated tests assert coverage, frame size, clipping, overlapping text, heading content and important navigation paths. The atlas is also included in the deployment archive under `docs/`.

## Boeing 767 FCOM Revision 9 comparison

Section 5.45, pages 1–40, was reviewed locally for the 0.9.2a refinement.
The Boeing material describes avionics workflow. The OpenCMU data link
still depends on simulator interoperability evidence.

| FCOM pages | OpenCMU behavior and deviations |
| --- | --- |
| 5.45.1–5.45.5 | ATC INDEX follows the left and right functional groupings. REQUEST, LOG and LOGON/STATUS use 2L, 4L and 5L. The archive occupies 6L in place of printing. OpenCMU separates Hoppie link, remote service and session states. Embedded ADS, tailored tail controls and uplink timing controls remain unavailable. |
| 5.45.6–5.45.10 | Uplink reading and verified replies preserve original message identity and distinguish relay and session outcomes. The shared renderer uses text statuses and explicit review. Native FMC loading and adjustable uplink aging are unavailable. |
| 5.45.11–5.45.19 | Common Request page opens dedicated altitude, speed, offset and route pages at 1L–4L. A valid scratchpad value can seed a supported field. The common page exposes erase at 5L and verify at 1R for a prepared live entry. Individual entry pages retain the OpenCMU verify key at 5R. Live requests are limited to one flight level, IAS/Mach or one direct fix. Offset inspection shows INOP. Block/conditional entries, heading, weather/performance qualifiers and full route loading are unavailable. |
| 5.45.20–5.45.27 | Shared draft review and supported response confirmation are explicit. Multipage review can handle offline draft elements. The simulator live transport accepts one catalog element. Free-form reports and DUE TO rejection composition are unavailable. |
| 5.45.28–5.45.32 | Expectation, position, report, clearance and voice categories are marked INOP on Live Simulation. Existing offline test operations remain separated. |
| 5.45.33–5.45.34 | Recent log and read-only archive preserve status, peer and time. Internal MIN/MRN references provide related-message navigation. OpenCMU uses separate log and archive views, with no printer. |
| 5.45.35–5.45.40 | Emergency controls indicate INOP. No simulator distress transmission or equivalent native-aircraft function is available. |

The generated atlas uses OpenCMU's own frames.

## v0.9.3 profiles

The supplied Pegasus excerpt uses printed 17-20 and 17-30 for ATC INDEX and
ATC REQUEST, at PDF pages 92 and 102. The 767 FCOM Section 5.45 starts at
PDF page 955 and ends at 994. Printed 5.45.2, 5.45.11 and 5.45.33 correspond
to PDF pages 956, 965 and 987. The BlueBird v1.01 guide was unavailable.
The inherited AOC fidelity record remains the documented basis for those
existing pages.

| Profile | ATC / AOC coverage | Evidence |
| --- | --- | --- |
| 757/767 Pegasus | Existing system menu, ATC and generic company pages, including native FlightFactor coexistence | Previous functional audit and 222-frame baseline comparison |
| 747-400 FANS | Reference-based ATC index and FMC COMM organization. Shared request and dialogue controllers, with archive access from ATC LOG. | Operator-supplied D6-30151-400 excerpt, printed 5.33.1–46 and 5.34.1–4. Offline simulation verification. Native 747 FMC integration and physical acceptance pending. |

The [combined atlas](opencmu-page-atlas.html) filters by profile. See the
[747 comparison](747_PROFILE_COMPARISON.md) and [proposed Collins requirements](737_COLLINS_REQUIREMENTS.md).

The [747 rendered-page review](747_PROFILE_COMPARISON.md) places clearance and voice at 4R and 5R, with live index 3R and 6R empty. Both FMC COMM pages show the current link at 6R. These changes apply only to the 747 layout.

## 0.9.4 offline Boeing pages

Rendered cross-checks used the [manifest](REFERENCE_MANIFEST.md) 767 Rev 24
5.45.13, .18 and .28 and 747 5.33.14, .17–18, .24 and .45. Both show
altitude at 1L, cruise climb and route heading on their respective 1R,
expectation speed at 4L and higher/lower/route at 2R–4R. Offset takes
side plus distance at 1L. Weather at 4R selects deviation on OFFSET,
while weather on CLIMB is a separate reason. Explicit 2L/3L climb and
descent choices avoid inferring intent from missing aircraft state.
Unsupported step, performance and separation actions are omitted.

The [offline guide](V094_ASSESSMENT.md) records the actual keys.
As of 0.9.4a the four Local ATC entry pages use only 6R verification. Live, legacy mock/lab and voice forms use 5R. Verification
still uses 5R SEND. The fixture banner occupies row 11, so page count
uses the preceding row. A populated draft blocks NEXT/PREV until erased
or reviewed. The fixture index preserves TEST CASES at 3L and uses 4R
for REPORT. Confirmations require manual values and never auto-send.
The existing live presentation and native integration limits still apply.

## 0.9.4a offset entry

Rendered D6-30151-400 5.33.13 and 5.33.17 (excerpt 16 and 20) show
1–99 NM and permit a distance alone. D632T001-56GEFF Rev 24 5.45.12
and 5.45.16 (PDF 676 and 680) describe 0–99 NM with an either-side
option. OpenCMU deliberately uses a common 1–99 NM range and requires
explicit L or R for both DM15 and DM27. The input adapter retains
zero-padded entries such as L020 and canonical L20NM. The numeric limit
applies before formatting distance and side in the local message. It
does not describe the relay or controller parser limit.

## 0.9.5 position and ADS-C lab

Reviewed the rendered 747 D6-30151-400 5.33.31 and .42 diagrams with
5.33.31–33 and .42–44 text, and 767 D632T001-56GEFF Rev 24 5.45.4 and
.30 diagrams with 5.45.4–6 and .30–32 text. The supplied 747 excerpt
and private 767 library describe particular installations. Honeywell
§17 and installation-matched 757 confirmation remain missing.

The shared [24 × 14 entry layout](V095_PAGES.md) distinguishes current
altitude on 747 from altitude at LAST on Pegasus using the 767 reference.
Only current pressure altitude can prefill FL. Ambient temperature is
an approximation for the temperature field. Separate temperature and
wind LSKs replace the historical fuel selection because fuel at LAST is
unavailable. Manual fixes and crossing fields, source stars, stream state,
6L return, 6R verify and 5R local record are simulator adaptations.
No company send, FMC COMM route integration or resend shortcut.

747 status places ADS on its logon page and 767 uses a further status page.
Both simulations use a dedicated local status view via 4R or NEXT, preserving
logon controls and authority indications. Local offer, acceptance, suspension
and cancellation exercise a synthetic peer only. No emergency selection,
ARM or external connection indication. Live layouts remain unchanged.

## 0.9.5a position entry and review

Rechecked the 747 5.33.42–44 and 767 5.45.30–32 references above,
including the rendered entry diagrams. Both describe defined geographic
points for TO and NEXT. The [common grammar](V095_PAGES.md) also permits
manual LAST for simulation in the absence of sequenced history. Prefix
and suffix normalization is local. A maximum 15-character point plus
manual marker leaves room for the opposing time on both profiles.

LAST FUEL INOP appears on entry and review. The reference quantity at
passage requires the lesser of calculated and totalizer fuel. Current
kilograms cannot establish either historical reading. Leave the field
unselectable and omit it from history until units and passage provenance
are verified. The countdown and manual source markers are local aids.
# v0.9.8 native route defaults

The existing Pegasus and 747 Local ATC POS RPT frames are retained. Verified
route defaults keep field provenance and explicit predicted ETA status;
asterisks continue to identify crew entries. No installed contract is enabled
in this candidate. Historical fuel remains in the bounded route event model;
the current POS RPT form has no fuel field. [Evidence and gates](V098_ASSESSMENT.md).

# v0.9.9 PAC booking review

OpenCMU adds a conditional PAC booking review to the shared FLT INIT on
Pegasus and 747-400. The PAC summary and printer provenance are simulation
extensions. PAC record review reuses the shared AOC inbox and FLT LOG.
The simulator build carries no evidence of installed PAC pages on either
avionics system. [PAC assessment](V099_ASSESSMENT.md)
