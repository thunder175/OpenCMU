# Proposed 737NG Collins ACARS profile

The requested Delta Operations Manual Volume 1, Revision 21, June 9,
2008, was unavailable. SP.5, SP.5.3 and SP.5.4 are review targets supplied
by the operator. Exact printed-to-PDF references and line-select mappings
remain unverified. This proposal groups implementation work. It does not
establish a Boeing or Delta menu reconstruction. No 737 profile is registered.

| Proposed family | Reusable services | Outstanding dependencies |
| --- | --- | --- |
| Datalink index and received messages | ACARS link, inbox, outbox and TELEX | Verified Collins menu ordering, labels and key positions |
| Preflight and flight initialization | Manual identity and SimBrief, route/OFP review, existing load control | Verified operator prompts, addressing and loadsheet formats |
| En-route operations, weather and ATIS | METAR/TAF/D-ATIS, generic company messaging, existing telemetry | Reference check for trigger, display flow and service routing |
| Postflight, flight summary and flight log | OOOI, fuel, archive and partial records | Collins field ordering and dispatch format evidence |
| Miscellaneous, downlink categories and received messages | Existing message composition and review | Category names, formats and authorized simulated recipients |
| Delay, fuel and diversion reports | OOOI and fuel data can supply known observations | Verified forms, approvals, event semantics and airline transport |
| Position reporting | Actual telemetry where available | Verified payload, trigger and effects on the active flight |
| Maintenance | Generic airline maintenance TELEX | Operator-specific schema and approved simulated destinations |

A candidate application hierarchy for source review is:

- Datalink Index
  - Preflight → initialization, flight summary and load control
  - En-route → company messages, weather, ATIS and position reporting
  - Postflight → flight log, fuel and closeout
  - Miscellaneous → delay, diversion and maintenance
  - Received messages → inbox, review and replies

The future presenter can reuse one data link, the existing aircraft identity
and engine telemetry, and independent airline and adapter selection. Operator
specific destinations remain absent. Volume 1 ACARS documentation would not
establish comprehensive modern en-route CPDLC behavior.
