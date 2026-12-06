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


ACK_TIMEOUT = 1.5
ACK_RETRY = 0.05
RENEW_INTERVAL = 0.25
RECOVERY_INTERVAL = 0.75


def ineligible_reason(state):
    if not (state.link.root / 'enable_native_menu.flag').is_file():
        return 'overlay flag disabled'
    if not state.bridge_ready:
        return 'bridge probe unverified'
    if not state.display_ready or state.display_reset is not None:
        return 'display unavailable or heartbeat reset pending'
    if state.app.mode != 0:
        return 'CDU left native mode'
    if not state.native or not enhance(state.native).enabled:
        return 'native MENU signature unavailable'
    return None


def eligible(state):
    return ineligible_reason(state) is None


class LeaseWithdrawn(Exception):
    pass


async def wait_menu_change(state, interval):
    try:
        await asyncio.wait_for(state.menu_changed.wait(), interval)
    except TimeoutError:
        pass
    state.menu_changed.clear()


async def wait_for_ack(state, base, ids, token, ticket):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ACK_TIMEOUT
    while True:
        check_ticket(state, ticket)
        LOG.debug('Native MENU lease request token=%d', token)
        ack = await asyncio.to_thread(exchange, base, ids, token)
        LOG.debug('Native MENU lease readback requested=%d ack=%d', token, ack)
        check_ticket(state, ticket)
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise TimeoutError(f'lease {token} not acknowledged in time (last readback {ack})')
        if ack == token:
            return
        # REST can return a previous token (or zero) before Lua runs its frame.
        # Keep the same token on the wire until Lua confirms it.
        await wait_menu_change(state, min(ACK_RETRY, remaining))


def check_ticket(state, ticket):
    reason = ineligible_reason(state)
    if reason is None and ticket is not None and state.overlay_ticket is not ticket:
        reason = 'display publication invalidated'
    if reason is not None:
        raise LeaseWithdrawn(reason)


async def watch_menu_lease(state):
    base = ids = None
    token = 0
    while True:
        if not eligible(state):
            await wait_menu_change(state, RENEW_INTERVAL)
            continue
        ticket = None
        requested = 0
        backoff = False
        try:
            if ids is None:
                base, ids = await asyncio.to_thread(discover)
            # Keep verifying with fresh negative leases while the display writes.
            while True:
                token = token % 1_000_000 + 1
                requested = -token
                await wait_for_ack(state, base, ids, requested, ticket)
                if ticket is None:
                    ticket = state.overlay_ticket = object()
                    state.changed.set()
                    LOG.info('Native MENU verified token=%d; publishing overlay', token)
                if state.overlay_sent is ticket:
                    break
                await wait_menu_change(state, RENEW_INTERVAL)
                check_ticket(state, ticket)
                if state.overlay_sent is ticket:
                    break

            requested = token
            await wait_for_ack(state, base, ids, requested, ticket)
            LOG.info('Native MENU selectors armed token=%d after display send', token)
            while True:
                await wait_menu_change(state, RENEW_INTERVAL)
                check_ticket(state, ticket)
                token = token % 1_000_000 + 1
                requested = token
                await wait_for_ack(state, base, ids, requested, ticket)
        except LeaseWithdrawn as exc:
            LOG.info('Native MENU lease withdrawn: %s (token=%d)', exc, requested)
        except Exception as exc:
            LOG.warning('Native MENU lease failed: %s (token=%d)', exc, requested)
            backoff = True
        finally:
            state.withdraw_overlay()
            if ids is not None and requested:
                try:
                    ack = await asyncio.to_thread(exchange, base, ids, 0)
                    LOG.debug('Native MENU lease revoke token=0 ack=%d', ack)
                except Exception as exc:
                    LOG.warning('Native MENU lease revoke failed: %s', exc)
                    backoff = True
            if backoff:
                base = ids = None
        if backoff:
            await asyncio.sleep(RECOVERY_INTERVAL)
