# OpenCMU

**An aircraft-independent communications management unit for flight simulation.**

OpenCMU brings simulated airline operational communications (AOC), ACARS and experimental CPDLC to desktop and physical cockpit terminals. Its modular architecture is inspired by Honeywell Pegasus interfaces and preserves native flight-management functions.

**Alpha baseline v0.8.8.** Source is MIT-licensed.

## Capabilities and status

| Capability | Status |
|---|---|
| Standalone SoftCDU, offline demo | User tested |
| Live Hoppie ACARS, TELEX, METAR and TAF | User tested |
| Automatic D-ATIS source selection | v0.8.7g SoftCDU accepted. Both real-world providers remain gated |
| SimBrief flight initialization | Explicit fetch, cached review and pilot adoption. Verified offline with fixtures |
| Airline AOC profiles and loadsheets | Configurable addressing and pilot-reviewed raw TELEX replies |
| Structured PAC loadsheets | Flight and edition checks, complete summary review, explicit acceptance, and read-only OFP comparison |
| FlightFactor 757/767 captain PFP-4 integration via MobiFlight and FlyWithLua | 767 native display, keys and enhanced MENU user tested |
| Local ATC and mock transport / protocol lab | User tested |
| Structured ATC altitude, speed, route and voice requests | DEMO on SoftCDU and the captain CDU, plus offline mock and protocol-lab fixtures |
| KUSA external simulated logon and information uplink | User reported successful logon; hub reported service not in use |
| Live CPDLC station selection and review | Opt-in. Manual logon and logoff, uplink review and session archive. Responses disabled. Independent endpoint acceptance pending |
| External CPDLC responses | Restricted to explicitly consenting controlled test peers. Offline regressions passed. Independent endpoint acceptance and simulation-network authorization pending |
| Physical MSG and runtime watchdog | Native MENU, selector routing, native FMC and fallback accepted on FF767/PFP-4 at `171446d` |
| Networked CPDLC on physical captain CDU | Opt-in experimental profiles use the shared runtime. Physical acceptance pending |

## Quick start

Run `Start_OpenCMU.bat` on Windows or `python softcdu.py` with Python 3.11+ and Tkinter. Choose **Development Lab** for offline flight plans, weather, messages, loadsheets and ATC fixtures. **Advanced options** selects the offline transport or airline fixture. Choose **Configuration** to edit shared settings offline, **Integrated Preview** to exercise the synthetic native MENU, or **Live Simulation** for a separately confirmed network launch.

SoftCDU uses Python's standard library and Tk. Hardware and the complete regression suite require `websockets` from `requirements.txt`. See [installation and old launcher equivalents](docs/INSTALL.md).

Use Local ATC with live ACARS for normal simulation. The opt-in **Live CPDLC** profile adds manual session management and uplink review for authorized simulation stations. The existing controlled-peer and response-validation profiles remain available for coordinated acceptance. See the [independent interoperability checklist](docs/INSTALL.md#v088-independent-cpdlc-acceptance).

## CDU pages and airline profiles

Open CONFIG to choose Generic, Pagani Air Cargo or Custom. Airline changes apply after restart. Generic TELEX works with a manually entered recipient, and the Pagani parser is optional. See the [portable airline profile schema](docs/AIRLINE_PROFILE.md) and [page fidelity matrix](docs/PAGE_FIDELITY.md). Generate a local offline atlas with `python tools/build_page_atlas.py`, or open `docs/opencmu-page-atlas.html` from the deployment ZIP.

D-ATIS offers AUTO, VATSIM and REAL. AUTO checks VATSIM first, and DEP and ARR accept an eligible general bulletin with its reported classification. The ordinary ACARS inbox shows the received METAR, TAF and D-ATIS bulletin text. CONFIG → DIAGNOSTICS → ATIS RESULTS shows provider and selector outcomes. Live ATIS.info and ATIS.guru remain gated pending supported access and usage terms. See [weather policies, provider evidence and diagnostics](docs/WEATHER_PROVIDERS.md).

## Architecture

- `opencmu/` — shared application, display, aircraft adapters, interfaces, pages and services.
- `hardware/` — FlyWithLua and MobiFlight entry points; anonymous mapping reference, not a complete cockpit project.
- `launchers/` — Windows launchers; `softcdu.py` remains at the root.
- `tests/` — offline unit, GUI, display and Lua mocks; synthetic mapping fixtures.
- `docs/` — installation and test procedures.
- `.github/` — offline regression workflow and issue templates.

See [design history](DESIGN.md), [roadmap](ROADMAP.md), [changelog](CHANGELOG.md), [contribution guidance](CONTRIBUTING.md) and [security](SECURITY.md).

## Deployment packaging

Run `python tools/build_release.py` to generate a conventional flat runtime ZIP in `dist/`. It excludes private hardware projects and local state; use the existing private project for hardware deployment.

## Local regression tests

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p 'test_*.py' -v
python -m tests.test_softcdu
lua tests/router_mock.lua
```

GUI tests need a display (on headless Linux, use `xvfb-run -a python -m tests.test_softcdu`). Tests use local fixtures or mocked responses. GitHub Actions runs the same offline checks.

## References and disclaimer

[Hoppie ACARS](https://www.hoppie.nl/acars/system/tech.html), [VATFLOW vUSAlink](https://vatflow.io/vusalink/index.html), [EasyCPDLC Modernized](https://github.com/fresH229a/EasyCPDLC-Modernized). These are interoperability and design references, not bundled dependencies or endorsements. The stock MobiFlight script must be provided by the user's own installation. Proprietary manuals and personal project files are not included.

**For flight simulation only. Not certified avionics; never use in real-world aviation.** Live CPDLC trials are experimental, not an operationally validated virtual ATC client. Keep normal simulation communications available and respect network rules.
