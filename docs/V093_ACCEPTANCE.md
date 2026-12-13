# OpenCMU 0.9.3 Alpha | Avionics profile acceptance

Flight simulation only. Save a working copy of this sheet outside the installation.
Mark each item PASS, FAIL or BLOCKED and add notes by ID. Unmarked items are untested.

| Test record | Value |
|---|---|
| Date, tester, ZIP SHA-256 | |
| Windows, Python and Tk versions | |
| X-Plane 12 build, FlightFactor model and version | |
| PFP-4 firmware, MobiFlight and FlyWithLua versions | |
| Previous OpenCMU version and backup location (keep private) | |

## A. Prepare the candidate

- [ ] A1. In PowerShell run `Get-FileHash .\OpenCMU_0.9.3_alpha.zip -Algorithm SHA256`. Compare the full hash with the supplied .sha256 file. Stop on mismatch. Extract into a new folder.
- [ ] A2. Use Python 3.11+ with Tk. From PowerShell in the extracted folder, run the following command for each desktop launch. Use a new settings directory for this run and reuse it through B and C.

```powershell
.\Start_OpenCMU.bat --settings-dir "$env:TEMP\OpenCMU-093-test"
```

Use **Development Lab** with the same offline fixture on each launch. Keep Live Simulation disconnected. No Hoppie credentials or real dispatch messages are needed. See [installation](INSTALL.md) for fixture controls.

## B. SoftCDU and 747-400

- [ ] B1. Open CONFIG → AIRCRAFT. Confirm Pegasus is active. Record aircraft or adapter, airline and callsign. Use the same fixture state when comparing values after restart.
- [ ] B2. Open Session → Avionics presentation. Save 747-400. The active session stays Pegasus. Close normally, relaunch with A2 and confirm 747 is active. Aircraft identity, airline and callsign must not change because of the preset.
- [ ] B3. From MENU open FMC COMM 1/2. Use NEXT PAGE for 2/2 and PREV PAGE to return. On 2/2 open link status at 4R and return to 2/2. Try WIND REQUEST. Expect FUNCTION NOT AVAILABLE and no request.
- [ ] B4. On 1/2 use 4R for COMPANY AOC. Open weather, TELEX, SimBrief and load control. Verify return navigation. Use the synthetic OFP and loadsheet fixtures if exercising data entry.
- [ ] B5. Review a fixture ATC message. From ATC LOG use 6R for the archive and 6R again for the current log. Confirm the correct view even when the archive is empty.
- [ ] B6. Open [the atlas](opencmu-page-atlas.html) from the ZIP. Select the 747 profile and ATC INDEX state “live categories and INOP functions”. Compare it and both FMC COMM pages with the [747 comparison](747_PROFILE_COMPARISON.md). Check REQUEST at 2L, LOG at 4L and LOGON/STATUS at 5L. Verify blank 3R and 6R, clearance 4R and voice 5R on the live index and status at 6R on both FMC COMM pages. The offline fixture index includes test controls. Record this as a visual review only.

## C. Rollback and fallback

- [ ] C1. In CONFIG → AIRCRAFT press NEXT (1R) to stage Pegasus, then CANCEL (6L). Reopen and confirm 747 is still selected. Repeat and SAVE (5R). Expect RESTART TO APPLY. Relaunch with A2 and verify Pegasus menus and unchanged unrelated settings.
- [ ] C2. For fallback, use a second empty test folder. Put only `{"mode":"demo","cdu":{"profile":"unknown-test"}}` in its config.json. Launch with A2 using that folder instead. Expect Pegasus and UNKNOWN CDU PROFILE on CONFIG AIRCRAFT. Close without saving and verify the file is unchanged. Never edit operational settings for this check.

## D. Parked FlightFactor and captain PFP-4

Repeat per aircraft tested. Record an unavailable model as untested. Close SoftCDU before starting hardware tests.

- [ ] D1. Close X-Plane and MobiFlight. Back up runtime, launcher, Lua, private settings and project outside Scripts. For a working 0.9.2a install replace only the entire `%LOCALAPPDATA%\OpenCMU\runtime\opencmu` folder with the ZIP's `opencmu` folder. Keep the existing launcher, Lua and mappings. See [physical setup](INSTALL.md#existing-physical-installation-windows-captain-ff767-pfp-4) for other installations.
- [ ] D2. Use DEMO mode, the existing verified MENU overlay and a parked aircraft. Start X-Plane 12 and MobiFlight. Confirm Pegasus starts, 1L FMC and 5R SETTINGS work, native scratchpad input works and MENU returns normally.
- [ ] D3. Check 2L ACARS, 3L local ATC and 4R CONFIG. Exercise a familiar AOC flow and an ATC request through verification. Confirm one action per press, correct labels, no stuck keys and normal return to native FMC.
- [ ] D4. In CONFIG → AIRCRAFT stage 747 with 1R and cancel with 6L. Verify Pegasus persists. Save 747 with 5R after staging again. Confirm restart is requested and Pegasus stays active. Before restarting, reselect and save Pegasus. Restart the runtime and verify Pegasus, native FMC and unchanged aircraft, airline and credential settings. This does not test native 747 hardware.
**Recovery if needed.** If deployment fails, close both applications, restore the backed-up installation and settings together, then verify the previous native MENU and Pegasus behavior. Record rollback only if performed.

## Operator decision

| Area | PASS / FAIL / BLOCKED / UNTESTED | Notes |
|---|---|---|
| SoftCDU and 747 visual review | | |
| Profile rollback and fallback | | |
| FlightFactor 757 and PFP-4 | | |
| FlightFactor 767 and PFP-4 | | |

For each finding record ID, reproduction steps, expected and observed behavior, and sanitized evidence. Exclude credentials, private configuration and personal identifiers.

Decision (accept / hold) ______  Outstanding findings or untested coverage ______  Date ______

This sheet covers presentation and regression checks. Live dispatch, independent CPDLC interoperability and native 747 FMC integration are outside this test.

## E. Inherited gates (record separately, all open on this build)

Preserve [earlier flight observations and detailed procedures](TELEMETRY_ACCEPTANCE.md).
The December 12 v0.9.1c exchanges and earlier KUSA hub acceptance with
service unavailable establish only the recorded cases. A merge or CI pass
closes none of these gates.

- [ ] E1 (0.9.2 series). On installed Windows verify MobiFlight mappings, authorized repair, backup and rollback. Repeat PFP-4 request, scratchpad, archive and native FlightFactor coexistence checks on both models.
- [ ] E2 (0.9.2). With permission demonstrate alphanumeric facility logon, then independently verify staffed US/KUSA service, matching request, response and termination. Record peer versions and availability separately.
- [ ] E3 (0.9.1–2). Interrupt telemetry on ground and airborne. Reconnect without duplicate OOOI events. Restart across successive legs, retain a manually closed incomplete leg and compare times and provenance.
- [ ] E4 (0.9.2). Retrieve historical communications after restart. Confirm read-only status and isolation from current replies.
- [ ] E5 (0.9.1 onward). With airline authorization confirm dispatch receipt and cumulative progress independently. Record uncertain delivery without automatic retry.
