# OpenCMU v0.9.9 Alpha PAC assessment

The branch starts at OpenCMU `d91341c`, the v0.9.8 development candidate in draft PR #40. The candidate keeps the verified native FMC mapping registry empty. PAC contract evidence comes from `joemcf09/pac-acars` at `f2881fe42ff1dd1d06ddd6a094633ebcaaa65f3f`, including its desktop client, recorder, X-Plane source, dispatch helper, server routes and OCC-01 documentation.

## Delivered

- A PAC provider reads the desktop hello and booking printer contracts. It uses the existing PAC token and revocation interfaces. HTTPS validation and redirect rejection apply to all remote requests. A 30-second hello refresh with bounded backoff runs off the CDU path. Explicit disconnect and token failure remove the live view.
- The existing FLT INIT adopts the authorized booking and its attached SimBrief OFP into the existing local flight lifecycle. The private flight checkpoint stores the server, authenticated pilot and booking key, along with available registration, asset, release, shipment and dated-sector identifiers. Review confirmation and the inbox are scoped to the current booking. The existing flight store owns persistence and archiving.
- Existing received-message review displays PAC printer records with stable IDs, sender and PAC provenance. PAC and Hoppie are independent of PAC reporting selection and no printer record goes through Hoppie processing. Native printer display requires the effective native preference on the PAC booking. Review state for printer records is local to the connection.
- Both Boeing presentations use the same actions and layout components. The standalone SoftCDU needs no MobiFlight or cockpit hardware.

## PAC owner approval required

The current contract protects many operations with the pilot and booking timestamp. It does not give one client exclusive ownership of the telemetry stream. Two authenticated clients received success from start on one booking. A second start resets the shared in-memory tracking state. A completed recorder can also be replaced by another client. The start, live, checkpoint, complete and abort boundaries need a server-issued, booking-scoped tracking session and owner checks, with an explicit resume or takeover path. A legacy client must be prevented from replacing an active owned session.

Filing uses a server-side recorder and the current booking at request time. The existing PIREP uniqueness key and effect marker protect committed settlement. They do not identify the draft the crew confirmed. A retry after successful cleanup returned HTTP 400, so OpenCMU cannot distinguish a completed filing from a failed submission after a lost response. The filing boundary needs the expected booking and reviewed draft identities, and an authenticated receipt lookup or idempotent replay that returns the committed PIREP ID and state after cleanup. Keep existing release validation, scoring and settlement authoritative.

The OFP mutation fetches or imports an OFP for whichever booking is current. Native OpenCMU imports the OFP already attached in hello. Direct OFP updates and versioned release documents need a booking-scoped contract. The native communications journal accepts recorder events. Delay, diversion, maintenance, fuel and ETA still require the underlying dispatch operation. Enable native downlinks when the operation is applied authoritatively, with a single transport choice resolved on submission and stable event IDs across retries. These are proposed upstream boundaries for owner approval. The PAC source and production service were untouched.

## Recorder and telemetry evidence still required

PAC’s X-Plane source subscribes at 20 Hz, with normal recorder processing every 250 ms and approximately 50 ms during low approach and through 10 seconds after touchdown. PAC records takeoff windows, integrity events, a flight profile and contact evidence. OpenCMU's shared snapshot is approximately 1 Hz. Its optional faster landing stream supplies bounded observations for its local OOOI detector. It has not established parity for takeoff windows, flight-integrity scoring, bounce/contact analysis or PAC’s required fields such as heading, pitch, bank, gear, flaps, and both simulation speed and time-acceleration behavior. The shared source should gain only the missing fields and verified sampling windows. The upstream checkout declares no license for the recorder or dispatch code. Establish permission for direct reuse or implement wire compatibility and recorder semantics independently with fixture comparisons.

Native tracking, live map, PAC checkpoint upload, cancellation, recorder handover, PIREP submission, authoritative settlement parity and dispatch downlinks are gated. This candidate makes no PAC flight or communications writes.

## Verification and acceptance

- Baseline at `d91341c` passed 451 Python tests before implementation.
- Linux regression passed 459 Python tests, 16 mocked SoftCDU groups and the Lua router mock. The six PAC logical frames for each Boeing presentation passed clipping and overlap checks.
- The isolated loopback harness in `tests/pac_upstream_check.py` verified invalid credentials, OpenCMU sign-in, booking adoption and native loadsheet receipt over HTTP against the real PAC routes. It demonstrated the reference PAC recorder path through live, checkpoint save and restore, complete, scoring and accepted filing on synthetic data. One flight moved the tail to KCLT and added one cycle, three cargo-arrival records and one flight-pay row. A second filing created no additional PIREP or settlement effect. A replacement with the same flight number rejected the old start key. The reference abort removed the tracking session and retained its booking. OpenCMU export, comparative scoring and maintenance parity remain unverified.
- Run the same isolated contract check with PAC’s dependencies and `python tests/pac_upstream_check.py /path/to/upstream/pac-acars`. The harness creates a temporary PAC data directory, disables staging relays and binds only to loopback.
- Operator acceptance covers the supplied ZIP on Linux and Windows, X-Plane OOOI recording on the selected aircraft, and physical CDU navigation. Installed native FMC mappings still require their existing acceptance procedure. [Native FMC diagnostic](NATIVE_FMC_DIAGNOSTIC.md)
