# OpenCMU 0.9.1b Alpha assessment

This stabilization starts at PR #28 baseline `8cc54e3`. It retains the accepted flight lifecycle, FlightFactor integration and live CPDLC state machine.

| Deficiency | Correction |
| --- | --- |
| A sent TELEX remained armed as a draft | The shared worker signals acceptance to the originating CDU. The accepted text clears, the address stays, and concurrent edits remain intact. A failure, cancellation or uncertain exchange retains the draft. Explicit confirmation and the busy gate prevent an extra press from sending another copy. |
| ATS and other ACARS menus offered dead-end keys | Unimplemented clearance, performance, loading and airline controls are marked INOP in their original positions. The legacy ATS logon is removed. MENU → ATC opens the live or offline ATC application for the selected profile. |
| A first launch could create a log directory without usable settings | SoftCDU and the physical captain runtime publish a default offline configuration only when absent. Existing and invalid files remain available for recovery. File-format and access errors are surfaced locally. SoftCDU Live Simulation requires valid settings and explicit consent. |
| SimBrief account setup required editing JSON | CONFIG → FLT PLANNING now offers staged username or Pilot ID entry, review, persistent saving through the shared settings backend and configured status. A new session reads the saved identifier. Retrieval exposes the existing ready, cached and failure states. |
| New testers needed a clear credential and settings workflow | Live Simulation prompts for a masked Hoppie code when required and keeps typed credentials for the session. SoftCDU opens the active settings folder, including a custom directory. |
| Event deployment lacked a unified handoff | The flat ZIP includes the event guide, launcher, hardware bridge, atlas, install instructions, changelog and license. A separate checksum identifies the exact archive. |

The menu positions follow the prior BlueBird figure audit. The Boeing 767 FCOM describes CDU access and airline-defined ACARS pages. The dedicated ATC interface retains the Pegasus presentation reviewed for 0.9.1. Unsupported clearance protocol, D-ATIS presentation redesign and new integrations remain roadmap work.

## Offline verification

- 320 Python tests, 14 SoftCDU Tk scenarios, the Lua router, rollover and heartbeat/MSG mock, and layout checks on 213 atlas frames.
- The existing CPDLC fixtures exercise facility logon, service availability, rejection and timeout, instruction presentation, supported replies, concurrent dialogues, STANDBY and final response, duplicate uplinks, explicit handoff and recovery, and normal logoff. The captain mock also sends TELEX while a CPDLC session is active. No live relay or VATSIM traffic was generated.
- The flight lifecycle fixtures and compressed flights cover detection, recovery, persistence and dispatch behavior. The 2.5-hour and 12-hour comparisons preserved one discovery request, one subscription, 28 fields, the same simulated traffic volume and zero external requests. Each duration completed twice.
- Compared on the same Linux host. Simulated-flight CPU time was 2.54–2.63 s baseline and 2.46–2.55 s candidate for 2.5-hour runs, and 11.34–11.74 s baseline and 10.73–11.63 s candidate for 12-hour runs. The retained heap after 10,000 synthetic CPDLC messages was 1,971.0 KiB baseline and 1,971.2 KiB candidate. Tk draw time was 0.047 ms baseline and 0.044 ms candidate. Short-window active GUI CPU was 2.96% and 3.48% respectively on one sample per version. These results give no evidence of material degradation in the tested workloads.
- The archive checks validate integrity, the packaged atlas, a clean extraction path with spaces, default profile creation and byte-preserving upgrade of existing settings. The Windows CI job adds a batch launcher smoke test. It uses synthetic data and leaves physical installation to the operator.

## Remaining operator acceptance

- Fly a complete FF757/767 gate-to-gate leg on the physical WINCTRL PFP-4. Confirm native FMC access and fallback, MENU routing, key release, combined MSG and the recorded OOOI timestamps. The physical observations recorded for 0.9.1 apply to the prior build.
- Exchange a two-way TELEX with another consenting pilot. Confirm the recipient stays, accepted text clears, the inbound message annunciates correctly, and a failed/uncertain send leaves the current text available.
- Verify staffed CPDLC logon, an actual instruction and supported response, facility-directed handoff if offered, and normal logoff. Verify live dispatch receipt and timestamp interpretation with the intended recipient separately.
- The 0.9.1b Windows hardware install and the native file manager are operator checks. Use the existing .mfproj for upgrades.
