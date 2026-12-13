# Persistent development environment

Inventory on 2026-12-13. Locate the checkout with `git rev-parse --show-toplevel`
(projects/OpenCMU under the operator's development root). Git 2.47.3 uses SSH
origin git@github.com:thunder175/OpenCMU.git and origin/main. Inspect
`git status -sb`, `git branch -vv` and fetch tags and branches before
selecting a base. Verify PR bases with GitHub CLI. Keep identity and credentials private.

Linux codex-dev has a project .venv with CPython 3.13.5, Tcl/Tk 8.6.16
and websockets 16.0. Python 3.11+ with Tk supports SoftCDU. CI uses 3.13.
For a new checkout create a dedicated environment with
`python3 -m venv .venv` and activate it. Use Windows Scripts/Activate.ps1
or POSIX `. .venv/bin/activate`. Install Tk via the platform Python distribution.
Linux GUI tests require xvfb and xauth. The mock router uses Lua 5.4
(local 5.4.7). Allow loopback sockets and use an isolated user home.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p 'test_*.py' -v
xvfb-run -a python -m tests.test_softcdu
lua5.4 tests/router_mock.lua
python tools/build_release.py
```

Build from a clean checkout. Python zipfile and hashlib generate the ZIP,
SHA-256 sidecar and both profiles in dist/opencmu-page-atlas.html.
Check archive contents before sharing. Windows CI also tests extraction
and launcher help in a path with spaces. See [installation](INSTALL.md)
for X-Plane 12, FlightFactor, MobiFlight and FlyWithLua dependencies.
Record actual builds on the [acceptance sheet](V093_ACCEPTANCE.md).

## Private references

Set a shell variable `OPENCMU_REFERENCE_ROOT` to the operator's existing
external references directory. This is a documentation convention, never
an application setting. Use boeing/{737ng,747,757,767}, honeywell, collins,
xplane, protocols/{hoppie,controllers} and evidence beneath it. Only the
Boeing 757/767 inventory and empty 747 and xplane directories were found
there. The 747 excerpt was attached separately. Keep evidence access restricted.
Use a separate temporary tooling environment for PDF text (PyMuPDF 2.2)
and page rendering (pypdfium2 5.15.2 used here). Inspect lines against physical
keys. Never add extracted text or images to the checkout.
See the [manifest](REFERENCE_MANIFEST.md).
