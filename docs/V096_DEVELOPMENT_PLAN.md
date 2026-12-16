# Proposed v0.9.6 Alpha — Native FMC Data Integration

Work Package 1 authorized. The objective is to read verified route observations from the Boeing 747, 757 and 767 into the existing position model. The v0.9.5a baseline is main eb46cdc. Its tree matches reviewed b343be6. Checkpoint creation is deferred by the operator.

1. Obtain the build manifest and permitted interface references separately for each installation. Use the [diagnostic procedure](NATIVE_FMC_DIAGNOSTIC.md) following Work Package 1 review.
2. Replay redacted observations offline. Promote each field individually after independent review of ownership, timing, units and failure behavior. Start with a single evidenced aircraft and field.
3. Feed verified active and following fixes into manual position-report defaults. Keep manual overrides, frozen review and explicit local confirmation. Feed LAST only after verified passage. Test crossing time, altitude and fuel individually.
4. Add native predictions with explicit prediction origin, target and computation time. Exercise midnight, stale predictions and route changes on both CDU profiles.
5. Evaluate verified route fields for the existing local periodic ADS-C exercise and then company position-report previews. Assess future route and weather uplink feasibility on paper. FMC writes and new network permissions require separate authorization.

Use one runtime acquisition owner across profiles. Compare subscriptions, bytes, CPU, memory, history writes and CDU p95 with acquisition disabled and enabled on the same build. Replay normal and interrupted flights through the shared engine. Audit both profile atlases and existing packet goldens before proposing integration.

Retain the 90-second offline review pending physical CDU trials. The 12-hour CDU p95 moved from 0.415 to 0.512 ms in one paired run. Repeat under comparable conditions before classifying a regression. Physical, installed simulator, airline and controller gates remain open. [Baseline assessment](V095_ASSESSMENT.md)

### Work Package 2 reconnaissance

Use the isolated read-only X-Plane Dataref MCP utility on codex-dev for interactive discovery in FF757, FF767 and Sparky 747 order. Use one fresh catalogue per installed build. Transfer only corroborated names and units to a build-specific diagnostic manifest. The existing diagnostic on the simulator host remains the timestamped recorder for the installation matrix. See development/xplane-mcp/README.md in the source checkout.
