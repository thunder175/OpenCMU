# OpenCMU

**A hardware-first communications management unit for flight simulation.**

FlightFactor 757/767 with the Winwing PFP-4 captain CDU is the primary reference implementation. OpenCMU integrates through MobiFlight and FlyWithLua alongside the native FMC. It shares AOC, ACARS and simulated CPDLC with SoftCDU, a standalone terminal for desktop use, development and validation.

**v0.9.9 Alpha development candidate.** See the [PAC operator guide](docs/PAC_OPERATOR_GUIDE.md), [PAC assessment](docs/V099_ASSESSMENT.md) and [native FMC evidence gates](docs/V098_ASSESSMENT.md). Source is MIT-licensed. See the
[offline guide and acceptance limits](docs/V095_ASSESSMENT.md).
The primary aircraft families are Boeing 747, 757 and 767.

BeyondATC is opt-in. The [v0.9.7 assessment and acceptance procedure](docs/V097_ASSESSMENT.md) records the supported workflows and pending installed checks.

## Capabilities and status

| Capability | Status |
|---|---|
| Standalone SoftCDU, offline demo | User tested |
| Live Hoppie ACARS, TELEX, METAR and TAF | User tested |
| Automatic D-ATIS source selection | v0.8.7g SoftCDU accepted. Both real-world providers remain gated |
| SimBrief flight initialization | Explicit fetch, cached review and pilot adoption. Verified offline with fixtures |
| Airline AOC profiles and loadsheets | Configurable addressing and pilot-reviewed raw TELEX replies |
| Structured PAC loadsheets | Flight and edition checks, complete summary review, explicit acceptance, and read-only OFP comparison |
| Native PAC booking and inbox | Opt-in account connection, booked OFP adoption and company printer uplinks. Local OOOI recording. PAC flight tracking and filing remain gated |
| FlightFactor 757/767 captain PFP-4 integration via MobiFlight and FlyWithLua | 767 native display, keys and enhanced MENU user tested |
| Local ATC and mock transport / protocol lab | User tested |
| Expanded Boeing CPDLC | Local ATC only for directed levels, heading, offset, weather deviation, climb plus weather, expectation queries and local present-value reports. No new live formats |
| Structured ATC altitude, speed, route and voice requests | DEMO on SoftCDU and the captain CDU. Legacy structured requests in Mock ATC and Protocol Lab are local records only |
| Live Simulation CPDLC | Selectable Hoppie facilities including KUSA. Pilot-confirmed logon, supported replies, flight-level and speed requests, single-fix direct requests, logoff and read-only session archive. Verified offline. Initial KUSA logon and unavailable controller service observed live on SoftCDU and FF767/PFP-4. Staffed KUSA acceptance pending |
| Automated CPDLC facility transfer | Exact Hoppie HANDOVER command, source dialogue completion and correlated target logon. Verified offline. Independent live acceptance pending |
| Physical MSG and runtime watchdog | Native MENU, selector routing, native FMC and fallback accepted on FF767/PFP-4 at `171446d` |
| X-Plane 12 native telemetry | Opt-in read-only acquisition and shared engineering diagnostics. Offline verified. FlightFactor and physical acceptance pending |
| Native FMC route data | FF757, FF767 and Sparky747 adapter infrastructure and reviewed Local ATC POS RPT defaults verified with synthetic contracts. All installed mappings remain gated pending aircraft evidence. No additional live report formats |
| Automatic OOOI and flight log | Offline-verified OUT, OFF, ON and IN, local record recovery and explicit manual corrections. Physical validation pending |
| Hoppie airline progress | Cumulative updates to an explicitly authorized simulation dispatch recipient. Relay and duplicate handling verified offline. Live dispatch compatibility pending |
| Networked CPDLC on physical captain CDU | Opt-in Live Simulation uses the shared captain runtime. Physical acceptance pending |
| Modular avionics presentation | Pegasus default and selectable 747-400 profile in the v0.9.3 baseline. Shared services; offline profile parity verified. Physical acceptance pending |
| Oceanic position reports and ADS-C | [Local ATC manual reports and synthetic periodic demonstration](docs/V095_PAGES.md). No network ADS-C or live position reports |

## Quick start

For general setup, use the [installation guide](docs/INSTALL.md). The [December 12, 2026 event quick-start guide](docs/EVENT_QUICK_START.md) is retained as a historical v0.9.1c walkthrough; page paths may differ in later profiles.

For the FlightFactor/PFP-4 cockpit, install the captain runtime and validate the MobiFlight and Lua integration in DEMO. [Physical installation](docs/INSTALL.md#existing-physical-installation-windows-captain-ff767-pfp-4)

For standalone SoftCDU, run `Start_OpenCMU.bat` on Windows or `python softcdu.py` with Python 3.11+ and Tkinter. Choose **Development Lab** for offline flight plans, weather, messages, loadsheets and ATC fixtures. **Advanced options** selects the offline transport or airline fixture. The Development menu also provides synthetic flight telemetry. Choose **Configuration** to edit shared settings offline, **Integrated Preview** to exercise the synthetic native MENU, or **Live Simulation** for a separately confirmed network launch.

SoftCDU uses Python's standard library and Tk. Hardware, optional X-Plane telemetry and the complete regression suite require `websockets` from `requirements.txt`. See [installation and launcher equivalents](docs/INSTALL.md).

**Live Simulation** uses one CPDLC workflow for SoftCDU and the captain runtime. For an authorized simulated flight, use the connected callsign, select the ATS unit offering CPDLC and keep voice available. KUSA shows hub logon and controller service separately. Confirm network authorization before use. [Hoppie interface](docs/HOPPIE_ICD.md) · [Independent acceptance](docs/INSTALL.md#v088a-independent-cpdlc-acceptance)

When the current facility sends a supported HANDOVER, Live Simulation waits for its open dialogues before transferring. ATC LOGON/STATUS shows ACT CTR, NEXT CTR and transfer progress. Internal KUSA controller changes keep the same hub session. [Transfer operation and evidence](docs/HOPPIE_ICD.md#automated-facility-handoff)

## Read-only aircraft telemetry

On a computer running X-Plane 12.1.1 or later, set `"telemetry": {"enabled": true}` in private OpenCMU settings and restart. On the captain CDU or SoftCDU, enable diagnostic mode and open **CONFIG → DIAGNOSTICS → TELEMETRY**. Acquisition uses the local simulator Web API and works with Hoppie disconnected and while the PFP-4 displays the native FMC. The setting defaults to off. [Telemetry mappings and limits](docs/TELEMETRY_ICD.md) · [Operator acceptance](docs/TELEMETRY_ACCEPTANCE.md)

## OOOI flight lifecycle

Set a flight number, origin and destination under **ACARS → FLT INIT**. Open **FLT LOG** from **OPS** or a phase menu and confirm **NEW LEG** before leaving the gate. OpenCMU captures OUT, OFF, ON and IN from valid telemetry while the runtime is active, including while the physical CDU shows the native FMC. Flight Log pages review event UTC and fuel, manual entries, totals and progress status. Finish the leg with **COMPLETE** to start another.

SoftCDU **Standalone Offline** uses real local simulator telemetry and the private flight record without a Hoppie credential. **Development Lab** uses synthetic data. Airline reporting is separately authorized in **CONFIG → FLT PLANNING → OOOI**. [Flight lifecycle](docs/OOOI.md) · [Refinement assessment](docs/V091_ASSESSMENT.md)

## CDU pages and airline profiles

Select the avionics presentation from SoftCDU Session → Avionics presentation or CONFIG → AIRCRAFT; the saved selection applies on restart. Pegasus is the compatibility default. The 747-400 profile is a presentation option, not a native aircraft adapter. See [profile architecture](docs/AVIONICS_PROFILE_ARCHITECTURE.md) and [747 comparison](docs/747_PROFILE_COMPARISON.md).

Open CONFIG to choose Generic, Pagani Air Cargo or Custom. Airline changes apply after restart. Generic TELEX works with a manually entered recipient, and the Pagani parser is optional. See the [portable airline profile schema](docs/AIRLINE_PROFILE.md) and [page fidelity matrix](docs/PAGE_FIDELITY.md). Generate a local offline atlas with `python tools/build_page_atlas.py`, or open `docs/opencmu-page-atlas.html` from the deployment ZIP.

CONFIG → DIAGNOSTICS has a persistent **Diagnostic Mode** toggle, default OFF. Enable it to view link, CPDLC and hardware details. The operational pages keep their normal link, service and session indications in either mode. Use **ATC RECOVERY** on that page for deliberate local session recovery. ATC LOGON/STATUS shows **RESET** when the session needs reconciliation or a dialogue blocks normal closure.


The captain runtime and Live Simulation SoftCDU keep a local communications journal. CONFIG diagnostics shows ownership, capacity and write status. The journal retains up to **1 MiB per file**, with one previous run and up to **64 KiB** of pending data. [Journal location, retention and privacy](docs/COMMS_JOURNAL.md)

D-ATIS offers AUTO, VATSIM and REAL. AUTO checks VATSIM first, and DEP and ARR accept an eligible general bulletin with its reported classification. The ordinary ACARS inbox shows the received METAR, TAF and D-ATIS bulletin text. CONFIG → DIAGNOSTICS → ATIS RESULTS shows provider and selector outcomes. Live ATIS.info and ATIS.guru remain gated pending supported access and usage terms. See [weather policies, provider evidence and diagnostics](docs/WEATHER_PROVIDERS.md).

## Architecture

- `opencmu/` — shared application, display, aircraft adapters, interfaces, pages and services.
- `hardware/` — FlyWithLua and MobiFlight entry points; anonymous mapping reference, not a complete cockpit project.
- `launchers/` — Windows launchers; `softcdu.py` remains at the root.
- `tests/` — offline unit, GUI, display and Lua mocks; synthetic mapping fixtures.
- `docs/` — installation and test procedures.
- `.github/` — offline regression workflow and issue templates.

Shared pages and services run through the same core session on both terminals. Live and synthetic ATC share message bookkeeping. Transport, aircraft routing, hardware publication and offline scenario control each have their own entry points. See [design history](DESIGN.md), [roadmap](ROADMAP.md), [changelog](CHANGELOG.md), [contribution guidance](CONTRIBUTING.md) and [security](SECURITY.md).

## Deployment packaging

Run `python tools/build_release.py` to generate a conventional flat runtime ZIP in `dist/`. It excludes private hardware projects and local state; use the existing private project for hardware deployment.

## Local regression tests

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p 'test_*.py' -v
python -m tests.test_softcdu
lua tests/router_mock.lua
```

GUI tests need a display (on headless Linux, use `xvfb-run -a python -m tests.test_softcdu`). Tests use local fixtures or mocked responses. GitHub Actions runs the same offline checks. The offline benchmark measures Tk rendering, CPDLC retention and regression runtime on the same fixture workload. [v0.9.0 telemetry performance report](docs/V090_ASSESSMENT.md) · [v0.8.9 architecture baseline](docs/V089_ASSESSMENT.md)

## References and disclaimer

[Hoppie ACARS](https://www.hoppie.nl/acars/system/tech.html), [VATFLOW vUSAlink](https://vatflow.io/vusalink/index.html), [EasyCPDLC Modernized](https://github.com/fresH229a/EasyCPDLC-Modernized). These are interoperability and design references, not bundled dependencies or endorsements. The stock MobiFlight script must be provided by the user's own installation. Proprietary manuals and personal project files are not included.

**For flight simulation only. Not certified avionics; never use in real-world aviation.** Independent live interoperability and physical acceptance are pending. Planned work is tracked in the [roadmap](ROADMAP.md); unsupported functions are not implied by their presence in a reference layout.
