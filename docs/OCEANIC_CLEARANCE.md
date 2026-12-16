# Oceanic clearance feasibility

Scope is an offline CDU design study. No clearance page, service credentials,
web integration, automatic submission or controller response generator is enabled.

## Evidence and applicability

[VATSIM natTrak](https://nattrak.vatsim.net/) describes an external North
Atlantic request and delivery service. Its [project FAQ](https://github.com/vatsimnetwork/nattrak/blob/fa9e5de31fe58d55b3e74e3adbf1c2732aeece36/README.md)
excludes Hoppie CPDLC compatibility. The
[Gander simulation controller guide](https://knowledgebase.ganderoceanic.ca/controller/clients/vnaaats/nattrak/)
distinguishes pending and cleared lists and describes a regional time
window and voice fallback. A reminder message cannot establish a clearance.
Check current simulator instructions for each exercise. No universal time
threshold, transport, provider, region lookup or credential flow follows.

## Offline CDU concept for review

Keep live CLRNC inactive and preserve local REPORT at 4R. For future local
development use TEST CASES → OCEANIC STUDY. A reviewed scenario definition
would specify service revision, procedure (notification, request or
external-only), required fields, timing window, permitted channel and
fallback. Absent evidence selects unavailable. No runtime settings added.

| Page | Left column | Right column |
|---|---|---|
| ENTRY STUDY | 1L flight, 2L entry fix, 3L requested level, 4L track or route | 1R procedure, 2R ETA UTC, 3R Mach, 4R remarks |
| REVIEW STUDY | Compare request revision with earlier values, use NEXT/PREV for route text | 5R LOCAL RECORD only after complete review |
| LOCAL OUTCOME | Show pending, receipt, change requested, declined, uncertain or externally handled | No ACCEPT, SEND or LOAD action |

Reserve 6L return and row 11 for LOCAL SIMULATION ONLY. Use 6R review
on entry when eligible. Exercise route amendments, duplicate records,
late replies, missing time and midnight in fixtures. Keep external
outcomes outside OpenCMU. Test a second scenario with a notification-only
procedure and no clearance state. A future regional implementation requires
its own documented service agreement, peer tests and operator authorization.
