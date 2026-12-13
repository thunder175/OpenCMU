# 0.9.4a Alpha burndown

2026-12-13 candidate. [All 31 requirements](CPDLC_FUNCTIONAL_GAPS.md)
remain traceable. The status column records delivered scope. No new live
element has passed peer or operator acceptance.

| IDs | Implementation and offline evidence | Remaining gate |
|---|---|---|
| Baseline | PR #33 merged at 0f46247 and checkpoint preserved | Physical and live acceptance separate |
| 0.9.4a review | Preserved 40aa7aa. Tested service capabilities, displayed verification keys, report visibility and both offset forms. Ran the pinned vatSys parser offline | No common IAS replacement. Coordinated and live trials remain open |
| G01–03 | Shared typed catalog, peer-bound drafts, packet goldens, navigation, multipage regression and deny-by-default catalog pairs | Exact peer grammar, lengths and response policy for any combination |
| G04–05, G07–10 | Offline heading, climb/descent, cruise climb, offset, bounded weather deviation and DM9 with DM65 | Verify degree convention, rejection behavior, DM26 route fields and DM66 combinations |
| G06, G11–15 | Existing local voice/text retained. Block, conditional and range forms held | Verify unit pairs, condition encoding and peer support. Keep legacy IAS wire |
| G16–19 | Offline higher/lower, cruise climb, speed and route queries. Simulated estimate/refusal | Speed range and independently classified real peer answers |
| G20–25 | Local present altitude/speed queue. Tested wrong reference, cancel, stale session and restart | Preferred or assigned values, event reports, fix reports and rejection extensions require distinct schemas and state |
| G26–27 | [Position data assessment](V094_DEVELOPMENT_PLAN.md) | Field provenance, route availability and endpoint contract |
| G28–31 | Held outside implementation | Separate native integration and regional studies. G29 moves to 0.9.5 feasibility |

See the [candidate assessment](V094_ASSESSMENT.md) for checks and owner
acceptance. Optional Collins work remains separate from v1.0.

## Baseline disposition

[Development baseline accepted](V094_ASSESSMENT.md#development-baseline-accepted-on-2026-12-13).
Retain all physical, simulator, airline and independent peer gates.

- Low priority defensive follow-up D11. If expanded composition is revoked
  while DM15/DM27 remains selected and legacy requests remain available,
  the entry renderer may fall through to the legacy field lookup for OFFSET.
  No reproduced operational failure. In a future test revoke the capability
  between key and redraw on both profiles. Require an unavailable frame,
  working return, invalidated review and no submission. No patch scheduled.
- D12. Keep live IAS K. Test 250KT with independent peers only after
  authorization. The [parser matrix](CPDLC_INTEROPERABILITY.md) establishes
  no approved substitute. Preserve golden bytes and prohibit alternate retries.
