"""Opt-in captain overlay handshake. Only OpenCMU's shared lease is writable."""
import asyncio
import json
import logging
import urllib.request
from ..aircraft.flightfactor import ff
from ..aircraft.flightfactor_menu import enhance
LOG = logging.getLogger('OpenCMU')
LEASE = 'opencmu/cdu/menu_lease'
READY = 'opencmu/cdu/menu_ready'


def discover():
    base = ff.BASE_REST_URL.split('?')[0].rstrip('/')
    with urllib.request.urlopen(base, timeout=2) as response:
        refs = json.load(response)['data']
    ids = {r['name']: int(r['id']) for r in refs if r['name'] in (LEASE, READY)}
    if len(ids) != 2: raise LookupError('Install the matching OpenCMU.lua router')
    return base, ids


def exchange(base, ids, token):
    url = f'{base}/{ids[LEASE]}/value'
    req = urllib.request.Request(url, data=json.dumps({'data':token}).encode(),
                                 headers={'Content-Type':'application/json'}, method='PATCH')
    with urllib.request.urlopen(req, timeout=1): pass
    with urllib.request.urlopen(f'{base}/{ids[READY]}/value', timeout=1) as response:
        return int(json.load(response)['data'])


def eligible(state):
    return bool((state.link.root / 'enable_native_menu.flag').is_file() and
                state.bridge_ready and state.display_ready and state.display_reset is None and
                state.app.mode == 0 and
                state.native and enhance(state.native).enabled)


async def watch_menu_lease(state):
    base = ids = None
    token = 0
    requested = 0
    ticket = None
    verify_until = 0.0
    loop = asyncio.get_running_loop()
    try:
        while True:
            state.menu_changed.clear()
            interval = 0.25
            try:
                if not eligible(state):
                    state.withdraw_overlay()
                    ticket = None
                    if requested:
                        await asyncio.to_thread(exchange, base, ids, 0)
                        requested = 0
                else:
                    if requested and ticket is not None and ticket is not state.overlay_ticket:
                        await asyncio.to_thread(exchange, base, ids, 0)
                        requested = 0
                        ticket = None
                    if ids is None:
                        base, ids = await asyncio.to_thread(discover)
                    if not requested or (ticket is None and loop.time() >= verify_until):
                        token = token % 1_000_000 + 1
                        requested = -token
                        verify_until = loop.time() + 0.5
                    previous = requested
                    # Verification stays negative until this writer finishes the frame.
                    if ticket is not None and state.overlay_sent is ticket and state.overlay_ticket is ticket:
                        if requested > 0:
                            token = token % 1_000_000 + 1
                        requested = token
                    ack = await asyncio.to_thread(exchange, base, ids, requested)
                    if requested < 0 and ack == requested and ticket is None and eligible(state):
                        ticket = state.overlay_ticket = object()
                        state.changed.set()
                    elif requested < 0:
                        interval = 0.05
                    if requested > 0 and (
                        ack not in (requested, previous)
                        or not eligible(state)
                        or ticket is not state.overlay_ticket
                    ):
                        state.withdraw_overlay()
                        await asyncio.to_thread(exchange, base, ids, 0)
                        requested = 0
                        ticket = None
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                LOG.warning('Native MENU disabled: %s', exc)
                state.withdraw_overlay()
                if ids is not None:
                    try:
                        await asyncio.to_thread(exchange, base, ids, 0)
                    except Exception:
                        pass
                base = ids = ticket = None
                requested = 0
                interval = 1
            try:
                await asyncio.wait_for(state.menu_changed.wait(), interval)
            except TimeoutError:
                pass
    finally:
        state.withdraw_overlay()
        if ids is not None and requested:
            try:
                await asyncio.to_thread(exchange, base, ids, 0)
            except Exception:
                pass
