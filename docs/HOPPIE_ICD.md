# Hoppie simulation interface

OpenCMU uses Hoppie for flight simulation datalink. The relay carries messages independently of the aircraft simulation, through a single serialized worker shared by ACARS, Hoppie weather and CPDLC.

## Capability boundary: ADS-C (local study)

The current implementation supports the documented ACARS and CPDLC workflows; the [periodic demonstration](ADSC_INTEROPERABILITY.md) has no Hoppie path. A successful CPDLC logon, controller instruction to monitor CPDLC, or network surveillance coverage is not evidence of an ADS-C contract. Manual CPDLC position reports are a separate message-catalog enhancement.

Before enabling live ADS-C, corroborate the relay message format, compatible ground endpoints, contract lifecycle, report fields, timing, cancellation and authorization with independent simulation evidence. Reuse the single paced worker and fresh telemetry snapshots; do not send unsolicited reports, infer contract acceptance, or display fictitious active contract status. If interoperability cannot be demonstrated, retain offline-only fixtures and document the limitation. See [roadmap](../ROADMAP.md#oceanic-datalink-follow-on).

## Documented relay behavior

- The Hoppie technical reference describes the `connect.html` interface and the `logon`, `from`, `to`, `type` and `packet` fields. The logon code is private. `ping` checks the link without registering the station online. `poll` retrieves waiting messages. The queue can retain messages for up to 24 hours, depending on traffic volume. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)
- Hoppie recommends starting aircraft polls after an indication of crew readiness, randomizing polls between 45 and 75 seconds, and using a 15-second HTTP(S) timeout. After a poll timeout it advises waiting for the normal interval before trying again. Hoppie discourages bursts and routine use of `peek`. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)
- A callsign can be held by only one logon code in the same network. Hoppie documents a 100-second lock renewed by requests other than `peek` and `ping`, and the error text `callsign already in use`. A successful ping therefore cannot establish that a callsign is available. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)

## Corroborated implementation evidence

- The VATSIM Italy proxy uses HTTPS form POST fields, a 15-second client timeout, and a poll envelope of `ok {SENDER type {payload}}` repeated for each message. It parses `/data2/MIN/MRN/RA/text` as an opaque text payload after the header fields. A non-success relay response is separate from the contents of a CPDLC message. [VATSIM Italy proxy at 64cf4c3](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/hoppie.go)
- EasyCPDLC Modernized independently sends the same form fields. Its CPDLC reply uses a fresh message identification number (MIN), the received MIN as the message reference number (MRN), and response attribute `N`. Its logoff uses a blank MRN with `N`. Its WU, R and AN choices corroborate the reply families used by OpenCMU. [EasyCPDLC Modernized at 6e6d141](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L28592-L28609)

## OpenCMU transport policy

- The crew connects explicitly. After a successful ping, each normal poll uses a fresh 45–75-second interval. Requests share one worker and begin at least three seconds apart. The HTTP timeout is 15 seconds.
- The first poll failure keeps the normal delay. Consecutive failures use randomized 90–150, 180–300 and finally 360–600-second intervals. Each further failure uses the capped range. A successful poll restores normal ACARS polling. Existing CPDLC actions invalidated by an interruption still require session reconciliation.
- Explicit credential rejection, missing credentials or callsign conflict stops polling and clears the connection. Other poll errors degrade the link and use backoff. No failed TELEX, loadsheet request, or CPDLC transmission is automatically retransmitted. Relay success confirms submission to Hoppie. Peer receipt remains separate from relay acceptance. Reconcile delivery or closure with ATC if the outcome is uncertain.

## Unverified details

The exact credential rejection phrases, other than the documented callsign conflict, are compatibility cases and may vary by deployment. OpenCMU handles recognized rejection text and HTTP 401. Other HTTP errors can also originate upstream of the relay. The relay documentation and proxy framing do not establish peer-specific station addressing, session management text, or universal support for CPDLC requests. The timing and error tests use local fixtures.

## Operational requirements

- Use your own current Hoppie logon code and keep it private. Set the Hoppie account's network affiliation to the simulation network you intend to use. Network affiliation determines the callsign namespace. Hoppie's registration conditions require responsible use, roughly minute-rate polling and avoiding rapid retries or traffic bursts during a failure. [Hoppie registration and acceptable behavior](https://www.hoppie.nl/acars/system/register.html) · [Hoppie account settings](https://www.hoppie.nl/acars/system/account.html)
- Use the callsign of your connected flight and the ATS unit that offers CPDLC for it. Keep the working voice link required for fallback and follow the controller's instructions. Use one active OpenCMU runtime per flight callsign. [Hoppie FAQ](https://www.hoppie.nl/acars/system/faq.html)
- Confirm the simulation network permits the software, facility and intended service. VATSIM Code of Conduct A7 requires approved software to connect to or interface with its network. Check the applicable authorization with the network before use. A Hoppie account, selectable ATS unit and offline source review do not establish network approval. [VATSIM Code of Conduct](https://vatsim.net/docs/policy/code-of-conduct) · [VATSIM approved software](https://vatsim.net/docs/policy/approved-software)

## Live Simulation CPDLC

| Packet or dialogue | Evidence and OpenCMU behavior |
|---|---|
| Logon and logoff | Independent Hoppie pilot clients use a fresh MIN with blank MRN for `REQUEST LOGON` and `LOGOFF`. OpenCMU encodes these with Y and N respectively. An N or NE logon answer must match the pending station, flight and logon MIN. A confirmed logoff that Hoppie accepts ends the local dialogue and displays END RELAYED. If closure is unresolved, use voice and reconcile it before another logon. |
| New uplink and station revisit | The VATSIM Italy proxy documents blank MRN for a new message. After a fresh, correlated logon, the same rule applies when returning to a station. OpenCMU keeps known prior unreferenced packets for that flight and station out of the active dialogue, rejects references to retired transactions, and permits a reused peer MIN for different content in a new session. A first-seen delayed packet with blank MRN cannot be dated or tied to a session from the Hoppie envelope. Clarify unexpected text with ATC before replying. |
| Message identifiers | Sim-CPDLC and vUSAlink both increment counters past 63. OpenCMU keeps outgoing identifiers unique across sessions within the launch and uses the existing nine-digit codec range, with the last ID reserved for LOGOFF. No cycling or reuse is inferred. The FSDLP JSON examples use zero. The reviewed Hoppie senders start at one, and OpenCMU retains positive peer MINs for operational replies. |
| Pilot reply | WU, R and AN provide the corroborated reply choices after all pages are reviewed. The displayed choice is confirmed before sending. The downlink uses N and the originating uplink MIN as MRN. STANDBY keeps the clearance dialogue open. |
| Pilot request | The corroborated forms are `REQUEST FL350`, `REQUEST 250K`, `REQUEST M.78` and `REQUEST DIRECT TO ARTIP`, with Y and blank MRN. The CDU supports a flight level, indicated speed or Mach, or one direct fix. |
| Replies to pilot requests | The request MIN is the MRN for an answer. One request can be outstanding. Correlated N or NE STANDBY keeps it pending, supported UNABLE text closes it, and an eligible WU, R or AN reply opens a pilot response dialogue. Distinct final answers or conflicting content under the same MIN are preserved for review. The conflict retires the dialogue and invalidates queued replies before network I/O. Exact duplicates and later interim STANDBY messages do not replace the first final answer. |
| Recovery | A conflict, interrupted poll or uncertain send can require reconciliation. RESET is available when an unresolved dialogue prevents END or a session needs reconciliation. Deliberate recovery is available in CONFIG → DIAGNOSTICS → ATC RECOVERY. It retires local actions and sends no LOGOFF. Confirm PEER CLOSED only after resolving remote state. Unsupported messages remain available for review and never trigger a guessed reply. Automated transfers require the explicit command described below. |

The wire comparison used the [VATSIM Italy developer guide at 64cf4c3](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/docs/developer-guide.md#2-hoppie-wire-format), the [EasyCPDLC request builder at 6e6d141](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L19696-L19722) and [request encoder](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L20175-L20183), the [sim-cpdlc session implementation at c565bcd](https://github.com/robin24/sim-cpdlc/blob/c565bcd08d1d6827e4c51bc04019e8d585e7ae90/src/model/cpdlc_session.py), and the published [vUSAlink controller implementation](https://vatflow.io/vusalink/index.html).

### KUSA

KUSA is a selectable ATS unit on both terminals. Sim-CPDLC identifies it as the U.S. en-route facility, and the vUSAlink pilot guide directs aircraft to log on to KUSA over regular Hoppie using their own code. The hub distributes traffic among participating controllers, so pilots stay logged on across internal center changes. Flight Simulation Data Link Protocol documents the same facility identifier and describes its distinct JSON DLIC and CPDLC transport. OpenCMU uses the Hoppie wire format. [sim-cpdlc pilot README at c565bcd](https://github.com/robin24/sim-cpdlc/blob/c565bcd08d1d6827e4c51bc04019e8d585e7ae90/README.md#logging-on-to-a-station) · [vUSAlink manual at 3bb9984](https://github.com/djbrombizzle/vUSALink-App/blob/3bb9984d51c7d81ebeec944090ee63e5f597fe3a/MANUAL.md#3-for-pilots-connecting-to-kusa) · [FSDLP logon at 5764e98](https://github.com/fsdlp/spec/blob/5764e9837c639b4e07a5d4d7feaad3b68c4a172c/src/content/docs/cpdlc/logon.mdx)

The vUSAlink manual separates hub logon from staffed service. OpenCMU recognizes the documented ATC COMMS ESTABLISHED, CPDLC NOT IN USE and ATC COMMS TERMINATED notices. Once service is available, KUSA has the same implemented reply and request controls as other authorized facilities. Service withdrawal stops those actions while retaining logon unless the hub ends service. Correlated coverage denials, request timeouts with UNABLE and REVERT TO VOICE, and the documented voice-only denial are handled without another send. Keep voice available, especially in unstaffed airspace. [vUSAlink logon and traffic flows](https://github.com/djbrombizzle/vUSALink-App/blob/3bb9984d51c7d81ebeec944090ee63e5f597fe3a/MANUAL.md#22-logon)

KUSA-specific service notices and ordinary Hoppie dialogue forms have offline regression coverage. The operator confirmed initial live KUSA logon and unavailable controller service on SoftCDU and the FF767/PFP-4. Staffed two-way CPDLC and other physical interoperability checks remain pending. [Operator acceptance](TELEMETRY_ACCEPTANCE.md#v091-gate-to-gate-flight-and-reporting) The vUSAlink manual does not specify every packet's RA or MRN. OpenCMU still requires matching references for logon and pilot-request outcomes.


## Automated facility handoff

### Protocol comparison

| Source | Observed behavior and relevance |
|---|---|
| Hoppie standalone | The ATC client manual describes ground-initiated HANDOVER and automatic station switching by the aircraft. The pilot manual describes facility identifiers and logon. The public manuals establish the action but give no exact packet grammar or transaction ordering. [ATC connection management](https://www.hoppie.nl/acars/prg/atc/) · [Pilot client](https://www.hoppie.nl/acars/prg/air/) |
| FlyByWire | UM9998 is the Hoppie HANDOVER element with no response required. The ATC service waits for open source messages, attempts LOGOFF, then uses logon for the next facility and promotes on acceptance. Its source wait and timing are implementation choices. [ATC implementation at 975ef0a](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/atc/src/ATC.ts#L514-L576) · [Message elements](https://github.com/flybywiresim/aircraft/blob/975ef0a19f3eb54988ebe982bc2ec1b5183c63e3/fbw-common/src/systems/datalink/common/src/messages/CpdlcMessageElements.ts#L2660-L2672) |
| sim-cpdlc | Its pilot client accepts HANDOVER from the current station and logs on to the next without sending LOGOFF, assuming the old controller ends the dialogue. Its source notes that a CONTACT may still arrive after HANDOVER. [Session implementation at c565bcd](https://github.com/robin24/sim-cpdlc/blob/c565bcd08d1d6827e4c51bc04019e8d585e7ae90/src/model/cpdlc_session.py#L449-L508) |
| EasyCPDLC Modernized | Detects HANDOVER, extracts a facility, and sends a Y REQUEST LOGON with blank MRN. It has additional frequency and connection-text heuristics. OpenCMU uses only the explicit Hoppie command and correlated logon answer. [Handler at 6e6d141](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L34440-L34478) |
| vUSAlink and VATSIM Italy | vUSAlink's controller code emits NE `HANDOVER @ABCD@` for an explicit external transfer and expects LOGOFF. Its manual describes internal KUSA controller changes on the same hub connection. The VATSIM Italy proxy documents `HANDOVER @ABCD` between independent facilities and explicitly waits for LOGOFF. [vUSAlink controller implementation](https://vatflow.io/vusalink/index.html) · [KUSA internal handoffs](https://github.com/djbrombizzle/vUSALink-App/blob/3bb9984d51c7d81ebeec944090ee63e5f597fe3a/MANUAL.md) · [Italy proxy §9 at 64cf4c3](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/docs/developer-guide.md#9-leaving-the-fir) |
| FSDLP | The specification describes separate current and next authorities using DLIC, logon forwarding, and connection-management objects. It uses its own JSON transport. This supports the authority distinction, while Hoppie controls the wire implementation here. [FSDLP connections at 5764e98](https://github.com/fsdlp/spec/blob/5764e9837c639b4e07a5d4d7feaad3b68c4a172c/src/content/docs/cpdlc/connections.mdx) |

### OpenCMU sequence

1. An accepted Live Simulation session recognizes a complete `HANDOVER ABCD`, `HANDOVER @ABCD`, or `HANDOVER @ABCD@` in an N or NE CPDLC packet from the current facility. The flight and sender must match and the MRN must be blank or reference the current logon. Self-target messages are informational, including KUSA-to-KUSA. Frequency changes, positions, CONTACT, MONITOR, standalone NEXT DATA AUTHORITY text and ambiguous or composite text do not start a transfer.
2. The source remains current while its existing dialogues and pilot requests finish. New pilot requests are inhibited. After processing the entire poll, including possible follow-on uplinks or withdrawal, the worker sends the source N LOGOFF with blank MRN. On relay success, the source becomes inactive and the worker sends the target Y REQUEST LOGON with blank MRN. The link, aircraft callsign, and ACARS/AOC scopes remain in place.
3. Only an N or NE recognized reply from the target that references the newly issued logon MIN can accept or reject the transfer. Source dialogue records retain their original session and station. Late source traffic after LOGOFF and mismatched target replies are held in the diagnostic inbox. A late reply cannot change an ended or cancelled transfer.
4. OpenCMU allows six minutes to drain the source and dispatch the target logon, then six minutes from the relayed target logon for an answer. These are local policies. Expiration wakes the worker without sending an extra poll. Before dispatch, cancellation or source-wait timeout keeps the source as the last confirmed authority. After a relayed target logon, cancellation, timeout, or interruption requires reconciliation before any further logon. A definite rejection permits a manual logon. Neither an uncertain LOGOFF nor an uncertain REQUEST LOGON is retried automatically. Cancellation or a failed transfer suppresses further automatic attempts from that source session until a new logon.

The references disagree on source LOGOFF behavior. This release uses the explicit LOGOFF sequence documented for FlyByWire and the Italy proxy, while waiting for local open dialogues. Exact peer text, target reply references and remote behavior remain to be accepted live. The previously accepted KUSA SoftCDU result covered initial logon and service separation. It did not exercise transfers.

### Operator-observed logon denial

The operator reported that SCWB returned `/data2/8/3/NE/FLIGHT PLAN NOT HELD` in an authorized v0.8.8b simulation session. MRN 3 matched the outgoing logon. The previous build stayed in LOGON RELAYED and held the response in diagnostics. The corrected build records the original text as an unread ATC message and treats the exact text as a logon rejection, including during handoff.

The exact `LOGON REJECTED` and `UNABLE` outcomes agree with sim-cpdlc. The Italy proxy documents `UNABLE LOGON, REVERT TO VOICE` for logon and separately uses similar flight-plan wording for departure-clearance rejection. EasyCPDLC also recognizes `LOGON FAILED`. The coverage denial remains specific to KUSA. [sim-cpdlc session logic](https://github.com/robin24/sim-cpdlc/blob/c565bcd08d1d6827e4c51bc04019e8d585e7ae90/src/model/cpdlc_session.py#L506) · [VATSIM Italy developer guide](https://github.com/vatsim-italy/cpdlc-proxy/blob/64cf4c3c2bd2c3432011770e2552410e990c5b4b/docs/developer-guide.md) · [EasyCPDLC message handling](https://github.com/fresH229a/EasyCPDLC-Modernized/blob/6e6d141086cde345717d5c862be77b5cbcd43597/EasyCPDLC/MainForm.cs#L29706)

An otherwise unrecognized N or NE response matching the pending station, flight and logon MIN is visible in the ATC log without settling the logon or extending its reply window. A relayed manual logon has a six-minute local reply window, like the handoff target. Expiry enters recovery without an extra poll. Reconcile with ATC before confirming closure and trying a fresh manual logon. Synthetic regression fixtures reproduce the operator's exchange offline.


## v0.8.9 recovery and retention

Hoppie documents that polls retrieve queued traffic and how the callsign lock is renewed. The reviewed proxy and peer implementations establish relay framing and correlation rules. They provide no corroborated mechanism to recover an OpenCMU dialogue after a failed poll, establish what a failed HTTP exchange delivered, or restore the peer’s live authority after local reconciliation. OpenCMU resumes normal transport polling following a successful retry. It keeps previously retired CPDLC actions unavailable and requires manual reconciliation. It does not automatically replay a pilot request, response or logon. A Lua heartbeat failure affects physical routing independently. [Hoppie technical reference](https://www.hoppie.nl/acars/system/tech.html)

The in-memory live log retains unread entries, pending dialogues and recent reviewed history. Reviewed resolved records are pruned in batches to the newest 512. Separate SHA-256 fingerprints retain duplicate evidence for accepted packets in the current session and exact unreferenced replays across sessions, scoped to flight and station. Pending requests and their answer correlation remain separate from the display history. At 16,384 current uplinks or 65,536 unreferenced fingerprints per launch, a new packet that would exceed the applicable limit goes to the held inbox and the CPDLC session requires reconciliation. The limits are local protection policies. They do not change outbound MIN ranges, Hoppie cadence, or ACARS connectivity. The launch ledger has no automatic age-based eviction.

## Airline flight progress

The shared lifecycle can send cumulative `type=progress` messages to the
authorized dispatch station. Hoppie describes this payload as plain text
carrying OOOI times and ETA when known. OpenCMU sends flight identity, route
and the available times through the trigger. PAC-ACARS sends separate
dispatch acknowledgement messages as TELEX. Recipient interpretation of
OpenCMU's layout and live dispatch receipt remain operator acceptance items.
[Hoppie progress messages](https://www.hoppie.nl/acars/system/tech.html) ·
[PAC-ACARS Hoppie client](https://github.com/thunder175/pac-acars/blob/9016ff2ac20bf89d2fa0a90f59479259509346ae/hoppie.py)

Progress uses the existing serialized worker, credential processing, pacing
and request timeout. The connection must hold the recorded flight callsign.
Hoppie acceptance marks the packet relayed. Rejection, uncertain delivery,
manual corrections and restarted pending records produce no automatic
retransmission. The airline recipient and the operator's permission are checked
separately. [Flight lifecycle and eligibility](OOOI.md#airline-progress-reporting)

## Composition limits for v0.9.4 research

One CPDLC packet carries one MIN, optional MRN, one RA and a text body.
DM numbers identify catalog elements internally. The current requests
DM6, DM18 and DM22 send text with Y and a blank MRN. Responses use a new
MIN, original uplink MIN in MRN and N. Preserve dialogue and authority
checks even if text matches. The OpenCMU codec accepts up to 16,000
characters for the entire raw packet and 1–9 decimal digits per ID.
Relay, encoded byte and peer display limits remain unknown.

The [vatSys source review](CPDLC_INTEROPERABILITY.md) supports an offline
experiment with DM9 followed by DM65 separated by a space. The parser
tries whole text then space splits up to five elements. Ambiguity or
timeout can collapse the text to DM67. Five is a parser bound for this
revision only. Fixture newlines, slash delimiters and repeated packets
are not established composition conventions. Test one request MIN with
Y as a hypothesis. Require evidence that a matching MRN resolves the
whole reviewed combination and how conflicting attributes are handled.
Deny mixed obligations, unsupported members and every unapproved pair.
On partial or unclear response retain the original, show unresolved status
and require manual reconciliation. Never split, silently drop or resend.
Retain single-element live gating until an exact peer, order, size,
attribute and complete response path pass independent tests.

## 0.9.4 candidate boundary

Only DM6, DM18 and DM22 have live request family bindings. The existing
250K IAS spelling stays unchanged despite the [peer-specific mismatch](CPDLC_INTEROPERABILITY.md).
A prepared live draft retains the flight, peer, connection generation and
link epoch. Submission checks identity, session and the same context before
the existing worker guard runs. No peer detection or retry is added.

VirtualATC records the sole catalog pair DM9 followed by DM65 on separate
review lines in one local record. One simulated result addresses the
whole record. This neither defines a Hoppie separator nor establishes
partial reply handling. All other catalog pairs, orphan reasons, duplicate
members and live multiple elements remain disabled. Local report references
are synthetic record IDs, never Hoppie MRNs. Nothing is armed on restart.

## 0.9.4a verification boundary

[IAS comparison](CPDLC_INTEROPERABILITY.md#ias-compatibility-matrix-for-094a)
records the independent parser run. Preserve DM18 K on the live path.
Mock ATC simulates remote handling of its existing text exchanges. Protocol
Lab encodes its existing dialogue fixtures. Neither exercises expanded local
requests. Legacy structured drafts in these modes produce local records
only, with no mock-server delivery or protocol packet. Response Validation
exercises controlled dialogue paths without structured live requests.
