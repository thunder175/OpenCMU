# 747-400 presentation comparison

This release provides a selectable 747-oriented simulator presentation in
SoftCDU. Its aircraft-specific reference comparison remains open. The
requested operator-supplied Boeing D6-30151-400, Revision 23, October 1,
2009, was unavailable in the workspace. Sections 5.20, 5.33 and 5.34,
the printed-to-PDF mapping, and 747-specific labels, ordering and LSK
assignments could not be verified.

| Family | Pegasus baseline | Provisional 747 preset |
| --- | --- | --- |
| System menu | ACARS, ATC, CONFIG | FMC COMM, ATC, CONFIG. FMC COMM opens the simulator's company-service entry. |
| ATC index | Shared request, log, and logon actions plus documented Pegasus-oriented INOP categories | A reduced index with the implemented shared actions. Archive is an OpenCMU extension at 6R. Offline fixtures retain their local tools. |
| Logon, log, review, responses | Shared status, confirmation, MIN/MRN context and archive behavior | Same handlers and frames outside the index. No claim about the missing reference's native layout. |
| Altitude, speed, route and verification | Shared validated single-element live requests | Same entry and protocol behavior. Offset remains INOP. |
| FMC communications | Generic ACARS operations | FMC COMM makes existing flight initialization, generic weather, TELEX and company AOC accessible. |
| Native routes, winds, forecasts, position | No native FMC integration for these services | INOP. No native FMC write, synthetic position or fabricated wind/forecast data. |
| Airline and flight services | AOC operations and phase menus | Company AOC opens the same operations. Loadsheet, SimBrief, OOOI and flight history remain accessible through existing paths. |

The FMC COMM entry is an original OpenCMU simulator extension. It does not
reproduce a specific airline's 747 installation. Sparky 747 integration and
physical 747 CDU acceptance require independent work. Selecting the profile
leaves the existing aircraft adapter and actual engine telemetry in place.

When the source is available, compare the index and the ATC and company
datalink page families directly. Confirm printed and PDF page numbers, then
record which labels, LSKs and navigation paths differ before changing the
provisional definition.
