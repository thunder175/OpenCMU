# Oceanic functional gaps

Companion to the unchanged [31 CPDLC requirements](CPDLC_FUNCTIONAL_GAPS.md).
Both profiles share these gates. All rows lack independent OpenCMU peer and
live acceptance for the proposed function.

| ID | Baseline evidence | Proposed proof | Remaining blocker |
|---|---|---|---|
| O01 | [Current position](POSITION_DATA_REQUIREMENTS.md) available in fixtures | Compare coherent observations and invalid states | Build-specific values, clock and freshness |
| O02 G24 | No verified waypoint sequencing | Distinguish LAST, TO and NEXT across revisions | Native route and crossing history |
| O03 G26 | POS RPT inactive, DM48 partial parser lead | Manual review and cancel with labelled sources | Field order, precision, mandatory groups and controller decode |
| O04 G20/G24 | Local altitude and speed obligations | Separate requested position reply, replay and cancellation | Uplink support and reference rules |
| O05 G30 | Clearance inactive | Regional entry request, amendment and negative response scenarios | Service rules, addressed endpoint and authorization |
| O06 G29 | No contract service | Test peer identity, consent, refusal and cancellation | Agreement grammar and build |
| O07 G29 | Aircraft-side periodic precedent | Virtual clock, replacement, cadence and silence | Independent ground handling and pacing |
| O08 G29 | Demand concept only | Duplicate one-shot with periodic active | Correlation and expiry |
| O09 G29 | Pressure altitude candidate | Level crossing and rearm fixtures | Event definitions, integrity, path and sampling |
| O10 | Separate Boeing profiles | [Navigation audit](V095_PAGES.md) including INOP keys | Pegasus reference and installation confirmation |
| O11 G28 | Native integration limited | Read-only comparison on each family | Adapter contracts, no clearance loading |
| O12 | Existing paced transport | [Peer gates](ADSC_INTEROPERABILITY.md#independent-acceptance-gate) per mechanism | Independent captures and separate approval |

## Oceanic entry study

Choose a documented simulation service and revision before fixing fields.
For a North Atlantic scenario compare the [natTrak pilot workflow](https://nattrak.vatsim.net/)
with current regional instructions. Record whether an entry notification,
request or explicit clearance is expected, applicable time window, address,
identity, entry fix and UTC estimate, requested level, Mach, route or track,
remarks and amendment rules. These are questions for validation, not a
universal payload. Keep departure clearance and airline messaging separate.

In synthetic exercises bind the reviewed request to the flight and service.
Distinguish pending, receipt, change requested, declined, explicit clearance
and unknown delivery. Compare returned route, times and restrictions to
the reviewed version. Preserve prior versions, correlate amendments and
quarantine stale replies. Require explicit confirmation for any supported
response. No duplicate submission on timeout, automatic route execution,
or clearance indication from receipt alone. If the supported channel is
external, keep it external and leave the CDU action unavailable.
