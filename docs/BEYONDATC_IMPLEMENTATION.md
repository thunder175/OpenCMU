# BeyondATC implementation and acceptance

The OpenCMU v0.9.6 Alpha development baseline includes an opt-in local BeyondATC ATC connection, on-demand METAR and D-ATIS, and independent Hoppie virtual-airline traffic. The direct-to, CONTACT and assisted HANDOVER corrections were consolidated against main at `960504e`. The adapter is independently implemented under the existing MIT license. Native FMC integration remains the primary release work.

## Configuration

On either CDU profile, open **COMMS CONFIG** from **CONFIG** at 6R or **FLT INIT** at 5L. Select ATC at 1L and AOC at 2L. METAR, D-ATIS and TAF are at 1R through 3R. Select **APPLY** at 5R to save to the existing private `config.json`. Returning without applying discards staged changes. The ATC LOGON/STATUS page identifies the active provider.

In Live Simulation, changes take effect after APPLY. End or reconcile CPDLC before switching any provider. Disconnect a connected BeyondATC ATC link before changing its ATC selection. A disconnected Hoppie CPDLC session can switch providers while Hoppie AOC remains connected. Changing AOC itself requires its disconnection. Wait for any outstanding weather request before changing weather sources. Offline configuration saves preferences for the next live launch.

The equivalent private settings are shown below.

```json
{
  "communications": {
    "atc": "beyondatc",
    "aoc": "hoppie",
    "weather": {
      "metar": "beyondatc",
      "datis": "beyondatc",
      "taf": "legacy"
    }
  }
}
```

| Setting | Choices and defaults |
| --- | --- |
| `atc` | `legacy` (default launch behavior), `hoppie`, `beyondatc`, `local`, `off`. |
| `aoc` | `hoppie` (default) or `off`. Airline profile and recipient authorizations continue to apply. |
| `weather.metar`, `weather.datis` | `legacy` (default), `beyondatc`, or `off`. Legacy D-ATIS retains its existing source and direction policy. |
| `weather.taf` | `legacy` (default) or `off`. BeyondATC TAF is unavailable. |

Values are lowercase. An unrecognized explicit selection disables the affected function. In SoftCDU, consent to **Live Simulation** each launch. If BeyondATC is selected, an empty or cancelled Hoppie key prompt allows the launch to continue. An explicit Hoppie connection requires a private key. A key saved through the desktop Hoppie settings can be used by the next CONNECT in that launch if no session key was entered. In the captain MobiFlight runtime, the selections take effect with `"mode": "live"`. Development Lab, Integrated Preview and Standalone Offline keep their offline communications paths.

Run BeyondATC on the same Windows host as OpenCMU. The adapter addresses `localhost:57698` directly. A copy of OpenCMU on a separate computer cannot use that loopback listener.

## Operator sequence for separately authorized acceptance

1. Record the Windows, BeyondATC and X-Plane versions, aircraft and terminal. Load matching flight plans and callsigns. On **ATC LOGON/STATUS**, enter the flight ID at 2L and select **CONNECT** at 5L. A ready link indicates local reachability. It does not establish a controller session.
2. Enter the Center code from BeyondATC at 1L. Select **START**, review the code and flight ID, and confirm. The controller becomes active only on a matching acceptance. Check Center rejection and recovery with an approved setup. Verify one cruise flight-level request and one direct-to request, a negative or standby outcome, and a complete rendered review before sending a reply.
3. For a supported CONTACT uplink, review the text and send WILCO if appropriate. Tune the assigned frequency and check in by voice. Verify that a same-unit frequency change keeps the current CPDLC session. For a separate HANDOVER, verify **NEXT CTR**, then select **TUNED** on ATC LOGON/STATUS after manual tuning and check-in. OpenCMU sends the target logon and displays the target as **ACT CTR** after matching acceptance. Confirm that CONTACT alone does not change authority. Check ambiguous send recovery and local reset separately. After an app stop or a degraded poll, check that old actions stay retired.
4. Request METAR and D-ATIS from the existing weather pages with the matching flight ID. Verify the bulletin source, airport, preferred direction and no-data behavior. Legacy TAF uses Hoppie and requires its link.
5. For mixed service acceptance, use the separate existing **ACARS LINK STATUS** connect action for Hoppie. Confirm company traffic uses only the authorized Hoppie address. Check that a BeyondATC disconnect leaves Hoppie running and a Hoppie disconnect leaves BeyondATC running. Check both Boeing profiles and the physical captain CDU independently.

The packaged candidate can also be opened in **Development Lab** for offline CDU checks. Source tests replay independently authored responses using an injected exchange and never require BeyondATC, Hoppie credentials, hardware, or a controller.

## Runtime decisions and limits

- The shared CPDLC engine owns IDs, dialogue state, catalog, review, replay detection, closure and uncertain delivery. The BeyondATC lane has its own epoch and worker, and shares one serialized local HTTP client with BeyondATC weather. It has no company inbox. It probes and drains queued traffic before offering logon. Hoppie retains its HTTPS form POST, key, worker, existing ATC policy and company routing. A weather-only Hoppie connection schedules no poll.
- BeyondATC uses GET, without a Hoppie key, cookies, proxies, redirects or automatic send retries. The candidate uses the existing worker's three-second ATC pacing and 45–75 second poll schedule with backoff. Weather uses the same local HTTP client on demand. A successful send means the local service accepted the request. A failed send after dispatch enters uncertain recovery. BeyondATC CPDLC history has separate files from Hoppie history for each terminal runtime. Weather reports retain BeyondATC provenance in the existing inbox.
- The enabled candidate downlinks are Center logon/logoff, DM6 flight-level and DM22 direct-to requests, and WILCO/UNABLE/STANDBY when offered for an eligible WU uplink. The initial reply allowlist covers correlated requests and recognized CONTACT instructions. Blank-MRN CONTACT replies stay gated on return to a previously accepted flight/Center pair in the same launch. BeyondATC DM18, unverified reply attributes and MONITOR have no send action.
- FlyByWire's successful PDC test and departure-request encoder establish an outbound request shape. The clearance acknowledgement format and full end-to-end correlation remain unresolved for OpenCMU, so the candidate keeps PDC/DCL disabled. BeyondATC HANDOVER starts a separate authority transfer. The crew confirms tuning and check-in before OpenCMU sends the target logon. Requests from the source session stay blocked and radios remain manual.
- Confirm vendor build support, queue consumption and stale packet rules, MIN range/reuse, Center acceptance/denial and closure literals, CONTACT variants, exact weather responses and allowed timing during acceptance. The public reference has no poll session identifier. A previously unseen unreferenced packet after a process restart cannot be dated from its envelope. Existing startup drain, correlation and local generation rules reduce exposure without proving server freshness. See [FlyByWire ACARS PR](https://github.com/flybywiresim/aircraft/pull/10440), [FlyByWire weather PR](https://github.com/flybywiresim/aircraft/pull/10606) and the [BeyondATC CPDLC guide](https://wiki.beyondatc.net/knowledge-base/cpdlc/).

## Verification

The operator's 17:01 direct-to trial exposed a BeyondATC completion without a wire reference. Player.log shows outbound MIN 3, blank MRN and RA `Y` for `REQUEST DIRECT TO POROT`. BeyondATC queued inbound MIN 57, blank MRN and RA `NE` for `CLEARED DIRECT TO POROT`. The preceding Center logon acceptance carried MRN 2. The supplied OpenCMU journal ends at 16:49 UTC and contains no CPDLC rows. In this build the BeyondATC lane maintains separate CPDLC history and has no communications journal writer.

For BeyondATC, an exact `NE` direct-to clearance from the current authority can close the first matching pending request for that flight, facility and fix in the launch. OpenCMU records `CLEARED` and `ANSWERED`, keeps the inbound MRN blank in history, and offers no reply action. The bounded tracker leaves later requests for the same fix pending when a blank-reference reply could belong to the earlier request. Hoppie retains its existing informational handling. The regression uses a reconstructed poll envelope from the redacted Player.log fields, plus synthetic negative and replay cases.

The subsequent hardware CPDLC history corroborates both direct-to packets and records the 17:19 CONTACT as MIN 76, blank MRN and RA `WU`. Player.log shows that same packet and identifies it as a sector handoff within the current ATS unit. The first logon attempt had been ignored and the second was accepted with uplink MIN 51. The earlier implementation counted the ignored attempt as a prior session and blocked the unreferenced CONTACT. BeyondATC now considers only accepted sessions for that guard and requires an unreferenced CONTACT MIN to follow the current acceptance MIN. The exact response still requires full review and explicit confirmation. A same-unit CONTACT shows **FREQ CHANGE** and keeps the current authority. A different-unit CONTACT shows **OTHER ATS UNIT** and leaves data authority changes to the existing crew-led procedures. Radio tuning stays under crew control.

The reported 19:01 inter-FIR exchange appears in both Player.log and OpenCMU hardware history. The source sent CONTACT at MIN 181, blank MRN and RA `WU`, followed by `HANDOVER @PAZN` at MIN 182, blank MRN and RA `NE`. BeyondATC recorded manual tuning and cleared the CONTACT response requirement. At 19:05 the aircraft sent `REQUEST LOGON` to the target with MIN 4, blank MRN and RA `Y`. The target replied `LOGON ACCEPTED` with MIN 189, MRN 4 and RA `NE`, then `CURRENT ATC UNIT PAZN ANCHORAGE CONTROL` with MIN 190, blank MRN and RA `NE`. The capture contains no source LOGOFF or CONTACT WILCO.

The transfer uses a blank-MRN `NE` HANDOVER from the current accepted source, with a MIN above the source logon acceptance. The existing replay and previously accepted flight/Center guards apply. Once armed, it blocks source requests and leaves a relevant CONTACT available for review while the crew tunes and checks in. Selecting **TUNED** retires the source dialogue locally and queues one paced target logon without a source LOGOFF. A target notice alone cannot activate the target. Cancellation or expiry before tuning requires reconciliation. Hoppie's source drain and LOGOFF policy is unchanged.

The merge review added regressions for an exact blank-MRN clearance older than the current logon acceptance and a **TUNED** keypress before its prompt is rendered. Both stay inert. Installed acceptance still needs to verify actual BeyondATC and X-Plane builds, manual tuning and voice check-in followed by the target logon, the physical CDU review flow, message numbering and queue behavior, and mixed-provider operation on the same flight. PDC/DCL and further protocol refinements are deferred pending official BeyondATC developer documentation.

The inherited feasibility baseline passed 405 Python tests. Candidate verification uses the existing offline Python, SoftCDU and Lua suites plus fixture-driven end-to-end tests for mixed providers, weather-only mode, two CDU presentations, late or wrong logon references, duplicate messages, unsupported actions and uncertain delivery. The candidate build includes the existing two-profile page atlas. Live transmission, physical hardware and installed simulator acceptance are pending separate authorization.

The completed candidate passed 412 Python tests, all 16 SoftCDU groups, the Lua router mock, both logical CDU profile atlas audits, and the existing CPDLC packet goldens. During verification, the shared-flight-log regression caught a string-path compatibility fault in the MobiFlight constructor. The constructor now uses the normalized settings path, and the targeted test and full suite passed after the fix. No performance benchmark was repeated.

The CDU configuration update passed 124 targeted tests covering both entry paths and profiles, live provider replacement, active-session and in-flight weather guards, Hoppie AOC connection survival, atomic settings changes, and existing ATC, weather, and hardware composition behavior. Installed simulator and physical CDU acceptance remain pending.
