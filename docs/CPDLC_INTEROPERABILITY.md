# CPDLC interoperability evidence

Reviewed December 13, 2026. OpenCMU is a simulator client. An address accepted
locally can be offline or unavailable. A relay acknowledgement confirms that
the relay accepted a packet. Controller receipt and intent require separate
evidence.

| Implementation | Uplink evidence | Downlink evidence | Verification level |
| --- | --- | --- | --- |
| OpenCMU v0.9.2 | Correlated logon outcomes, supported instructions, service notices and authorized HANDOVER | Existing logon/logoff, supported replies, flight level, IAS or Mach, and single-fix direct request | Offline fixtures verify packet, authority, MIN/MRN and duplicate handling. December 12 live evidence applies to accepted v0.9.1c and the observed exchange only. [Acceptance](TELEMETRY_ACCEPTANCE.md) |
| Hoppie relay and ATC client | Relay packet envelope and routing | Relay packet envelope and routing | Published transport documentation. Client-specific acceptance of individual requests is separate. [Technical interface](https://www.hoppie.nl/acars/system/tech.html) · [ATC client](https://www.hoppie.nl/acars/prg/atc/) |
| VATSIM Italy proxy `64cf4c3` | Documented explicit HANDOVER and LOGON outcomes | Documented Hoppie request forms and reference fields | Implementation and developer documentation. [Developer guide](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/docs/developer-guide.md) |
| vUSAlink/KUSA `3bb9984` | Controller and service availability notices, hub routing and external HANDOVER | Hoppie pilot logon documented. The manual establishes no comprehensive downlink grammar | Operator verified hub logon and unavailable service. Per-element controller support beyond observed exchanges remains unknown. [Pilot and controller manual](https://github.com/djbrombizzle/vUSALink-App/blob/3bb9984d51c7d81ebeec944090ee63e5f597fe3a/MANUAL.md) |
| FlyByWire `975ef0a` | HANDOVER and authority handling in source | Aircraft message definitions corroborate wire forms | Source-code evidence for an aircraft client. [ATC implementation](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/atc/src/ATC.ts) |
| vatSys CPDLC Plugin `a1afde2` | Plugin documents an intermediary relay server | Server setup documents a Hoppie station and account. Per-element parsing remains unverified | Documented integration path. [Plugin overview](https://github.com/YuKitsune/CPDLCPlugin/blob/a1afde2120b21aeb5baf198a10af96f1d4b9dead/README.md) |
| TopSky, deployed revision unknown | No versioned evidence tied to the operator's observed stations | Parser forms and outcomes unknown | Station observations alone cannot identify controller software |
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

The locally supplied Honeywell Pegasus Section 17 covers ATC index, logon and
request navigation. Boeing 767 FCOM Revision 9 5.45 was unavailable for direct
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
