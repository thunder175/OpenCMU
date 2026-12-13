# OpenCMU v0.9.3 Alpha assessment

The preceding code baseline is `570a662`. PR #30 merged as `16d3231` with
an identical tree and all checks successful. v0.9.3 candidate `ed210b8`
merged in PR #31 as `23d3dfc` with identical contents. The preceding 0.9.2a tree is independently recoverable at
`checkpoint/v0.9.2a-alpha`.

## Frame and behavior comparison

The initial Pegasus extraction generated a byte-identical 222-frame HTML
atlas before the new configuration controls. The final default comparison
retains 217 of 222 exact logical frames. The differences are CONFIG
AIRCRAFT, CONFIG ABOUT and three CONFIG DIAGNOSTICS states. Those
changes are the profile selector and version text. Baseline and final
frames were compared by system, page and state, including every cell's
text, size and color.

The updated combined atlas contains 447 audited frames at 24 columns by
14 rows. It contains 222 Pegasus and 225 747 frames. Of 222 states paired
by system, page and state, 209 have identical display cells. The remaining
paired states reflect the separate system menu, profile configuration,
FMC COMM, ATC index, archive access and verification title. Three 747-only
frames exercise the second FMC COMM page and both standby views. The Pegasus
atlas is byte-identical to the atlas from the preceding draft candidate.

Equivalent requests and dialogue pages use common controllers. An offline
transport test compares encoded requests and exercises wrong-facility
rejection, MIN/MRN correlation and duplicate handling for both profiles.
Existing tests continue exercising handoff, late packets and historical
messages. The new checks also exercise both FMC COMM pages, return to the
correct page, inactive controls and current/archive log navigation.

The operator-supplied 747 datalink excerpt supports the revised organization
of the live ATC index and two FMC COMM pages. The [747 comparison](747_PROFILE_COMPARISON.md)
records exact printed and PDF page references, shared simulator behavior and
remaining deviations. The Delta 737NG manual and BlueBird guide were
unavailable. Collins review and physical acceptance remain outstanding.

## Offline performance and verification

Both revisions ran two compressed 2.5-hour and two compressed 12-hour
flights on the same Linux Cloud host. The 12-hour runs each used one
native subscription, 28 selected fields, 43,201 frames, 4,230,299 bytes,
five current-record writes and zero external requests.

| Compressed 12-hour metric | v0.9.2a | v0.9.3 |
| --- | ---: | ---: |
| Process CPU seconds, range | 12.44–12.81 | 12.49–13.00 |
| CDU render median, ms | 0.0850–0.0867 | 0.0851–0.0852 |
| Retained tracked heap, second run | 11.82 KiB | 15.54 KiB |
| Peak tracked heap, second run | 26.29 KiB | 29.84 KiB |

The candidate uses static data resolved once per terminal. The ranges
overlap and the short-run CDU p95 had an outlier during concurrent tests.
These samples do not isolate a profile-attributable CPU increase. The
retained heap difference is 3.72 KiB in the second 12-hour samples.
These are synthetic telemetry and logical display measurements.

For the existing CPDLC history stress workload, 512 retained messages
were followed by a 120-message synthetic burst. Baseline and candidate
both finished at 171,542 file bytes. Baseline versus candidate loop
p95 was 0.021 ms and 0.027 ms. Peak tracked heap was 812,475 and
813,586 bytes. No protocol timing or writer limits changed.

The baseline passed 347 Python tests and 15 Tk scenarios. The
candidate passed its full Python, Tk, Lua, atlas and packaging checks
offline. PR #31 records the tested revision, checksum and CI.

## Baseline reconciliation on 2026-12-13

The sections above preserve pre-cleanup evidence. Remote main ended at
23d3dfc. PR #32 merged into the old feature at d679047 after PR #31.
Neither remote tip had further commits at fetch. The five documentation
diffs were applied selectively. Local 7f04276 was separate from both tips.
Its operator sheet and packaging checks were adapted without moving that
branch. The [December 12 flight](TELEMETRY_ACCEPTANCE.md) remains evidence
for 0baaef3 only.

| Local check | Result |
|---|---|
| Baseline discovery, ed210b8 (same tree as main) | 353 passed |
| Targeted profile and protocol tests after LSK fixes | 7 passed, including parity and isolation |
| Reconciliation regression on Linux, CPython 3.13.5 | 354 passed, 16 mocked SoftCDU scenarios passed under Xvfb, Lua 5.4 router, rollover and heartbeat/MSG checks passed |
| Atlas comparison against ed210b8 | All 222 Pegasus states identical by system, screen, state and cells. Of 225 747 states only live INDEX and four HOME states changed. Both 24×14 audits clean |
| Deployment and settings subset after adding planning documents (2ff024d) | 21 passed locally including legacy flight migration. Clean ZIP CRC and SHA-256 verified |
| Hosted checks | Consult the cleanup PR for Windows and Linux status at the reviewed commit |

Sandboxed Python discovery and profile runs stalled. The successful runs
used the same virtual environment with local sockets available. Follow
[reproduction steps](DEVELOPMENT.md). No benchmark rerun for static LSK
and footer placement. Worker scheduling, network and persistence are unchanged.

### Housekeeping and disposition

The source build is tools/build_release.py. Retain the historical event
guide, release assessments, fixtures and benchmark programs. Generated
dist files and caches are ignored. No tracked manuals, ZIPs or temporary
benchmark results were found. The operator checklist now has one home.
The archive at 2ff024d had 140 members. Name and content checks found no
private reference PDFs, personal settings, credentials files, journals,
developer home paths or test output. JSON was limited to three approved
examples and the mapping reference. Build only from reviewed clean sources
because the application Python tree is packaged recursively.

Propose checkpoint/v0.9.3-alpha at the reviewed main merge commit after
operator authorization. Keep [physical acceptance](V093_ACCEPTANCE.md)
open. Obtain separate approval of [scope](V094_DEVELOPMENT_PLAN.md) before
branching feature/v0.9.4-cpdlc-expansion from reconciled main. Developer
contact, coordinated peer trials, dispatch and publication require separate
authorization. No new live formats or application version change.
