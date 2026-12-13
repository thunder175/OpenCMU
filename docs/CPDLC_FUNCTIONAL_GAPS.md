# CPDLC functional gaps for 0.9.4 Alpha

All rows target **both** presentations unless qualified. P numbers are
767 5.45 pages (Rev 24), J numbers 747 5.33 pages. Ranges point to the
related workflow, not necessarily an exact element. See [manifest](REFERENCE_MANIFEST.md).
Pegasus §17 navigation is inherited from [prior review](PAGE_FIDELITY.md).
No new Honeywell comparison. Priorities 1–5 follow the proposed work order,
H is held beyond this increment. Classes are P presentation, C composition,
U uplink, D dialogue, F simulator integration and S separate service.

[Peer evidence](CPDLC_INTEROPERABILITY.md) uses T+ for a TopSky 2.2 documented
class, T− for a documented exclusion, V for a vatSys a1afde2 parser template,
V* for a case also seen in its test source. Numbers following V are candidate
DM identifiers. A dash means unknown, including all unlisted peers.
Parser coverage does not establish operational acceptance.

For every row test both profiles, blank/invalid input, complete review, cancel,
INOP and no traffic when gated. Q means new request MIN, provisional Y,
correlate standby then final answer or refusal by MRN within current authority
and session. R means explicit reply using fresh MIN, original uplink reference
and provisional N. A means a new manually confirmed report, provisional N
with no MRN. These are test hypotheses for new forms. Verify duplicate,
late, wrong-peer, transfer and uncertain-delivery behavior for each exchange.

| ID · order/class | P / J | 0.9.3 baseline → target CDU | Catalog and required data | Peer | Outcome and specific test | Candidate status |
|---|---|---|---|---|---|---|
| G01 1P | 11–19 / 12–19 | Existing request menu → flag unavailable variants | profile labels from capability policy, no aircraft input | — | no packet, compare keys and returns | Both offline layouts |
| G02 1C | 13–19 / 14–19 | Live FL, speed and direct → preserve entry | DM6/18/22, pilot FL/IAS/Mach/fix | T+ V6/18/22* | Q clearance, compare exact wire including K suffix | Live baseline preserved |
| G03 1C | 25–28 / 20–23 | Fixture multi only → paged review | typed required/optional fields, allowlisted pairs | V*9+65 | Q whole reply, test edit invalidation and partial answer | Offline DM9 + DM65 only |
| G04 2C | 18–19 / 18–19 | No heading → route heading field | DM70 degrees and reference from pilot | T+ V70 | Q vector, test bounds and magnetic/true ambiguity | Offline DM70 |
| G05 2C | 13–14 / 14–15 | Simple FL only → climb/descent choice | DM9/10 pilot target and direction | T+ level class V*9/10 | Q level, test aliases and units | Offline DM9/10 |
| G06 2C | 13–14 / 14–15 | No block → lower/upper | DM7 pilot pair | T− V7 | Q block, reject inverted limits | Held, no peer contract |
| G07 2C | 13–14 / 14–15 | No cruise climb → mode | DM8 pilot target | T− V8 | Q level, test mode exclusivity | Offline DM8 |
| G08 2C | 16–17 / 17–18 | INOP offset → distance/side | DM15 pilot NM and direction | T− V*15 | Q offset, test missing side | Local DM15, L/R 1–99 NM |
| G09 2C | 18–19 / 18–19 | No weather deviation → via or limit | DM26/27 pilot fixes or distance/side | T− V*26 V27 | Q route, test variable route boundaries | Local DM27 only, L/R 1–99 NM |
| G10 2C | 13–19 / 14–19 | No reasons → weather or performance | DM65/66 optional pilot choice | V*9+65 V66 | inherit Q, prohibit orphan or dual reasons | Offline weather on climb only |
| G11 2C | 2–3 / 2–3 | Fixture voice path, live INOP → contact form | DM20/21 optional pilot frequency | T− V20/21 | Q instructions, test frequency formats | Legacy fixture only |
| G12 2C | 2–3 / 2–3 | Local text only → gated editor, J has no live slot | DM67/68 semantics unresolved, pilot text | T+ V fallback 67 | verify Y vs N, prevent control text and truncation | Legacy local text only |
| G13 2C | 13–14 / 14–15 | No conditional level → AT selector | DM11–14 pilot fix XOR UTC and level | T− V11–14 | Q conditional clearance, test time/fix ambiguity | Held, ambiguous condition |
| G14 2C | 16–17 / 17–18 | No conditional offset → AT selector | DM16/17 pilot fix XOR UTC plus offset | T− V16/17 | Q offset, test midnight and missing fields | Held, no peer contract |
| G15 2C | 15–16 / 16–17 | Single speed → range | DM19 pilot ordered same-unit speeds | T− V19 | Q speed, reject mixed units | Held, unit ambiguity |
| G16 3C | 28–29 / 45–46 | EXPECT INOP → higher/lower/cruise | DM52–54 pilot mode and applicable target | T− V52–54 | Q estimate, never apply as clearance | Offline DM52–54 |
| G17 3C | 28–29 / 45–46 | No speed query → speed/range | DM49/50 pilot speed values | T− V49/50 | Q estimate, test ambiguous speed | Offline DM49 only |
| G18 3C | 28–29 / 45–46 | No route query → return option | DM51 no invented route | T− V51 | Q timing, test unable and delay | Offline DM51 |
| G19 3U | 6–10 / 34–37 | Generic review → distinguish estimate from instruction | classify verified uplink text and RA | — | match Q, reject unrelated clearance as answer | Fixture estimate/refusal only |
| G20 4D | 21–22 / 24–27 | No outstanding list → report queue | bind uplink MIN, peer, session, due condition | — | R after review, duplicate, cancellation, restart tests | Local two-prompt queue and due count |
| G21 4U | 21–22 / 24–27 | No preferred-level handler → pilot entry | exact query and reply unknown, pilot FL only | — | R, distinguish preference from assignment | Held, unknown reply |
| G22 4U | 6–9 / 34–37 | No typed confirmations → present/assigned | DM32/34 vs 38/39, fresh altitude/speed or confirmed assignment | V32/34/38/39 | R, never substitute observed for assigned | Local DM32/34 manual only |
| G23 4D | 21–22 / 24–27 | No level events → leaving/reaching/level | DM28/29/30/37, reviewed level | V28–30/37 | R, no automatic firing after interruption | Held, no event triggers |
| G24 4D | 21–22 / 24–27 | No fix reports → passing/next/ETA/revision | DM31/33/42–46, pilot waypoint and time | V31/33/42–46 | R, preserve earlier estimate and original reference | Held, no verified route |
| G25 4C | 23–26 / 38–41 | Basic UNABLE → reason and optional text | DM1 plus 65/66 or separately vetted text | V1, combinations unknown | R one reply, test cancel and unsupported suffix | Held, combination unknown |
| G26 5C | 30–32 / 42–44 | Position INOP → reviewed snapshot | DM48 schema unknown, pilot route plus fresh sample | T− V48 broad field | A or R, test stale and missing ETA | Assessed, schema missing |
| G27 5F | 30–32 / 42–44 | No native route source → provenance display | optional adapter for active legs, ETA, winds, no wire change | — | no send, reload and missing data tests | Assessed, native data missing |
| G28 HF | 6–10 / 34–37 | No FMC load → separate adapter approval | native route and annunciation contracts missing | — | no action, verify aircraft isolation | Deferred |
| G29 HS | 4–6 / 31–33 | ADS unavailable → independent contract study | endpoint and contract lifecycle unknown | — | no implicit activation, test cancellation offline | 0.9.5 feasibility |
| G30 HS | 2–3 / 2–3 | Clearance INOP → separate regional flows | DCL/RCL schemas and authorization missing | T DCL separate | isolate correlation, no implicit CPDLC send | Deferred |
| G31 HC | 35–39 / 4–11 | Emergency INOP → retain lockout | no authorized workflow | T+ urgency class | inert keys, zero traffic | Inert |
