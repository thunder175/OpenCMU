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
| v0.8.7g | Final weather cleanup. Use three source categories and two direction preferences, decode surface weather envelopes and freeze weather development after acceptance |
| v0.8.8 | Carry the stabilized weather behavior into the separate aircraft presentation architecture |
| v0.9 | Telemetry, automated OOOI, dedicated CDU profile and additional hardware |
| v1.0 | Stable public release following licensing, documentation and interoperability review |

FF767/PFP-4 MENU stability, selector routing, native FMC and fallback were accepted at `171446d`. The v0.7.5 live captain CPDLC trial still needs physical acceptance. Follow the parked procedures in [INSTALL.md](docs/INSTALL.md). The v0.7.6 request controls remain offline while layouts and external interoperability are assessed.

First backlog: external response correlation, peer handoff and link recovery, native MENU latency, portable MF setup, CI validation, SimBrief, load control, dedicated CDU and Cockpit Simulator hardware support. Keep offline regression profiles permanently. No automatic aircraft control or real-world aviation use.
