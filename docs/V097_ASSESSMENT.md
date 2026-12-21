# v0.9.7 Alpha development assessment

This increment starts from the accepted v0.9.6 Alpha baseline at `f8df77b`. BeyondATC remains opt-in through **COMMS CONFIG** on Pegasus and 747. ATC, AOC and weather selections remain independent. Hoppie defaults and working checkpoints carry forward. The supplied API v1.1 material was used privately to verify the interface.

## Implementation decisions

| Area | OpenCMU behavior |
| --- | --- |
| Relay and station validation | Use the documented local relay path for message operations and the separate weather paths. Requests use no Hoppie code. Outbound packets use lowercase for compatibility with older server builds. Logon and airport clearance validate the destination with a station probe, with no transmission after an unsuccessful probe. Current flight-plan airports are excluded from Center logon. |
| Poll and recovery | One serialized ATC worker consumes the queue with poll. It uses the current station or flight departure when available, and the server selector for the initial drain without a station. The default is five seconds. Set `"beyondatc": {"poll_seconds": 10}` in private `config.json` and restart to change it. Accepted intervals are 3–60 seconds, with exponential failure backoff capped at 120 seconds. Hoppie retains its existing pacing and poll policy. |
| Enroute replies | Documented unsolicited climb and descent instructions enter the existing reviewed WU dialogue when fresh and from the current authority. BeyondATC offers documented replies without STANDBY. Recheck the response deadline at send. Retain raw packet numbering in history. |
| Authority | CONTACT keeps its previous same-unit/different-unit review cues. HANDOVER retains the assisted sequence. After tuning and voice check-in, the crew confirms **TUNED** and OpenCMU sends one target logon. Only correlated acceptance promotes the target. Valid END SERVICE and LOGOFF retire the dialogue. OpenCMU does not tune radios. Keep BeyondATC's own auto-tune setting off to exercise manual tuning. |
| Weather | Distinguish missing reports from an unavailable airport and an invalid request. With both flight airports entered, requests are limited to departure and destination. BeyondATC D-ATIS is combined. Legacy weather providers retain their own options. |
| Flight leg | Explicit adoption of a reviewed SimBrief OFP can initialize a stored leg. The existing flight record remains authoritative for OOOI. An active record survives every import. Completed records archive through the existing store when a new leg starts. Dated imports use aircraft callsign and UTC scheduled departure date to avoid repeating an archived leg. For an undated or legacy record with the same flight and route, use the existing **NEW LEG** action when it truly is another leg. |

## Operator acceptance

1. Start a BeyondATC flight with a matching plan. Select BeyondATC ATC and connect with the flight ID. Adopt a reviewed SimBrief OFP from FLT INIT. On ATC LOGON/STATUS use **DEP CLEARANCE** at 3L for airport PDC. Verify the aircraft type and optional stand. Enter the current ATIS letter, select **REVIEW**, and send from the verification page.
2. Verify a SID and a vector clearance. Review every page before selecting WILCO or UNABLE. Check that a successful relay remains pending until confirmation. Confirm a station or flight-plan rejection, the voice prompt, and the handling of no reply. For FAA automatic DCL, start the FAA flight without a clearance, log on to KUSA, and review the resulting clearance without a separate airport request. Check the sender and reference fields for both forms.
3. On a supported Center frequency, review an unsolicited altitude instruction and verify an eligible acknowledgement. Check expiry, CONTACT and manual tuning, assisted inter-FIR transfer, END SERVICE and LOGOFF. Repeat with Hoppie AOC still active, and validate both CDU profiles and the physical CDU.
4. Verify departure and destination METAR and combined D-ATIS, unavailable weather and out-of-plan airports. Adopt a revised or repeated OFP while a leg is active and after completion. Confirm OOOI values and archive identity survive.
5. Record installed BeyondATC and simulator versions and exact failure and confirmation behavior. Airport telex requests have no client MIN, so clearance correlation uses the outstanding transaction, sender and destination. The candidate also requires confirmation to refer to the acknowledgement or clearance. Confirm any vendor-specific variants or timer differences before expanding that contract.

Installed acceptance remains pending. No live traffic was transmitted during implementation. The previously verified v0.9.6 native FMC work remains in the tree.

## Offline verification

The focused baseline passed 78 tests. During implementation the expanded targeted run passed 124 tests. The comprehensive candidate run passed 432 Python tests, all 16 mocked SoftCDU groups and the Lua router mock. Replays cover conventional SID and vector recognition, explicit PDC review and correlated confirmation, KUSA automatic DCL and voice fallback, station validation, weather status and airport scope, assisted transfer, and OFP leg deduplication and archival. These results establish offline behavior for the candidate.
