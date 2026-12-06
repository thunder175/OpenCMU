"""Opt-in captain overlay handshake. Only OpenCMU's shared lease is writable."""
import asyncio
import json
import logging
import secrets
import urllib.request
from ..aircraft.flightfactor import ff
from ..aircraft.flightfactor_menu import enhance
LOG = logging.getLogger('OpenCMU')
LEASE = 'opencmu/cdu/menu_lease'
READY = 'opencmu/cdu/menu_ready'
REST_TIMEOUT = 1.0
ACK_TIMEOUT = 1.5
# Lua expires a lease at 3 ticks of its second-resolution clock, so the
# earliest expiry is just over 2 seconds after observation.
ACK_FRESHNESS = 1.9
ACK_RETRY = 0.05
RENEW_INTERVAL = 0.25
RECOVERY_INTERVAL = 0.75


def discover():
    base = ff.BASE_REST_URL.split('?')[0].rstrip('/')
    with urllib.request.urlopen(base, timeout=2) as response:
        refs = json.load(response)['data']
    ids = {r['name']: int(r['id']) for r in refs if r['name'] in (LEASE, READY)}
    if len(ids) != 2: raise LookupError('Install the matching OpenCMU.lua router')
    return base, ids


def write_lease(base, ids, token):
    url = f'{base}/{ids[LEASE]}/value'
    req = urllib.request.Request(url, data=json.dumps({'data':token}).encode(),
                                 headers={'Content-Type':'application/json'}, method='PATCH')
    with urllib.request.urlopen(req, timeout=REST_TIMEOUT):
        pass

def read_ack(base, ids, timeout):
    req = urllib.request.Request(f'{base}/{ids[READY]}/value', headers={'Cache-Control': 'no-cache, no-store'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return int(json.load(response)['data'])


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
    check_ticket(state, ticket)
    started = loop.time()
    LOG.debug('Native MENU lease request token=%d', token)
    await asyncio.to_thread(write_lease, base, ids, token)
    LOG.debug('Native MENU lease PATCH token=%d elapsed=%.3fs', token, loop.time() - started)
    while True:
        check_ticket(state, ticket)
        read_started = loop.time()
        budget = started + ACK_FRESHNESS - read_started
        if budget <= 0:
            raise TimeoutError(f'lease {token} freshness budget elapsed before readback')
        ack = await asyncio.to_thread(read_ack, base, ids, min(REST_TIMEOUT, budget))
        now = loop.time()
        latency = now - started
        LOG.debug('Native MENU lease readback requested=%d ack=%d GET=%.3fs total=%.3fs',
                  token, ack, now - read_started, latency)
        check_ticket(state, ticket)
        if ack == token:
            if latency >= ACK_FRESHNESS:
                raise TimeoutError(f'lease {token} matching readback too old ({latency:.3f}s)')
            if latency >= ACK_TIMEOUT:
                LOG.info('Native MENU lease accepted late matching ack=%d total=%.3fs', ack, latency)
            return started
        remaining = ACK_TIMEOUT - latency
        if remaining <= 0:
            raise TimeoutError(f'lease {token} not acknowledged after {latency:.3f}s (last readback {ack})')
        # REST can return a previous token (or zero) before Lua runs its frame.
        # Poll readback without rewriting or advancing the lease.
        await wait_menu_change(state, min(ACK_RETRY, remaining))


def check_ticket(state, ticket):
    reason = ineligible_reason(state)
    if reason is None and ticket is not None and state.overlay_ticket is not ticket:
        reason = 'display publication invalidated'
    if reason is not None:
        raise LeaseWithdrawn(reason)


async def watch_menu_lease(state):
    base = ids = None
    token = secrets.randbelow(1_000_000)
    loop = asyncio.get_running_loop()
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
                issued = await wait_for_ack(state, base, ids, requested, ticket)
                if ticket is None:
                    ticket = state.overlay_ticket = object()
                    state.changed.set()
                    LOG.info('Native MENU verified token=%d; publishing overlay', token)
                if state.overlay_sent is ticket:
                    break
                await wait_menu_change(state, max(0, issued + RENEW_INTERVAL - loop.time()))
                check_ticket(state, ticket)
                if state.overlay_sent is ticket:
                    break

            requested = token
            issued = await wait_for_ack(state, base, ids, requested, ticket)
            LOG.info('Native MENU selectors armed token=%d after display send', token)
            while True:
                await wait_menu_change(state, max(0, issued + RENEW_INTERVAL - loop.time()))
                check_ticket(state, ticket)
                token = token % 1_000_000 + 1
                requested = token
                issued = await wait_for_ack(state, base, ids, requested, ticket)
        except LeaseWithdrawn as exc:
            LOG.info('Native MENU lease withdrawn: %s (token=%d)', exc, requested)
        except Exception as exc:
            LOG.warning('Native MENU lease failed: %s (token=%d)', exc, requested)
            backoff = True
        finally:
            state.withdraw_overlay()
            if ids is not None and requested:
                try:
                    revoke_started = loop.time()
                    await asyncio.to_thread(write_lease, base, ids, 0)
                    LOG.debug('Native MENU lease revoke token=0 PATCH=%.3fs', loop.time() - revoke_started)
                except Exception as exc:
                    LOG.warning('Native MENU lease revoke failed: %s', exc)
                    backoff = True
            if backoff:
                base = ids = None
        if backoff:
            await asyncio.sleep(RECOVERY_INTERVAL)
