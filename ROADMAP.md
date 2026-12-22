# Roadmap

Current development: [v0.9.8 native FMC adapters and acceptance gates](docs/V098_ASSESSMENT.md),
from merged v0.9.7. FF757, then FF767, then Sparky747. All installed mappings
remain gated pending evidence; BeyondATC and physical acceptance remain open.

Primary families are Boeing 747, 757 and 767. Favor operational completeness,
FANS and FMC COMM fidelity, airline datalink, verified native integration
and usable physical controls on those aircraft. Keep the
[Collins assessment](docs/737_COLLINS_REQUIREMENTS.md) and profile extension
points. Optional 737NG work is outside the v1.0 prerequisites.

Initial baseline: v0.7.4b alpha. Updated for the v0.9.4a baseline and the December 13, 2026 planning discussion. Milestones are priorities, not delivery commitments. Historical entries describe their original scope, not current acceptance status.

| Milestone | Objective |
|---|---|
| v0.7.5 | Separate logon acceptance from CPDLC service availability; integrate networked ATC in physical terminal after validation |
| v0.7.5a | Independent external response and termination testing; hardware MSG/watchdog completion |
| v0.7.6 | Offline Pegasus-inspired pilot request pages and ATC heading correction |
| v0.7.7 | Refine page layouts against the guide and measure physical MENU latency |
| v0.8 | SimBrief OFP fetch, review and flight initialization |
| v0.8.1 | Configurable airline profiles and raw loadsheet workflow |
| v0.8.2 | Manual CPDLC station selection, reconciliation and session history |
| v0.8.3 | Structured Pagani Air Cargo loadsheets and read-only OFP comparison |
| v0.8.3a | Integrated CPDLC and loadsheet stabilization and physical acceptance |
| v0.8.4 | Validate correlated CPDLC responses with cooperating simulation test peers |
| v0.8.5 | Deferred. Automatic station handoffs remain pending independent peer validation |
| v0.8.6 | Pegasus-inspired CDU fidelity, offline page atlas and portable airline profiles |
| v0.8.6a | Standardize desktop startup around the unified launcher and offline Development Lab |
| v0.8.7 | Provider-aware D-ATIS, freshness and international fixtures. First-party ATIS.guru access remains pending |
| v0.8.7a | Weather provider interoperability and usability corrections |
| v0.8.7b | Correct Hoppie ATIS framing and directional fallback, replace static coverage with provider-level configuration, and capture redacted acceptance diagnostics |
| v0.8.7c | Complete one-direction Hoppie replies and preserve selector-level outcomes through partial failures |
| v0.8.7d | Correct ACARS INFO envelopes. KIAD and KRDU live simulation retests passed |
| v0.8.7e | Normalize compact directional ATIS headings and confirm split bulletin inbox delivery |
| v0.8.7f | Accept general ATIS for either preference and move provider outcomes into diagnostics |
| v0.8.7g | Final weather and message review cleanup. SoftCDU accepted by the operator |
| v0.8.8 | CPDLC interoperability and independent acceptance for simulated 757/767 communications |
| v0.8.8a | Unified Live Simulation, supported pilot-initiated CPDLC requests and Hoppie polling reliability. Independent peer and network acceptance pending |
| v0.8.8b | Automated Hoppie CPDLC facility handoff with independent authorities, dialogue ownership and manual recovery. Independent live acceptance pending |
| v0.8.9 | Shared runtime boundaries, legacy CPDLC retirement, Pegasus CDU refinements and measured Tk and message-log efficiency |
| v0.9.0 | Read-only native-first aircraft telemetry and shared diagnostics |
| v0.9.1 | Shared gate-to-gate OOOI, current-leg recovery, CDU review and authorized airline progress. FlightFactor, physical CDU and live dispatch acceptance pending |
| v0.9.1b | TELEX completion, ACARS menu availability, first-run settings and event packaging |
| v0.9.1c | Direct TELEX reply and recent recipient selection |
| v0.9.2 | Alphanumeric ATS facilities, OOOI continuity, shared request catalog, flight and CPDLC history, settings and Windows integration checks |
| v0.9.2a | FCOM-informed ATC pages, maintenance presentation, flight history and persistence/performance refinements. PR #30 merged; physical acceptance pending |
| v0.9.3 | Modular avionics presentation registry: Pegasus default and 747-400 profile, common communications services. PR #31 merged; offline verification recorded, physical and independent live acceptance pending |
| v0.9.4a Alpha | Accepted development baseline at 39b6579. Expanded CPDLC functionality. Shared catalog, offline requests, expectation queries and reports. [Baseline and open checks](docs/V094_ASSESSMENT.md) |
| v0.9.5a Alpha candidate | [Oceanic Communications and ADS-C Feasibility](docs/V095_DEVELOPMENT_PLAN.md). Local manual reports and periodic lab. [Evidence](docs/V095_ASSESSMENT.md). Network support held |
| v0.9.6 foundation | [Native FMC Data Integration](docs/V096_DEVELOPMENT_PLAN.md) for Boeing 747, 757 and 767. Diagnostic and operator procedure under review |
| v1.0 | Stable public release following licensing, documentation, installation, performance and interoperability review |

## Cross-cutting backlog and release gates

The earlier automated airline reporting, expanded hardware integration, endurance testing and installer milestones remain in the backlog; their former version numbers are superseded, not their requirements. OOOI and authorized cumulative airline progress are already implemented in the v0.9.1 baseline, but live dispatch acceptance and further airline/PIREP integrations remain outstanding.

Later hardware work includes MOZA and additional aircraft adapters. Broader hardware abstraction, automated cockpit-project setup, a Windows installer or startup wizard, and automatic updates remain separate follow-ons. Reassess journal retention and long-duration replay capacity during endurance testing. D-ATIS review remains in the general ACARS inbox pending its own presentation review.

FF767/PFP-4 MENU stability, selector routing, native FMC and fallback were accepted at `171446d`. The [December 12 flight](docs/TELEMETRY_ACCEPTANCE.md) also established specific FF757 and staffed CPDLC exchanges. Repeat physical and independent peer checks on this baseline. [Acceptance procedures](docs/INSTALL.md#v088a-independent-cpdlc-acceptance)

Keep the offline regression profiles. Aircraft actions and additional hardware sit outside the current release scope. OpenCMU is for flight simulation only.


## Oceanic datalink follow-on

- v0.9.4 assessed manual position reporting and multiple elements. Revised estimates, fuller route revisions, conditional requests and regional clearances retain their evidence gates.
- v0.9.5 must distinguish four cases. A network ADS-C contract requires independent endpoint evidence for negotiation, periodic, demand or event reporting and cancellation. Local reporting simulations must be marked offline. Manual CPDLC reports are crew-initiated messages. Network position surveillance is independent of both. Neither a logon nor surveillance establishes a contract. If no compatible endpoint is verified, document feasibility limits and keep any simulation local.
- Use the shared read-only telemetry and communications engine; keep aircraft-specific presentation separate. Validate fresh position/time and any required navigation fields, omit unavailable data only where the protocol permits, and prevent duplicate or stale reports. Preserve pacing, bounded history, authority isolation and manual recovery.
- Independently validate staffed CPDLC exchanges, report handling, facility handoffs and termination with cooperating simulation peers. Validate ADS-C with a compatible test endpoint if available. Keep voice available and never represent offline fixtures as live acceptance.

See [Hoppie interface](docs/HOPPIE_ICD.md), [747 comparison](docs/747_PROFILE_COMPARISON.md) and [v0.9.3 assessment](docs/V093_ASSESSMENT.md).

## Boeing 767 presentation review

The v0.8.9 review used the available Pegasus material for ATC LOG summaries and authority positions. The Boeing 767 FCOM Revision 9 section 5.45 was subsequently reviewed for 0.9.2a. Sections 5.40, 5.50 and 11.34 remain open for a follow-up when the referenced revision is available. [Presentation evidence and deviations](docs/PAGE_FIDELITY.md)

- Review ATC dialogue status terminology, acceptance and rejection prompts, and the FCOM perspective on ATC LOG message summaries.
- Review distinct ACARS, ATC and FMC COMM interfaces, configuration-specific datalink availability, and dedicated communications terminals.
- Review separate communications alert categories and how they map to the shared display and physical indications.

## Deferred optional maintenance reporting

Consider maintenance reporting after OOOI, flight logs and airline reporting are functional. Prefer verified native failure signals and data-driven mappings. Where native signals prove insufficient, use operator-provided FlightFactor DataRefTool evidence for aircraft-specific failure datarefs and EICAS identifiers. Activation requires airline support, explicit user authorization and verified aircraft capability. Transmission additionally requires reporting eligibility and an appropriate communications connection. A disabled feature would subscribe to no maintenance datarefs. Interpret failures independently of ordinary switch positions and inactive systems. Aircraft doors are optional corroboration for future OOOI.

## Post-v1.0 backlog

### Enhanced CPDLC authority management

Support concurrent current and next data authority sessions for make-before-break handoffs where the simulation network and controller software support them.

- Minimize interruptions to datalink service.
- Preserve existing dialogue ownership until the transfer completes.
- Retain the current authority if the next facility rejects the logon, where protocol behavior permits.
- Keep break-before-make available for facilities that require it.

Implementation depends on operational interoperability findings and corroborated protocol support.

## Displaced requirements register

[0.9.4 Alpha plan](docs/V094_DEVELOPMENT_PLAN.md) and [burndown](docs/V094_BURNDOWN.md)
prioritize shared composition and evidence. Oceanic priorities above remain
research targets. No new live capability is committed.

| ID | Retained scope | Dependency |
|---|---|---|
| D1 | Optional future Collins 737NG ACARS expansion, independent of v1.0 | Installation-specific manuals and frame review |
| D2 | Native Sparky 747 and Zibo 737 adapters | Separate aircraft contracts and simulator tests |
| D3 | Additional physical CDUs including MOZA | Device bridges and hardware acceptance |
| D4 | Simultaneous and networked terminals | Shared ownership, isolation and remote access policy |
| D5 | Native FMC route loading and annunciators | Verified adapter data and crew controls |
| D6 | Conventional installer, maintenance utility and updates | Backup, repair and rollback tests |
| D7 | Additional airline dispatch, progress and PIREP integrations | Airline authorization and independent receipt |
| D8 | ADS-C contracts and interoperability | Verified endpoint, lifecycle and cancellation. Manual CPDLC reports and network surveillance remain independent |
| D9 | Oceanic entry and departure clearance | Regional workflows and protocol evidence |
| D10 | Endurance and retention | Long replay, bounded journal and measured performance |
| D11 | Offset redraw on dynamic capability revocation | Defensive guard and test implemented in 0.9.5 |
| D12 | IAS interoperability | Retain K. 250KT is a candidate for corroborated peer tests only |
| D13 | Manual position, passing reports and revised estimates | [Field provenance](docs/POSITION_DATA_REQUIREMENTS.md), DM48 schema and separate dialogue evidence |
| D14 | Native route predictions and waypoint events | FlightFactor and Sparky build-specific read-only validation |
| D15 | ADS emergency, simultaneous contracts across authorities and company reporting | Separate permissions, installation evidence and lifecycle trials |
