# v0.9.5a scope review and burndown

2026-12-13. [Plan](V095_DEVELOPMENT_PLAN.md) based on 39b6579.
[Offline candidate results](V095_ASSESSMENT.md). All peer and operator gates remain open.

| Work | [Gaps](OCEANIC_FUNCTIONAL_GAPS.md) | Status and next evidence |
|---|---|---|
| B01 Baseline | All | Verified 0.9.4a tree, checkpoint and CI. [Record](V094_ASSESSMENT.md) |
| B02 Inventory | O01–O12 | Initial reference, protocol, CDU and telemetry surveys complete. Offline scope authorized |
| B03 Installation | O01, O02, O10, O11 | Open. Obtain Honeywell and applicable 757 references, exact FF757/767 and Sparky builds, permitted route data and observations |
| B04 Manual reports | O03, O04 | 0.9.5a adds geographic points, unavailable historical fuel and timed review. Voluntary report verified locally on both profiles. DM48 grammar and requested replies open |
| B05 Oceanic entry | O05 | [External workflow study](OCEANIC_CLEARANCE.md) only pending current regional rules, integration rights and response contract |
| B06 Agreement lifecycle | O06, O07 | Periodic lab tested with virtual clock, cancellation, IN, incomplete closure and same-callsign restart. Independent ground agreement unknown |
| B07 Demand and events | O08, O09 | Separate experiments after B06. Need one-shot, trigger, rearm and sampling evidence |
| B08 Regression | O01–O11 | 394 Python tests, 16 GUI groups, Lua mock and 565 audited frames passed. See assessment for compressed flights and network isolation |
| B09 Peer validation | O12 | Blocked on protocol evidence, consenting build and separate authorization for each exchange |
| B10 Operator acceptance | All | Open. Record exact simulator, plugin, hardware, controller and airline configurations independently |

For each row track reference, implementation revision, offline result,
independent peer result and live acceptance separately. Carry forward
[physical and installed checks](V093_ACCEPTANCE.md), [0.9.4a findings](V094_BURNDOWN.md#baseline-disposition)
and the [deferred register](../ROADMAP.md#displaced-requirements-register).
Retest Windows installation and rollback, PFP-4 routing and native fallback,
OOOI and flight history across legs, authorized airline receipt, alphanumeric
logon, staffed KUSA, correlation, handoff and termination. No inherited
gate closes through planning or source acceptance.
