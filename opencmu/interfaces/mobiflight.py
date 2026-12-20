"""OpenCMU v0.6 alpha: simulated datalink CDU, simulator only.
Keep stock FlightFactor script in the same directory. Captain only for COMM.
"""
import asyncio
import importlib.util
import sys
import json
import logging
import os
import urllib.request
import urllib.parse
from pathlib import Path

import websockets
# MobiFlight's embedded Python may omit the script directory from sys.path.
# Load the original script explicitly from the same directory as this file.
from ..aircraft.flightfactor import ff
from ..aircraft.flightfactor_menu import capture_menu, enhance
from ..aircraft.xplane import XPlaneTelemetry, configure_telemetry
from .menu_lease import watch_menu_lease
from .hardware_status import watch_hardware_status
from ..core.session import Session
from ..core.configuration import ROOT
from ..services.hoppie import Link
from ..services.live_atc import LiveATC
from ..services.communications import Providers
from .. import __version__
from .lua_bridge import watch_mode, MODE_REF, MODE_NAMES

ROWS, COLS = 14, 24
LOG = logging.getLogger("OpenCMU")
FONT = json.dumps({"Target":"Font", "Data":"Boeing"})
DISPLAY_SEND_TIMEOUT = 1.0
DISPLAY_RETRY_DELAY = 1.0


def waiting_page():
    cells = [[] for _ in range(ROWS*COLS)]
    for row, line, color in [(0,"FMC","g"),(6,"WAITING FOR FMC DATA","a"),(8,"CHECK X-PLANE","w")]:
        for i,c in enumerate(line.center(COLS)):
            if c != " ": cells[row*COLS+i] = [c,color,0]
    return json.dumps({"Target":"Display","Data":cells})

WAITING = waiting_page()

class DisplayState:
    def __init__(self, *, captain=False, root=ROOT, journal=True, telemetry=None, lifecycle_owner=None,
                 record_flights=False, beyondatc_client=None, **link_options):
        self.native = None
        self._bridge_ready = False
        self._display_ready = False
        self.display_reset = None
        self.overlay_ticket = None
        self.overlay_sent = None
        self.menu_capture = None
        self.changed = asyncio.Event()
        self.menu_changed = asyncio.Event()
        self.menu_ack = (0, 0.0)
        self.link = Link(self.changed.set, root=root,
                         recipient_root=root if captain else None,
                         journal_root=root if captain and journal else None,
                         initialize_config=captain, **link_options)
        if captain and self.link.config_error:
            LOG.warning('OpenCMU config.json: %s', self.link.config_error)
        atc_service = None
        providers = Providers.load(self.link.config) if captain and self.link.mode == 'live' else None
        if captain and (providers is None or providers.atc == 'legacy'):
            try:
                atc_service = LiveATC.from_config(self.link, history_path=self.link.root / 'cpdlc_hardware_history.json')
            except ValueError as exc:
                LOG.warning("Live Simulation CPDLC disabled: %s", exc)
        elif providers is not None and providers.atc == 'hoppie':
            atc_service = LiveATC(self.link, history_path=self.link.root / 'cpdlc_hardware_history.json')
        self.session = Session(
            self.changed.set, native_adapter='FLIGHTFACTOR', link=self.link, atc_service=atc_service,
            structured_requests=captain, atc_history=self.link.root / 'atc_history.json', telemetry=telemetry,
            telemetry_factory=configure_telemetry if captain else None,
            record_root=root if captain and record_flights else None,
            lifecycle_owner=lifecycle_owner,
            communications=providers, beyondatc_client=beyondatc_client,
            batc_history=self.link.root / 'cpdlc_hardware_beyondatc_history.json' if captain else None,
            hardware_status=lambda: (self.bridge_ready, self.display_ready, self.native is not None),
        )
        self.app = self.session.cdu

    @property
    def bridge_ready(self):
        return self._bridge_ready

    @bridge_ready.setter
    def bridge_ready(self, ready):
        if self._bridge_ready != ready:
            self._bridge_ready = ready
            self.link.journal_event('hardware', 'state', component='LUA bridge',
                                    outcome='READY' if ready else 'UNAVAILABLE')

    @property
    def display_ready(self):
        return self._display_ready

    @display_ready.setter
    def display_ready(self, ready):
        if self._display_ready != ready:
            self._display_ready = ready
            self.link.journal_event('hardware', 'state', component='CDU display',
                                    outcome='READY' if ready else 'UNAVAILABLE')

    def capture_native_menu(self, native, *, manual=False):
        captured = capture_menu(native, manual=manual)
        if captured is None:
            if manual:
                LOG.warning("Manual capture refused: no valid native display frame")
            return False
        path = self.link.root / "native_menu_capture.json"
        if not manual and captured == self.menu_capture and path.is_file():
            return True
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(captured, encoding="utf-8")
            tmp.replace(path)
            self.menu_capture = captured
            LOG.warning("Native %s diagnostic captured (scratchpad removed): %s",
                        "manual" if manual else "MENU", path)
            return True
        except OSError as exc:
            LOG.warning("MENU diagnostic unavailable: %s", exc)
            return False

    @property
    def mode(self):
        return MODE_NAMES[self.app.mode]

    def current(self):
        if self.app.mode: return self.session.render()
        if self.native and self.bridge_ready and self.overlay_ticket is not None:
            return enhance(self.native).display
        return self.native or WAITING

    def withdraw_overlay(self, reason="publication invalidated"):
        if self.overlay_ticket is not None:
            LOG.info("Native MENU overlay withdrawn: %s", reason)
            self.overlay_ticket = self.overlay_sent = None
            self.menu_changed.set()
            self.changed.set()


async def collect_native(queue, device, state):
    """Consume stock script's full snapshots even when COMM is displayed."""
    refs = (device.get_symbol_dataref(), device.get_symbol_size_dataref(),
            device.get_symbol_color_dataref())
    while True:
        values = await queue.get()
        try:
            if not all(ref in values and len(values[ref]) >= ROWS * COLS
                       for ref in refs):
                continue
            native = ff.generate_display_json(device, values)
            if native != state.native:
                state.native = native
                if state.overlay_ticket is not None and not enhance(native).enabled:
                    state.withdraw_overlay("native MENU frame changed")
                state.menu_changed.set()
                if device == ff.CduDevice.Captain:
                    state.capture_native_menu(native)
                if state.mode == "FMC":
                    state.changed.set()
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            LOG.warning("Skipping incomplete FMC frame: %s", exc)


async def watch_capture_request(state):
    """Captain only: explicit local request snapshots the last native frame.
    Never affects display selection or forwards a key to the simulator.
    """
    request = state.link.root / "capture_native_menu.request"
    LOG.warning("Native capture diagnostic enabled; request file: %s", request)
    while True:
        try:
            if request.is_file():
                request.unlink()
                if state.app.mode != 0 or state.native is None:
                    LOG.warning("Manual capture refused: select native FMC MENU and retry")
                else:
                    state.capture_native_menu(state.native, manual=True)
        except OSError as exc:
            LOG.warning("Manual capture request unavailable: %s", exc)
        await asyncio.sleep(0.25)


async def subscribe_native(queue, device, state):
    """Reuse FlightFactor subscription, retry if it exits or initial REST fails."""
    while True:
        try:
            await ff.handle_dataref_updates(queue, device)
            LOG.warning("Native data task ended; retrying")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOG.warning("Native data task failed; retrying: %s", exc)
        state.native = None
        state.withdraw_overlay("native display subscription ended")
        state.menu_changed.set()
        state.changed.set()
        await asyncio.sleep(2)


async def send_display(device, state):
    """One writer per device; wake on changes, resend on reconnect."""
    endpoint = device.get_endpoint()
    while True:
        try:
            async with websockets.connect(endpoint, open_timeout=5, close_timeout=1) as ws:
                last = None
                last_send = 0.0
                last_mode = None
                last_ticket = None
                closed = asyncio.create_task(ws.wait_closed())
                try:
                    async with asyncio.timeout(DISPLAY_SEND_TIMEOUT):
                        await ws.send(FONT)
                    while not closed.done():
                        state.changed.clear()
                        current = state.current()
                        ticket = state.overlay_ticket if state.mode == "FMC" and state.bridge_ready else None
                        delay = None
                        if current != last or ticket is not last_ticket or state.mode != last_mode:
                            sent_mode = state.mode
                            # Cap ordinary native updates at 10 Hz. Interrupt the wait
                            # for a mode transition, overlay publication or withdrawal.
                            if sent_mode == last_mode == "FMC" and ticket is last_ticket is None:
                                delay = max(0, 0.1 - (asyncio.get_running_loop().time() - last_send))
                            if not delay:
                                # A timed-out send ends this connection. The next
                                # writer iteration opens a fresh socket.
                                async with asyncio.timeout(DISPLAY_SEND_TIMEOUT):
                                    await ws.send(current)
                                if not state.display_ready:
                                    state.display_ready = True
                                    state.menu_changed.set()
                                last = current
                                last_mode = sent_mode
                                last_ticket = ticket
                                last_send = asyncio.get_running_loop().time()
                                if ticket is not None and ticket is state.overlay_ticket:
                                    if state.overlay_sent is not ticket:
                                        state.overlay_sent = ticket
                                        state.menu_changed.set()
                                if state.changed.is_set():
                                    continue
                        wake = asyncio.create_task(state.changed.wait())
                        try:
                            await asyncio.wait((wake, closed), timeout=delay, return_when=asyncio.FIRST_COMPLETED)
                        finally:
                            wake.cancel()
                            await asyncio.gather(wake, return_exceptions=True)
                finally:
                    state.display_ready = False
                    state.display_reset = object()
                    state.withdraw_overlay("physical display disconnected")
                    state.menu_changed.set()
                    closed.cancel()
                    await asyncio.gather(closed, return_exceptions=True)
        except asyncio.CancelledError:
            raise
        except (OSError, TimeoutError, websockets.WebSocketException) as exc:
            LOG.warning("Display disconnected (%s): %s", device, exc)
        await asyncio.sleep(DISPLAY_RETRY_DELAY)


async def available_devices():
    found = []
    for device in ff.CduDevice:
        try:
            async with websockets.connect(device.get_endpoint(), open_timeout=3):
                found.append(device)
        except (OSError, TimeoutError, websockets.WebSocketException):
            LOG.info("CDU unavailable: %s", device)
    return found


async def main():
    logging.basicConfig(level=os.environ.get("LOGLEVEL", "WARNING").upper(),
                        format="%(levelname)s:%(message)s")
    LOG.warning("OpenCMU %s started; mode dataref: %s", __version__, MODE_REF)
    devices = await available_devices()
    if not devices:
        LOG.error("No CDU endpoint found. Check MobiFlight and PFP-4.")
    owner = DisplayState(captain=True, record_flights=True)
    tasks = [asyncio.create_task(owner.session.run_links())]
    if isinstance(owner.session.telemetry, XPlaneTelemetry):
        tasks.append(asyncio.create_task(owner.session.telemetry.run()))
    for device in devices:
        captain = device == ff.CduDevice.Captain
        state = owner if captain else DisplayState(lifecycle_owner=owner.session)
        queue = asyncio.Queue()
        tasks.extend([asyncio.create_task(subscribe_native(queue, device, state)),
                      asyncio.create_task(collect_native(queue, device, state)),
                      asyncio.create_task(send_display(device, state))])
        if captain:
            tasks.append(asyncio.create_task(watch_mode(state)))
            tasks.append(asyncio.create_task(watch_capture_request(state)))
            tasks.append(asyncio.create_task(watch_menu_lease(state)))
            tasks.append(asyncio.create_task(watch_hardware_status(state)))
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await owner.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
