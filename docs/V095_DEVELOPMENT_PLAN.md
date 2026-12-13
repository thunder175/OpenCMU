# OpenCMU v0.9.5 Alpha — Oceanic Communications and ADS-C Feasibility

**Scope proposal awaiting approval.** Start from [0.9.4a](V094_ASSESSMENT.md)
at 39b6579. Retain application version 0.9.4a. This plan authorizes no
runtime, acquisition, configuration or network changes.

## Recommended decision

Prioritize a manually reviewed offline position report for the 747, 757
and 767. Study regional clearance and ADS-C independently. An offline
feasibility result with documented blockers is a valid outcome for either.
Keep live DM6, DM18 and DM22 unchanged. Retain IAS K, with 250KT only a
future peer-test candidate. Keep optional Collins 737NG outside v1.0 gates.

[Evidence and lifecycle](ADSC_INTEROPERABILITY.md) distinguish crew reports,
network surveillance, simulated contracts and real simulator-network
contracts. The aircraft-side periodic lead warrants investigation. No
verified ground agreement or general oceanic clearance API is available
to this project. No additional telemetry subscriptions are justified yet.

## Proposed sequence after approval

| Stage | Work and dependency | Exit evidence |
|---|---|---|
| 1 | Freeze source ledger and [gap matrix](OCEANIC_FUNCTIONAL_GAPS.md). Obtain missing installation and service material | Versioned evidence with unknowns per field, role and endpoint |
| 2 | Replay current [position inputs](POSITION_DATA_REQUIREMENTS.md) and crew-entered route fixtures | Coherent values, visible provenance and invalidation across both profiles |
| 3 | Prototype [manual review](V095_PAGES.md) locally. Separate unsolicited reports from requested replies | Reviewed local record, no egress. Hold encoding until an exact schema and independent decoder exist |
| 4 | Walk one regional request through receipt, revision, refusal and timeout | Service-specific decision on external-only versus eligible integration. No generic clearance sender |
| 5 | Evaluate periodic first, then demand and event with isolated clocks | Trace each lifecycle through cancellation and loss. Document unsupported modes individually |
| 6 | Review offline evidence and remaining risks | Decide per mechanism whether to seek authorization for independent trials. No automatic promotion |

## Shared architecture

- Keep one session and communications engine. The existing Hoppie worker
  remains the sole paced relay path. No per-page timers, polling loops,
  subscriptions or persistence writers. No second message compiler.
- Extend the canonical CPDLC catalog only for verified CPDLC semantics.
  Use typed fixture inputs for unverified studies. Preserve MIN/MRN,
  session and authority checks, duplicate suppression, late rejection,
  handoff, uncertain delivery, manual recovery and read-only history.
  A requested reply retains its original dialogue. A voluntary report
  cannot borrow that reference.
- Keep contract state in the owning service independently of CPDLC and
  airline state. Local simulation must lack a route to live transport.
  Explicit capabilities govern display, key handling, preparation and
  final action, including revocation mid-review. Mock and Protocol Lab
  require their own demonstrated behavior before exposing a workflow.
- Aircraft adapters supply read-only observations. Shared services select
  validated data and determine eligibility. Profiles define layout and
  terminals own navigation, edits and review. No FMC loading, multiple
  terminals, new hardware adapter or company send authority in this scope.

## Acceptance package for a future implementation

Record pinned sources, sanitized fixtures, clocks, expected decoded fields,
replay instructions and actual results per [burndown](V095_BURNDOWN.md).
Run [development regressions](DEVELOPMENT.md), golden packets, both atlas
audits, packaging and hosted CI. Verify zero network calls in offline cases.
Measure worker latency, queue growth, CPU, memory and subscription counts
against the checkpoint if periodic processing or acquisition changes.
Keep peer tests, physical acceptance and installed simulator flights
separate. Follow the [independent gate](ADSC_INTEROPERABILITY.md#independent-acceptance-gate)
only after explicit approval. Never treat relay receipt as operational success.
