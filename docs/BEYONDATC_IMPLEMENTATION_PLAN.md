# BeyondATC implementation plan

The v0.9.6 native FMC integration remains the primary development effort. This assessment adds no runtime adapter, release dependency or activation path. Open a separate work package after the native FMC milestones and operator review. [v0.9.6 plan](V096_DEVELOPMENT_PLAN.md)

## Provider ownership

Compose three provider selections at the application session boundary. Keep one shared CPDLC engine and one typed catalog, with provider-specific capability allowlists and evidenced wire mappings. Pages use the same eligibility, full review, explicit confirmation and read-only history interfaces on both avionics profiles. Aircraft adapter, terminal hardware, airline profile and SimBrief keep their separate roles.

| Selection | Proposed choices | Initial mapping |
| --- | --- | --- |
| ATC | Existing local mode, Hoppie, BeyondATC; optional disabled selection | Missing setting follows current startup mode and live consent. An explicit BeyondATC selection also requires dedicated activation and crew logon. |
| AOC | Existing local/demo mode, Hoppie, or disabled | Missing setting follows current ACARS mode. Hoppie retains its private key, explicit connect, recipient authorization and processing of company messages. |
| Weather | Existing policy by product, BeyondATC METAR and D-ATIS, or disabled by product | Missing settings preserve current METAR/TAF and D-ATIS policies. BeyondATC selection is explicit per supported product. The operator can retain legacy TAF independently. |

An example future configuration uses BeyondATC for ATC and D-ATIS, Hoppie for the virtual airline and the current policy for METAR and TAF.

```json
{
  "communications": {
    "atc": "beyondatc",
    "aoc": "hoppie",
    "weather": {
      "metar": "legacy",
      "datis": "beyondatc",
      "taf": "legacy"
    }
  }
}
```

The namespace and values above are proposed. Keep settings validation pure, preserve unrelated keys and atomic saves, and retain authorized repair and rollback. Invalid explicit choices disable only the affected function and report a diagnostic. Unknown weather or ATC capabilities cannot fall through to a different provider. Changing settings stages activation for normal restart after active session closure or explicit local reconciliation. Starting the development lab selects fixtures regardless of saved choices. Live Hoppie consent never authorizes BeyondATC, and a saved BeyondATC choice grants no consent to connect to Hoppie.

### Runtime boundaries

- **Composition.** `core/session.py` currently composes `Link`, company services and weather. SoftCDU and MobiFlight instantiate the live ATC service at their startup boundaries. Introduce shared provider resolution there, keeping legacy construction as the default. Give `LiveATC` a narrow transport contract for active flight, epoch/readiness, guarded submission, delivery results, poll-batch events and deadlines. Extract reusable session logic only where it preserves Hoppie's existing packet and state behavior. The provider can translate an evidenced event into the existing engine, but cannot make a clearance active or skip confirmation.
- **Scheduling.** One Hoppie link per active identity serves every function assigned to Hoppie. In the mixed configuration its poller stays available for AOC and any Hoppie weather while CPDLC on that link stays inert. The BeyondATC channel schedules at most one CPDLC poll and serializes requests to its origin, including explicit weather fetches. Weather-only mode has no poll. Keep independent transport deadlines so a stalled BeyondATC request cannot hold the Hoppie queue or CDU event loop. Both channels belong to the application session. Adding a terminal creates no poller, subscription, or writer.
- **Routing and state.** Tag inputs and callbacks by service role, provider, connection generation and flight. ATC additionally scopes by authority, dialogue and MIN/MRN. Only the selected ATC provider can feed the engine. A Hoppie CPDLC packet in mixed mode has read-only diagnostic disposition. BeyondATC telex stays outside the company inbox and may become ATC clearance traffic only under a verified PDC workflow. Never translate a failed send to the other provider. Freeze outbound provider/flight/authority when the review is prepared and recheck just before dispatch and on completion.
- **Failure isolation.** A BeyondATC restart or transport failure retires its ATC authority and actions without resetting Hoppie company state. A Hoppie outage affects only assigned services. Weather failure or a stale result cannot close a dialogue or replace a newer bulletin. Keep transport readiness, ATC acceptance and weather availability distinct. Display source and availability where they affect choices, with technical detail in CONFIG diagnostics. Preserve existing histories and keep records provider-scoped using compatible optional metadata and existing writer ownership.

## Staged work and exit criteria

| Stage | Deliverable | Exit evidence |
| --- | --- | --- |
| 0. Confirm interface | Request vendor developer documentation and approved test conditions. Record BeyondATC and X-Plane builds, OS, binding, link/radio behavior, credentials, queue semantics, limits, RA and catalogue mapping | Each live capability has a versioned source and an approved acceptance case. Open questions stay gated |
| 1. Offline transport and weather | Independent HTTP framing and response handling using injected exchange, plus weather normalization. Test exact query fields, path, case, statuses, multiline results, limit handling and failures | Synthetic fixtures replay without real sockets. Weather works with AOC and ATC disconnected. No Hoppie regression |
| 2. Offline composition and ATC subset | Implement compatible provider resolution and route guards. Connect the existing engine to a synthetic BeyondATC peer for Center logon, altitude, direct-to, applicable replies and closure | Same-callsign isolation, stale reviews, timeouts, late batches, duplicates, wrong MRN, provider restarts, unavailable capabilities and Hoppie-only behavior pass |
| 3. Authorized simulator acceptance | Same-host Windows acceptance on a recorded X-Plane 12/BeyondATC build and independently on supported OpenCMU terminal installations | Verify vendor-approved test plan, METAR/D-ATIS provenance, Center logon/denial, exact request/reply, closure, CONTACT and voice, app restart, and VA isolation. Keep simulator and physical CDU results distinct |
| 4. Optional expansion | PDC/DCL or automatic authority transfer after independent specification and approval | Correlated clearance and acknowledgement, or verified authority sequence with source and target closure evidence. Full review and recovery cases pass before enabling |

For stages that affect runtime, compare legacy Hoppie HTTP/packet goldens, poll schedules, diagnostics, AOC history and replay for both transports. Run Python discovery, SoftCDU GUI and Lua router regressions, both 24 × 14 profile atlases, and a comparable CPU/CDU latency/worker-count/history-write run. Verify disabled choices produce zero outbound calls and fail closed on a configuration change or epoch mismatch. Record approved simulator evidence independently, with synthetic identities reserved for offline tools. Live transactions and merge require separate authorization.

## Licensing and provenance

Keep the implementation MIT. Use the vendor's authorized interface specification, this behavior-only assessment and independently authored synthetic fixtures as inputs. Prefer an implementer working from those inputs without consulting FlyByWire source. Review the patch for original logic and document its provenance. FlyByWire source, translated logic, matchers, catalogs and test assets stay outside the implementation. Reuse OpenCMU's own codec, catalog and transport components where appropriate. Record restricted vendor materials outside Git under the repository's evidence policy. [OpenCMU MIT license](../LICENSE) · [FlyByWire license](https://github.com/flybywiresim/aircraft/blob/8a7ad8c0e9a4d0af80937a759ca039a21f28b0c0/LICENSE)
