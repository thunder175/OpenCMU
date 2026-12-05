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
                state.bridge_ready and state.display_ready and state.app.mode == 0 and
                state.native and enhance(state.native).enabled)


async def watch_menu_lease(state):
    base = ids = None
    token = 0
    previous = 0
    status = None
    try:
        while True:
            state.menu_changed.clear()
            armed = False
            try:
                want = eligible(state)
                if want or previous:
                    if ids is None: base, ids = await asyncio.to_thread(discover)
                    token = token % 1000000 + 1
                    sent = token if want else 0
                    ack = await asyncio.to_thread(exchange, base, ids, sent)
                    # Lua runs asynchronously: acknowledge current or immediately prior lease.
                    armed = bool(want and eligible(state) and ack > 0 and ack in (sent,previous))
                    previous = sent
                    if want and not armed and status != 'waiting':
                        LOG.warning('Native MENU lease waiting for Lua page verification')
                        status = 'waiting'
                    elif armed and status != 'armed':
                        LOG.warning('Native MENU overlay armed; exclusive selectors available')
                        status = 'armed'
                    elif not want: status = None
                else: status = None
            except asyncio.CancelledError: raise
            except Exception as exc:
                if status != 'error': LOG.warning('Native MENU disabled: %s',exc)
                status = 'error'; base = ids = None
            if armed != state.overlay_ready:
                state.overlay_ready = armed
                state.changed.set()
            # React immediately to native frame/mode changes; keep periodic renewal.
            # Fast acknowledgment retry only while waiting, not throughout the flight.
            if status == 'error':
                await asyncio.sleep(1)
            else:
                interval = 0.05 if status == 'waiting' else 0.25
                try:
                    await asyncio.wait_for(state.menu_changed.wait(), interval)
                except asyncio.TimeoutError:
                    pass
    finally:
        state.overlay_ready = False
        state.changed.set()
        # Lua's lease expires independently if the process stops.
        if ids is not None:
            try: await asyncio.to_thread(exchange, base, ids, 0)
            except Exception: pass
