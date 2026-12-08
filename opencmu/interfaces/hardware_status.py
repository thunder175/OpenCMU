"""Captain-only heartbeat and unread indication, independent of MENU lease.
Only writes OpenCMU-owned simulator datarefs. One packed integer avoids torn state.
"""
import asyncio
import json
import logging
import secrets
import urllib.request
from ..aircraft.flightfactor import ff

LOG = logging.getLogger('OpenCMU')
STATUS = 'opencmu/cdu/runtime_status'


def discover_status():
    base = ff.BASE_REST_URL.split('?')[0].rstrip('/')
    with urllib.request.urlopen(base, timeout=2) as response:
        refs = json.load(response)['data']
    ref = next((r for r in refs if r['name'] == STATUS), None)
    if ref is None:
        raise LookupError('Install the matching OpenCMU.lua bridge')
    return f"{base}/{int(ref['id'])}/value"


def write_status(url, value):
    req = urllib.request.Request(url, data=json.dumps({'data':value}).encode(),
        headers={'Content-Type':'application/json'}, method='PATCH')
    with urllib.request.urlopen(req, timeout=1):
        pass


def status_value(state, token):
    # Require both transport paths AND a native frame before allowing app input.
    if state.display_reset is not None or not (state.bridge_ready and state.display_ready and state.native):
        return 0
    return token * 2 + int(state.session.msg)


async def watch_hardware_status(state):
    loop = asyncio.get_running_loop()
    url = None
    token = secrets.randbelow(1000000) + 1
    logged = False
    link = getattr(state, 'link', None)
    try:
        while True:
            try:
                if url is None:
                    url = await asyncio.to_thread(discover_status)
                token = token % 1000000 + 1
                reset = state.display_reset
                value = status_value(state, token)
                started = loop.time()
                await asyncio.to_thread(write_status, url, value)
                LOG.debug('OpenCMU runtime heartbeat PATCH value=%d elapsed=%.3fs', value, loop.time() - started)
                # Publish zero even if the display has already reconnected.
                # An older write must not clear a newer display failure.
                if reset is state.display_reset:
                    state.display_reset = None
                if not logged:
                    if link is not None:
                        link.journal_event('hardware', 'state', component='heartbeat', outcome='READY')
                    LOG.warning('OpenCMU hardware heartbeat publishing')
                    logged = True
                await asyncio.sleep(.5)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if logged and link is not None:
                    link.journal_event('hardware', 'state', component='heartbeat', outcome='UNAVAILABLE')
                if logged or url is not None:
                    LOG.warning('Hardware status unavailable: %s', exc)
                else:
                    LOG.warning('Hardware heartbeat waiting: %s', exc)
                logged = False
                url = None
                await asyncio.sleep(1)
    finally:
        # Do not depend on successful shutdown: Lua expires the heartbeat itself.
        if url is not None:
            try:
                await asyncio.to_thread(write_status, url, 0)
            except Exception:
                pass
