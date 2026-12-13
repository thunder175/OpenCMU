# Roadmap

Initial baseline: v0.7.4b alpha. Priorities, not delivery commitments.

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
| v0.9.2 | Stabilize accepted live workflows, preserve flight and CPDLC history, improve maintenance and CDU presentation |
| v0.9.3 | Automated airline reporting |
| v0.9.4 | Expanded hardware integration |
| v0.9.5 | Comprehensive efficiency and endurance testing after telemetry and automated airline workflows. Reassess communications journal retention and long-duration replay capacity |
| v0.9.6 | Installer and deployment |
| v1.0 | Stable public release following licensing, documentation and interoperability review |

Later hardware work includes MOZA and additional aircraft adapters. A broader hardware abstraction, automated cockpit-project setup and a Windows installer or startup wizard belong to later integration and deployment work. Evaluate automatic updates, additional CPDLC messages and ADS-C separately. Airline integrations and additional PIREP filing remain follow-ons. D-ATIS review remains in the general ACARS inbox pending its own presentation review.

FF767/PFP-4 MENU stability, selector routing, native FMC and fallback were accepted at `171446d`. Hardware-in-the-loop verification and validation, including the live captain CPDLC trial, remain deferred. Live Simulation request controls are covered by offline fixtures. Independent external and physical verification are pending. [Acceptance procedures](docs/INSTALL.md#v088a-independent-cpdlc-acceptance)

Keep the offline regression profiles. Aircraft actions and additional hardware sit outside the current release scope. OpenCMU is for flight simulation only.


## Boeing 767 presentation review

The v0.8.9 review used the available Pegasus material for ATC LOG summaries and authority positions. The Boeing 767 FCOM Revision 9 sections 5.40, 5.45, 5.50 and 11.34 remain open for a follow-up when the referenced revision is available. [Presentation evidence and deviations](docs/PAGE_FIDELITY.md)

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
