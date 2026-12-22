# Proposed shared route observation interface

v0.9.8 implements evidence-gated adapters and Local ATC POS RPT consumption.
See [current behavior and installed gates](V098_ASSESSMENT.md). The foundation
notes below describe the original model. No installed mapping is yet verified.

Aircraft adapters translate documented source values into one immutable snapshot consumed by the shared position model. The runtime owns subscriptions. CDU profiles and hardware terminals consume the same snapshot. Communications services may read reviewed fields through existing capability gates.

| Field | Meaning, units and validity |
|---|---|
| Owner | Aircraft build and instance, telemetry generation, flight record ID and route revision. A callsign alone cannot identify a leg |
| Active, following, destination | Typed fix or geographic point, occurrence/index and destination airport identifier. Unknown successor at a discontinuity |
| Revision and execution | Source revision when available and active, modified or unknown status. Discard torn reads across an execution boundary |
| Active and destination ETA | Predicted simulator UTC with target and observation time. Keep date unknown when only time of day exists |
| Last sequenced and crossing time | Event with occurrence, source sequence and simulator UTC. Require evidence of passage. Track direct-to, manual advancement and discontinuity as distinct causes |
| Crossing altitude | Event-aligned feet with explicit pressure or geometric reference and timestamp. Leave unavailable when alignment or reference is unknown |
| Historical fuel | Passage-aligned amount and original unit, source and quantity definition. Boeing report field requires validated historical calculated/totalizer semantics |
| Quality and provenance | Per-field observed, derived, predicted, manual or unavailable, original units, source identifier, validity, monotonic observation/receipt times and derivation inputs where applicable |

Publish changes via the existing runtime. Correlate updates by generation and executed revision. Withhold inconsistent combinations when the source lacks an atomic read. Verify receipt freshness independently of route content changes. Derive timeouts from measured source behavior. Repeated publication of identical text cannot prove passage. Preserve crew edits locally through the existing review workflow.

Proposed initial bounds are one current snapshot and the last 32 validated events per active leg in memory. Deduplicate using owner, route revision and occurrence/event sequence. Evict oldest first. On loss of continuity invalidate current defaults and suspend event creation. Clear events on leg replacement or reload. Start with ephemeral storage. Current fuel and altitude remain present observations. Historical fields require verified event-time evidence and documented alignment tolerance for the aircraft build.

## Foundation implementation

The shared model lives in opencmu/services/native_route.py. Bind an Owner at the start of a leg, interrupt on continuity loss and bind None at closure. The adapter must supply a new generation after reload and reject incoherent cross-revision reads before publishing. One active snapshot and 32 events are retained in memory. Use fresh_field with a per-source age limit. A healthy snapshot alone cannot refresh an old observation. Passage requires independent observed crossing UTC. Historical quantities require the same sampled epoch, explicit unit and an observed source. Adapters must verify the historical fuel definition before offering Boeing report defaults. This foundation has no installed provider.

Each revision identifies a unique executed route. Adapters assign occurrence numbers in passage order, including separate numbers for a repeated fix in a hold. Sequence numbers advance across the leg. A new sequence cannot replay a retained occurrence or an evicted earlier occurrence in the current revision. A repeated bind of the same owner preserves these guards. A new execution requires a fresh revision identity.

On loss of continuity call interrupt with the monotonic interruption time. Ordinary sparse publications stay suspended. Recover explicitly with a coherent active snapshot from the bound owner, received after the interruption, with newly sampled available fields. Missing fields may remain absent. A late crossing sampled before the recovery baseline cannot enter the history. Reload or leg replacement requires a new owner.
