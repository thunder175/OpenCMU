# Native FMC diagnostic trial

Run each trial from the OpenCMU root with the project Python environment and requirements installed. This separate CLI records sparse raw dataref updates from X-Plane on loopback. Its output is installation evidence. An adapter and independent corroboration are needed before any field can populate a report.

1. Begin with FlightFactor 757. Repeat the entire worksheet on FlightFactor 767 and then Sparky 747. Obtain each aircraft's exact installed variant/build and plugin name/build from the installed product information and plugin manager or vendor manifest. Record the X-Plane build. If a version cannot be established enter **unknown** and flag that trial for follow-up. The collector labels these version fields as operator supplied.
2. Use a synthetic route and a separate JSON manifest per installation and scenario. Record the selected FMC and ground-truth source in your worksheet. Include only specific permitted route datarefs, their documented units or “unknown”. Start with an empty refs object for a simulator UTC connectivity trial. For Sparky see the candidate names in the [inventory](NATIVE_FMC_INTEROPERABILITY.md). Both FlightFactor inventories await vendor evidence.
3. Example manifest, with placeholders to replace before collecting evidence:

```json
{"aircraft":"FF757","aircraft_version":"unknown","plugin":"unknown","plugin_version":"unknown","sim_version":"unknown","scenario":"normal passage","refs":{}}
```

4. Save as trial.json. Select FF757, FF767 or Sparky747 for aircraft. Run from the checkout or extracted package root:

```sh
python -m tools.native_fmc_diagnostic trial.json trial-001.jsonl --seconds 300
```

Use a new output name each time. The utility records discovery metadata, missing names, raw wire values and elapsed seconds. UTC is included automatically. One subscription covers all present candidates. Missing and unchanged are different observations. For a data-type string retain the original base64 wire representation and document the validated decoding and padding separately. Stop with Ctrl+C. Each invocation ends by 900 seconds of collection or before exceeding 10 MiB of JSONL. A full file may end at the last complete sample. A connection failure retains partial evidence. Start a fresh capture after reload.

### Controlled simulator worksheet

For every row record the file name, build manifest, elapsed and simulator UTC before and after the operator action, expected and observed values, units, validity indicators and the source used for independent comparison. Use separate capture files across reloads and legs.

| Scenario | Compare with independent observations |
|---|---|
| Normal passage through two fixes | Mark actual passage using the simulator clock and independent position/leg evidence. Compare active, following, previous, predicted ETA and any reported ATA. Check historical quantities only at the passage epoch |
| Direct-to | Mark selection and execution separately. Check skipped fixes produce no observed passage |
| Active route edits | Enter MOD, cancel, re-enter and EXEC. Compare revision, active target, destination and both ETAs at each step |
| Discontinuity, hold, manual sequence | Track occurrence through repeated names, route gaps and manual advances. Record how the aircraft signals each cause |
| UTC midnight | Compare 23:59 to 00:00. Record wraps and time jumps separately. UTC of day alone supplies no calendar date |
| Reload and successive legs | Repeat the callsign on a new leg. Capture instance/build and reset behavior. Verify loss of old events and estimates in replay |
| Missing, invalid, stale | Include one unavailable candidate. Document blank/sentinel values, pause, disconnect and recovery. Distinguish a quiet field from a stopped stream using UTC and the independent clock |

For each field tabulate consecutive elapsed-time differences between **changed values**, their min/median/max and duration of quiet periods. Record UTC sample intervals separately. Report ambiguous changes as unknown. Retain only synthetic redacted evidence and ask an independent operator to reproduce the scenario before proposing a specific mapping. Prior flight-deck evidence, dataref names and display strings alone do not establish semantics.

For a simulator-free smoke test in the source checkout run `python -m unittest tests.test_native_route`. The fixtures exercise wire updates across midnight, a silent socket and an unavailable field.
