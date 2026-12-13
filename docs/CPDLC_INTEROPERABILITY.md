# CPDLC interoperability evidence

Reviewed December 13, 2026. OpenCMU is a simulator client. An address accepted
locally can be offline or unavailable. A relay acknowledgement confirms that
the relay accepted a packet. Controller receipt and intent require separate
evidence.

| Implementation | Uplink evidence | Downlink evidence | Verification level |
| --- | --- | --- | --- |
| OpenCMU v0.9.3 | Correlated logon outcomes, supported instructions, service notices and authorized HANDOVER | Existing logon/logoff, supported replies, flight level, IAS or Mach, and single-fix direct request | Offline fixtures verify packet, authority, MIN/MRN and duplicate handling. December 12 live evidence applies to accepted v0.9.1c and the observed exchange only. [Acceptance](TELEMETRY_ACCEPTANCE.md) |
| Hoppie relay and ATC client | Relay packet envelope and routing | Relay packet envelope and routing | Published transport documentation. Client-specific acceptance of individual requests is separate. [Technical interface](https://www.hoppie.nl/acars/system/tech.html) · [ATC client](https://www.hoppie.nl/acars/prg/atc/) |
| VATSIM Italy proxy `64cf4c3` | Documented explicit HANDOVER and LOGON outcomes | Documented Hoppie request forms and reference fields | Implementation and developer documentation. [Developer guide](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/docs/developer-guide.md) |
| vUSAlink/KUSA `3bb9984` | Controller and service availability notices, hub routing and external HANDOVER | Hoppie pilot logon documented. The manual establishes no comprehensive downlink grammar | Operator verified hub logon and unavailable service. Per-element controller support beyond observed exchanges remains unknown. [Pilot and controller manual](https://github.com/djbrombizzle/vUSALink-App/blob/3bb9984d51c7d81ebeec944090ee63e5f597fe3a/MANUAL.md) |
| FlyByWire `975ef0a` | HANDOVER and authority handling in source | Aircraft message definitions corroborate wire forms | Source-code evidence for an aircraft client. [ATC implementation](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/atc/src/ATC.ts) |
| vatSys CPDLC Plugin `a1afde2` | Plugin documents an intermediary relay server | Server setup documents a Hoppie station and account. See pinned parser review below | Documented integration path. [Plugin overview](https://github.com/YuKitsune/CPDLCPlugin/blob/a1afde2120b21aeb5baf198a10af96f1d4b9dead/README.md) |
| TopSky 2.2 manual | Level clearance example | Explicit supported and excluded classes below | Deployed revision unknown |
| FSDLP `5764e98` | Separate CPDLC protocol model | Separate logon protocol | Useful for comparison. [Protocol specification](https://github.com/fsdlp/spec/blob/5764e9837c639b4e07a5d4d7feaad3b68c4a172c/src/content/docs/cpdlc/logon.mdx) |

`ENO6` is operator-reported. The manual and automatic logon paths accept it
in offline tests. Live acceptance is outstanding. CONTACT, CURRENT ATC UNIT
and NEXT DATA AUTHORITY have no new authority-granting parser. The existing
quarantine retains unsolicited BELUX traffic and its sender. Diagnostics
show a quarantine count. A verifiable sender and message classification
with independent authority boundaries would be required for an advisory inbox.

The catalog enables the existing individually corroborated requests. Heading,
weather and performance modifiers need evidence for downlink grammar,
expected responses and correlation before enabling them. Multiple-element
live composition, block and conditional altitude, full offset and weather
deviation, expectation queries, report management, position and conditional
reports, rejection with reason, ADS-C, emergency, and oceanic/departure
clearance flows remain deferred. Native FMC route loading, EICAS, simultaneous
CDUs and new hardware targets remain outside this increment.

At the initial 0.9.2 review, the supplied Honeywell Pegasus Section 17 covers ATC index, logon and
request navigation. Boeing 767 FCOM Revision 9 5.45 was then unavailable for direct
comparison. The v0.9.2 index groups operational entries and marks unavailable
categories INOP. The layout remains an OpenCMU implementation pending full
757/767 comparison. [Page fidelity](PAGE_FIDELITY.md)

## 0.9.2a heading and reason-modifier review

The locally supplied Boeing 767 FCOM Revision 9, 5.45.13–5.45.19, establishes
where altitude, speed, offset and route entries belong and where modifiers
appear. It supplies aircraft-side workflow evidence. FlyByWire's source at
`975ef0a` names DM70 for heading, DM65 for weather and DM66 for aircraft
performance. That is independent aircraft-client serialization evidence.
The reviewed Italy proxy guide establishes familiar request and handover
formats. It does not establish equivalence for those new forms across
deployed controllers or the correlation of a combined request and reason.
The catalog and standalone validated live formats stay unchanged.
[FlyByWire elements](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/common/src/messages/CpdlcMessageElements.ts#L1055-L1095) ·
[Italy proxy wire guide](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/docs/developer-guide.md)

The receipt, rejection and correlation behavior of those elements still
requires controller-side evidence. Unsolicited advisories remain in the
bounded quarantine.

## Peer review on 2026-12-13

Evidence for [individual requirements](CPDLC_FUNCTIONAL_GAPS.md) is directional.
Public files were inspected statically. No external client was executed or
contacted. Existing OpenCMU mocks exercise our implementations only. No new
coordinated exchange or live acceptance is recorded. FlyByWire, EasyCPDLC
and FSDLP citations are inherited. FSDLP needs a separate protocol adapter
and compatibility study before any reuse.

- **Hoppie.** The unversioned API above describes store-and-forward transport.
  The ATC page lists installer 1.5.1 (2012-11-01) and current-message
  workflow. Neither establishes an element grammar. Italy proxy 64cf4c3
  [packet code](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go)
  preserves slashes in the body. This establishes framing only.
- **TopSky.** [Data Link Functions 2.2 §§2.1–2.3](https://downloads.vacc-austria.org/wiki/Manuals/TopSky%20plugin%20for%20EuroScope%20-%20Data%20Link%20Functions.pdf)
  documents level, heading, direct, speed, urgency and text downlinks.
  It illustrates level handling including standby and refusal. Recognized
  exclusions include expectation, discretion, own separation, cruise climb,
  block or conditional levels, offsets, weather deviations, track, speed
  ranges, voice requests, procedures and position reports. These may close
  automatically as unsupported. An unrecognized form may instead wait as
  free text. No precise grammar or current deployment inferred.
- **KUSA.** The pinned manual above places routing in a hosted hub.
  The public Windows companions do not establish that hub's parsing.
  Obtain hub build, service availability, supported forms and response traces.
- **vatSys server a1afde2.** The [parser](https://github.com/YuKitsune/CPDLCPlugin/blob/a1afde2120b21aeb5baf198a10af96f1d4b9dead/source/CPDLCServer/AcarsConnections/Hoppie/HoppieDownlinkParser.cs)
  uses [templates](https://github.com/YuKitsune/CPDLCPlugin/blob/a1afde2120b21aeb5baf198a10af96f1d4b9dead/source/CPDLC.Messages/DownlinkElements.cs)
  excluding 64, 67, 68 and 73. It strips @, normalizes whitespace and case,
  trims terminal periods and tries specific patterns before broad fields.
  [Test source](https://github.com/YuKitsune/CPDLCPlugin/blob/a1afde2120b21aeb5baf198a10af96f1d4b9dead/source/CPDLCServer.Tests/AcarsConnections/Hoppie/HoppieDownlinkParserTests.cs)
  covers climb, descent alias, offset, direct, weather routing and climb
  plus weather. Bare 350 is ambiguous. Check OpenCMU's trailing K explicitly
  because the speed regex accepts KT or KTS and does not specify lone K.
  The [receiver](https://github.com/YuKitsune/CPDLCPlugin/blob/a1afde2120b21aeb5baf198a10af96f1d4b9dead/source/CPDLCServer/Cpdlc/Downlinks/DownlinkReceivedNotificationHandler.cs)
  looks up an open uplink dialogue by reference and starts a new dialogue
  on a miss. A downlink appearing in a list cannot prove successful matching.

## Draft developer inquiry (unsent)

Which deployed build and Hoppie endpoint do you support? Could you share
sanitized accepted and rejected downlinks for IAS, heading, directed levels,
reasons, expectation queries and reports, with the resulting controller
display and reply packets? Please include units, separator and size limits,
RA and MRN rules, unsupported or partial handling, and any isolated test
endpoint available for coordinated verification.

## v0.9.4 implementation decision (2026-12-13)

The pinned vatSys parser builds anchored patterns. Its speed token for
integer IAS accepts bare digits, KT or KTS with optional spacing. The
existing OpenCMU **250K** cannot match that DM18 pattern. Bare 250 could
also match a level. The offline token probe in tests/test_cpdlc_catalog.py
checks this distinction. It does not execute the controller or predict
how fallback text will be displayed. Keep the existing K suffix and
Mach spelling. Do not silently retry with KT, guess the peer by station,
or change the default until coordinated tests establish outcomes for
both forms with each supported peer.

Public reference and parsing evidence remains as listed above. The
[gap matrix](CPDLC_FUNCTIONAL_GAPS.md) records implementation separately.
Tests exercise OpenCMU packet formation and synthetic session behavior.
For the original 0.9.4 review, no external controller execution, new controller-client compatibility,
coordinated testing or live acceptance is claimed. The inquiry remains unsent.

## IAS compatibility matrix for 0.9.4a

Checked 2026-12-13. Keep the existing live DM18 spelling. **No common
replacement is established.** The parser result below identifies an element,
not the controller display, an acknowledgement or a matched response.
TopSky 2.2 documents a speed request class only. The Hoppie client and KUSA
evidence above do not establish suffix handling. No geographical or facility
rule selects an encoding.

| Body after REQUEST | Aircraft-side serialization evidence | vatSys parser source | Independent offline execution | Coordinated test | Live acceptance |
|---|---|---|---|---|---|
| 250K | OpenCMU golden packet | K alone excluded from speed | DM67 free text | Open | Open |
| 250 K | None established | K alone excluded | DM67 free text | Open | Open |
| 250KT | FlyByWire accepts this entry and removes KT | Explicit speed token | DM18 | Open | Open |
| 250 KT | OpenCMU normalized value before K conversion | Explicit speed token | DM18 | Open | Open |
| 250KTS | None established | Explicit speed token | DM18 | Open | Open |
| 250 KTS | None established | Explicit speed token | DM18 | Open | Open |
| 250 | FlyByWire DM18 path below | Speed and altitude patterns overlap | DM67 free text | Open | Open |
| M.78 | OpenCMU Mach golden control | Mach pattern | DM18 | Open | Open |

Aircraft evidence is static for FlyByWire 975ef0a. The [A320 speed page](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-a32nx/src/systems/instruments/src/MCDU/legacy_pages/atsu/A320_Neo_CDU_ATC_SpeedReq.ts#L33-L46)
passes the [formatted speed](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/common/src/components/InputValidation.ts#L377-L382)
to DM18. The [network formatter](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/common/src/messages/CpdlcMessage.ts#L80-L92)
substitutes that value. This does not establish a universal grammar.

### Reproducing the separate controller parser experiment

Use an isolated net10.0 console project with implicit usings and nullable
enabled. The run used .NET SDK 10.0.405 on Linux with no NuGet sources.
From [vatSys CPDLCPlugin a1afde2](https://github.com/YuKitsune/CPDLCPlugin/tree/a1afde2120b21aeb5baf198a10af96f1d4b9dead/source)
include unmodified CPDLC.Messages/*.cs, CPDLCServer/Cpdlc/ElementIds.cs
and CPDLCServer/AcarsConnections/Hoppie/HoppieDownlinkParser.cs.
For each first-column value call
`CPDLCServer.AcarsConnections.Hoppie.HoppieDownlinkParser.Parse("REQUEST " + value)`
and inspect every returned Id and Parameters. Each case produced one element.
The isolated run used synthetic bodies without a relay, controller UI,
deployed server or station. The repository Python token probe remains a
separate regression check. No third-party code is bundled.

Before changing live behavior, test the legacy spelling and explicit units
with cooperating versioned peers, including recognition, display, rejection,
standby and final MRN correlation. Never retry with another suffix automatically.
