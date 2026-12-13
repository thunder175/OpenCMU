# 747-400 presentation comparison

The operator supplied `747-400_FCOM_Datalink_Reference.pdf`, a 55-page
excerpt of Boeing 747 Flight Crew Operations Manual D6-30151-400. The
excerpt includes October 1, 2009 revisions and pages retained from earlier
revisions. Its cover and revision record are outside the excerpt, so the
full manual revision designation could not be checked independently. Page
numbers below are the printed footer and the one-based position in the
supplied PDF.

| Subject | Printed pages | PDF pages |
| --- | --- | --- |
| Selected communications descriptions | 5.20.3, 5.20.4, 5.20.6 | 1–3, respectively |
| ATC datalink overview and index | 5.33.1–3 | 4–6 |
| ATC request and altitude, speed, offset and route pages | 5.33.12–19 | 15–22 |
| Request verification and transmitted-request review | 5.33.20–23 | 23–26 |
| ATC log and logon/status | 5.33.28–33 | 31–36 |
| Uplink, rejection and response verification | 5.33.34–41 | 37–44 |
| Position report and when-can-we-expect | 5.33.42–46 | 45–49 |
| FMC COMM pages 1 and 2 | 5.34.1–4 | 50–53 |

## ATC datalink

| Family | 747 reference | OpenCMU implementation and differences |
| --- | --- | --- |
| ATC INDEX | Emergency, request, report, log, logon/status and print at 1L–6L. Position report, when-can-we-expect, clearance and voice at 1R, 2R, 4R and 5R respectively. 3R and 6R are blank. | Live 747 menu follows those positions. Request, log and logon/status use the same keys as Pegasus. Other entries are inert and marked INOP, with abbreviated text where needed at 24 columns. The Pegasus free-text slot is absent from the live 747 index. Offline test tools remain in the fixture index. |
| Logon/status | Flight number, active and next center, logon at 1R, datalink status, ATC connection, tail number and ADS controls. | Both presets retain shared pilot confirmation, separately displayed authorities and simulator-specific session, link, service, transfer and recovery states. OpenCMU retains its soft return and logon/logoff handling. Tail editing and ADS controls are absent. |
| Request menu and dedicated request pages | Altitude, speed, offset and route at 1L–4L, erase at 5L and verify at 1R. The four entry pages form a sequential set and support conditional or composite entries. | Both presets use the established shared request controller and the same 1L–4L selection. The 747 presents voice at its index position as INOP. OpenCMU retains return through the common request menu and single-element entry. Offset, block altitude, timing and location qualifiers, weather/performance modifiers, and full native routes remain unavailable for live simulation. |
| Request verification and sent review | Multipage VERIFY REQUEST leads to a time-stamped transmitted request. | The 747 uses the documented verification title. Key placement, complete-review gating and transmission confirmation stay shared with Pegasus. Current-log review keeps the simulator sender and message status. |
| Uplink and response | Status and message text, response verification, stand-by, rejection reasons, and clearance loading where applicable. | Both presets use the existing multipage review, supported reply catalog and explicit response confirmation. The simulation review uses its established wording and controls. Native clearance loading and rejection reason composition are unavailable. |
| Current log and historical access | ATC log lists messages and has guarded erase. Printing is an index function. | Shared chronological log and message review retain the simulator history policy. In the 747 preset, 6R of ATC LOG opens the OpenCMU archive and 6R returns to the current log. In Pegasus the archive is reached from the index. Erase and printing controls are unavailable. |

## Company datalink

| Page | Reference functions | OpenCMU implementation and differences |
| --- | --- | --- |
| FMC COMM 1/2 | RTE 1 at 1L, descent forecast at 2L, route data at 3L, position report at 1R and link status. Route data is conditional on an active FMC route; uplink labels reflect received native products. | The OpenCMU system menu provides FMC COMM without binding a simulator FMC key. Route 1, descent forecast and position reporting are INOP. Native route data is omitted because the profile has no active FMC route source. 4R opens shared COMPANY AOC, an OpenCMU extension. |
| FMC COMM 2/2 | Route and wind requests at 1L and 2L, company route entry at 1R and link status. | NEXT PAGE and PREV PAGE navigate both pages. Route request, wind request and company route entry are visibly INOP. 4R opens the simulator link-status page. Both pages show actual OpenCMU link states and identify offline fixtures. |
| OpenCMU airline services | The reference describes FMC/company exchanges and aircraft-specific products. | COMPANY AOC leads to the generic operations hierarchy for TELEX, weather, SimBrief, load control, OOOI and flight history. These retain their existing service configuration and destinations. OpenCMU METAR/TAF and SimBrief are separate from native wind, descent forecast and route uplinks. |

The excerpt verifies the organization used for the index and FMC COMM.
Shared ATC entry, dialogue and review pages retain the simulator controls
documented above. The profile requires no Sparky adapter and has no native
FMC data path. Physical CDU acceptance remains pending.

## Reconciliation against rendered pages (2026-12-13)

On 5.33.2 (PDF 5), clearance aligns with LOG and voice with LOGON/STATUS.
The explanatory numbers skip the empty keys. On both 5.34.1 and 5.34.3
(PDF 50 and 52), the status value aligns with 6R, below the small label.
OpenCMU reserves logical rows 11 and 12 (zero based) for that pair and
moves the simulator clock, fixture marker and pending message cue up to
rows 9 and 10 on these two pages. The value follows the actual link.
Status is read-only here. The second page retains its separate 4R shortcut.
