"""Ordered FlyWithLua inputs and a bounded probe of the dataref subscription."""
import asyncio
import json
import logging
import secrets
import urllib.request

import websockets

from ..aircraft.flightfactor import ff
from .menu_lease import READY as MENU_READY_REF

MODE_REF = "opencmu/cdu/mode"
SEQ_REF = "opencmu/cdu/sequence"
CURSOR_REF = "opencmu/cdu/event_cursor"
PROBE_REF = "opencmu/cdu/bridge_probe"
ECHO_REF = "opencmu/cdu/bridge_echo"
SLOT_REFS = [f"opencmu/cdu/event{i:02d}" for i in range(1, 17)]
REFS = [MODE_REF, SEQ_REF, CURSOR_REF, *SLOT_REFS]
MODE_NAMES = {0: "FMC", 1: "ATC", 2: "AOC"}
SEQ_LIMIT = 100000
PROBE_INTERVAL = 0.5
PROBE_TIMEOUT = 1.0
LOG = logging.getLogger("OpenCMU")


def find_refs():
    base = ff.BASE_REST_URL.split("?")[0].rstrip("/")
    with urllib.request.urlopen(base, timeout=5) as response:
        data = json.load(response)["data"]
    required = {*REFS, PROBE_REF, ECHO_REF}
    ids = {x["name"]: int(x["id"]) for x in data if x["name"] in required | {MENU_READY_REF}}
    if not required.issubset(ids):
        raise LookupError("Missing bridge datarefs: " + ", ".join(sorted(required - set(ids))))
    return base, ids


def write_probe(base, ref_id, token):
    request = urllib.request.Request(
        f"{base}/{ref_id}/value", data=json.dumps({"data": token}).encode(),
        headers={"Content-Type": "application/json"}, method="PATCH",
    )
    with urllib.request.urlopen(request, timeout=0.5):
        pass


def wire_sequence(cursor):
    return (cursor - 1) % SEQ_LIMIT + 1 if cursor else 0


class Bridge:
    """Use the Lua lifetime cursor to order the existing 16 encoded slots."""

    def __init__(self, state):
        self.state = state
        self.last = None
        self.values = {}

    def update(self, changes, *, replay=True):
        self.values.update(changes)
        if not all(ref in self.values for ref in REFS):
            return False
        mode = int(self.values[MODE_REF])
        seq = int(self.values[SEQ_REF])
        cursor = int(self.values[CURSOR_REF])
        if mode not in MODE_NAMES or not 0 <= seq <= SEQ_LIMIT or cursor < 0:
            raise ValueError("Invalid bridge state")
        if wire_sequence(cursor) != seq:
            # Lua writes the slot, sequence and cursor separately.
            return False
        if replay and self.last is not None and cursor < self.last:
            raise RuntimeError("Lua event cursor reset")
        if replay and self.last == cursor:
            return True

        app = self.state.app
        previous_mode = app.mode
        if self.last is None or not replay:
            app.select(mode if replay else 0)
        elif cursor - self.last > len(SLOT_REFS):
            app.select(mode)
            app.notice = "KEY INPUT OVERRUN"
            LOG.warning("OpenCMU key buffer overrun; stale keys discarded")
        else:
            events = []
            for position in range(self.last + 1, cursor + 1):
                number = wire_sequence(position)
                encoded = int(self.values[SLOT_REFS[(number - 1) % len(SLOT_REFS)]])
                if encoded // 100 != number:
                    return False
                events.append(encoded % 100)
            for code in events:
                if code in (90, 91, 92):
                    app.select(code - 90)
                elif code == 93:
                    app.select(2)
                    if app.screen != "SYSTEM CONFIG":
                        app.go("SYSTEM CONFIG")
                    LOG.warning("OpenCMU CONFIG event received")
                else:
                    app.key(code)
                if app.mode:
                    self.state.withdraw_overlay()
        self.last = cursor
        self.state.changed.set()
        if previous_mode != app.mode:
            self.state.withdraw_overlay()
            self.state.menu_changed.set()
            LOG.warning("Captain display mode: %s", self.state.mode)
        return True


async def read_subscription(ws, state, base, ids):
    names = {str(ids[ref]): ref for ref in [*REFS, ECHO_REF, MENU_READY_REF] if ref in ids}
    await ws.send(json.dumps({"type": "dataref_subscribe_values", "req_id": 1,
        "params": {"datarefs": [{"id": int(ref)} for ref in names]}}))
    bridge = Bridge(state)
    loop = asyncio.get_running_loop()
    token = secrets.randbelow(1_000_000_000) + 1
    reply = None

    async def run_probes():
        nonlocal token, reply
        while True:
            token = token % 1_000_000_000 + 1
            reply = loop.create_future()
            started = loop.time()
            await asyncio.wait_for(asyncio.to_thread(write_probe, base, ids[PROBE_REF], token), PROBE_TIMEOUT)
            LOG.debug("OpenCMU bridge probe PATCH token=%d elapsed=%.3fs", token, loop.time() - started)
            try:
                echo = await asyncio.wait_for(reply, PROBE_TIMEOUT)
            except TimeoutError as exc:
                raise TimeoutError("No Lua probe echo on dataref subscription") from exc
            if echo > 0:
                await asyncio.sleep(PROBE_INTERVAL)

    async def receive_updates():
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("type") == "result" and msg.get("success") is False:
                raise RuntimeError("Dataref subscription rejected")
            if msg.get("type") != "dataref_update_values":
                continue
            values = {names[k]: v for k, v in msg.get("data", {}).items() if k in names}
            echo = values.pop(ECHO_REF, None)
            menu_ack = values.pop(MENU_READY_REF, None)
            if state.bridge_ready and echo is not None and echo <= 0:
                raise RuntimeError("Lua probe reset")
            complete = bridge.update(values, replay=state.bridge_ready)
            if menu_ack is not None:
                state.menu_ack = (menu_ack, loop.time())
                state.menu_changed.set()
            if reply is not None and not reply.done() and echo in (token, -token):
                reply.set_result(echo)
                if echo > 0 and complete and not state.bridge_ready:
                    # Adopt the current mode without applying pre-connection keys.
                    bridge.last = None
                    bridge.update({})
                    state.bridge_ready = True
                    state.menu_changed.set()
                    LOG.warning("OpenCMU bridge verified via Lua probe")

    # Keep receiving key, probe and MENU updates during a slow REST write.
    tasks = (asyncio.create_task(run_probes()), asyncio.create_task(receive_updates()))
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def watch_mode(state):
    while True:
        try:
            base, ids = await asyncio.to_thread(find_refs)
            # Mark the bridge unavailable before waiting for the WebSocket close handshake.
            async with websockets.connect(ff.BASE_WEBSOCKET_URI, open_timeout=5, close_timeout=1) as ws:
                try:
                    await read_subscription(ws, state, base, ids)
                finally:
                    state.bridge_ready = False
                    state.menu_ack = (0, 0.0)
                    state.withdraw_overlay()
                    state.app.select(0)
                    state.menu_changed.set()
                    state.changed.set()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOG.warning("OpenCMU bridge unavailable; using native display: %s", exc)
            await asyncio.sleep(2)
