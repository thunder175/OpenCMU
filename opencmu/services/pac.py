"""Read-only PAC booking and printer adapter, using the desktop ACARS contract."""
import asyncio
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

from ..core.configuration import trusted_https_context
from .simbrief import FlightPlan
from .va_reporting import Booking, BookingIdentity

HELLO = '/api/acars/app/hello'
TOKEN = '/api/auth/token'
REVOKE = '/api/auth/token/revoke'
MAX_RESPONSE = 4 * 1024 * 1024
REFRESH_SECONDS = 30


def loopback(host):
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host == 'localhost'


def server_origin(value):
    if not isinstance(value, str) or len(value) > 300 or re.search(r'[\s\\]', value):
        raise ValueError('CHECK PAC SERVER URL')
    try:
        parsed = urllib.parse.urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ValueError('CHECK PAC SERVER URL') from None
    if (not host or parsed.username is not None or parsed.password is not None
            or parsed.path not in ('', '/') or '?' in value or '#' in value
            or (parsed.scheme != 'https' and not (parsed.scheme == 'http' and loopback(host)))):
        raise ValueError('USE A PAC HTTPS ORIGIN')
    authority = f'[{host}]' if ':' in host else host
    if port is not None and port != (443 if parsed.scheme == 'https' else 80):
        authority += f':{port}'
    return f'{parsed.scheme}://{authority}'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class PACClient:
    def __init__(self, server, root: Path):
        self.server = server_origin(server)
        self.root = root

    def request(self, path, *, token='', body=None):
        handlers = [NoRedirect()]
        if self.server.startswith('https:'):
            handlers.append(urllib.request.HTTPSHandler(context=trusted_https_context(self.root)))
        if loopback(urllib.parse.urlsplit(self.server).hostname):
            handlers.append(urllib.request.ProxyHandler({}))
        opener = urllib.request.build_opener(*handlers)
        headers = {'Accept': 'application/json', 'User-Agent': 'OpenCMU'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        if body is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(self.server + path, headers=headers,
                                         data=json.dumps(body).encode() if body is not None else None)
        with opener.open(request, timeout=6) as response:
            raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError('PAC RESPONSE TOO LARGE')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('INVALID PAC RESPONSE')
        return result


def obj(value):
    return value if isinstance(value, dict) else {}


def text(value, limit=80):
    if isinstance(value, str):
        return ''.join(ch if ch.isprintable() else ' ' for ch in value[:limit]).strip()
    if type(value) is int:
        return str(value)[:limit]
    return ''


def airport(value):
    code = obj(value).get('icao')
    return code if isinstance(code, str) and re.fullmatch('[A-Z]{4}', code) else ''


def identifier(value):
    if value is None:
        return ''
    if type(value) is int:
        return str(value)
    if isinstance(value, str) and value.isascii() and (not value or value.isprintable()):
        return value
    raise ValueError('INVALID PAC IDENTITY')


def pac_plan(raw, origin, destination):
    source_callsign = text(raw.get('callsign'), 32).upper()
    if (airport(raw.get('origin')) != origin or airport(raw.get('destination')) != destination
            or not re.fullmatch('[A-Z0-9]{2,8}', source_callsign)):
        return None
    fields = {
        'flight': source_callsign, 'origin': origin, 'destination': destination,
        'alternate': airport(raw.get('alternate')), 'route': text(raw.get('route'), 4096),
        'aircraft': text(raw.get('aircraft_icao')), 'registration': text(raw.get('registration')),
        'units': 'LBS',
    }
    for field, wire in (('block_fuel', 'block_fuel_lbs'), ('trip_fuel', 'trip_fuel_lbs'),
                        ('reserve_fuel', 'reserve_fuel_lbs'), ('payload', 'payload_lbs'),
                        ('zfw', 'zfw_lbs'), ('tow', 'tow_lbs'), ('lw', 'ldw_lbs')):
        # PAC's normalized OFP uses zero for missing quantities.
        value = raw.get(wire)
        if type(value) is int and 0 < value < 10_000_000:
            fields[field] = str(value)
    ete = raw.get('est_enroute_min')
    if type(ete) is int and 0 < ete < 10_000:
        fields['ete'] = str(ete * 60)
    return FlightPlan(fields)


def parse_hello(server, pilot, data):
    if data.get('airline') != 'Pagani Air Cargo' or obj(data.get('pilot')).get('id') != pilot:
        raise ValueError('PAC PILOT MISMATCH')
    if data.get('booking') is None:
        return None, (), ()
    raw = obj(data['booking'])
    mission, dispatch = obj(raw.get('mission')), obj(raw.get('dispatch'))
    origin, destination = airport(mission.get('origin')), airport(mission.get('destination'))
    number = text(raw.get('flight_number'))
    if not all((origin, destination, number)):
        raise ValueError('INVALID PAC BOOKING')
    rows = dispatch.get('shipments') or []
    if not isinstance(rows, list) or len(rows) > 128:
        raise ValueError('INVALID PAC MANIFEST')
    manifest = tuple(sorted({identifier(obj(item).get('shipment_id') or obj(item).get('awb'))
                             for item in rows} - {''}))
    identity = BookingIdentity(
        'pac', server, pilot, raw.get('requested_at'),
        identifier(raw.get('airframe') or raw.get('partner_reg')), identifier(raw.get('asset_id')),
        identifier(raw.get('sector_id') or mission.get('sector_id') or obj(mission.get('soc')).get('id')),
        identifier(dispatch.get('release_no')), manifest,
    )
    preference = raw.get('communications_override')
    if preference not in ('native', 'hoppie'):
        preference = 'hoppie' if raw.get('communications_transport') == 'hoppie' else 'native'
    booking = Booking(identity, number, origin, destination, text(raw.get('aircraft')),
                      pac_plan(obj(raw.get('ofp')), origin, destination),
                      text(dispatch.get('cargo') or mission.get('cargo'), 240),
                      text(obj(dispatch.get('weights')).get('payload_lbs')), preference)
    uplinks = raw.get('uplinks')
    notams = data.get('notams')
    return booking, uplinks[-40:] if isinstance(uplinks, list) else (), (
        tuple(text(title, 100) for title in notams[:3]) if isinstance(notams, list) else ()
    )


class PAC:
    filing_block = 'PAC FILING UNAVAILABLE'

    def __init__(self, client, wake):
        self.client, self.wake = client, wake
        self.task = None
        self.booking = None
        self.notams = ()
        self.status = 'PAC DISCONNECTED'
        self.pilot = ''
        self._messages = {}
        self._refresh = asyncio.Event()
        self._disconnect = False

    @property
    def busy(self):
        return self.task is not None and not self.task.done()

    def connect(self, pilot, password='', *, token=''):
        if self.busy:
            return 'PAC SESSION ACTIVE'
        if not isinstance(pilot, str):
            return 'CHECK PAC CREDENTIALS'
        pilot = pilot.strip().upper()
        if (not re.fullmatch('[A-Z0-9_-]{1,24}', pilot) or not (password or token)
                or (token and not re.fullmatch(r'pac_[A-Za-z0-9_-]{1,128}', token))):
            return 'CHECK PAC CREDENTIALS'
        self._disconnect = False
        self._refresh.clear()
        self.pilot = pilot
        self.status = 'PAC CONNECTING'
        self.task = asyncio.get_event_loop().create_task(self.synchronize(pilot, password, token))
        self.wake()
        return ''

    def disconnect(self):
        if self.busy:
            self._disconnect = True
            self.booking, self.notams = None, ()
            self.status = 'PAC DISCONNECTING'
            self.wake()
            self._refresh.set()

    async def close(self):
        self.disconnect()
        if self.task:
            await self.task

    def messages(self, identity):
        if self.booking and self.booking.identity == identity and self.booking.preference == 'native':
            return list(self._messages.values())
        return []

    def receive(self, booking, uplinks, notams):
        previous = self._messages
        self._messages = {}
        for raw in uplinks:
            entry = obj(raw)
            key, stamp = entry.get('id'), entry.get('at')
            if (not isinstance(key, str) or not re.fullmatch('[A-Za-z0-9_-]{1,96}', key)
                    or type(stamp) not in (int, float) or not 0 < stamp < 4102444800
                    or not isinstance(entry.get('text'), str)):
                continue
            scoped = (booking.identity, key)
            self._messages[scoped] = previous.get(scoped) or {
                'va_booking': booking.identity, 'event_id': key, 'direction': 'RX',
                'owner': booking.flight_number, 'kind': text(entry.get('kind'), 12).upper(),
                'peer': text(entry.get('from'), 15) or 'PAC', 'provenance': 'PAC NATIVE',
                'body': '\n'.join((text(entry.get('title'), 100), entry['text'][:4096])).strip(),
                'utc': datetime.fromtimestamp(stamp, timezone.utc).strftime('%H%MZ'),
                'unread': True, 'reviewed': False,
            }
        self.booking, self.notams = booking, notams
        self.status = 'PAC BOOKING READY' if booking else 'PAC NO BOOKING'

    async def synchronize(self, pilot, password, token):
        managed = not token
        delay = REFRESH_SECONDS
        status = 'PAC DISCONNECTED'
        try:
            if managed:
                try:
                    auth = await asyncio.to_thread(self.client.request, TOKEN, body={
                        'pilot_id': pilot, 'password': password, 'label': 'OpenCMU',
                    })
                finally:
                    password = ''
                token = auth.get('token', '')
                if (not isinstance(token, str) or not re.fullmatch(r'pac_[A-Za-z0-9_-]{1,128}', token)
                        or obj(auth.get('pilot')).get('id') != pilot):
                    raise ValueError('Invalid token response')
            while not self._disconnect:
                try:
                    data = await asyncio.to_thread(self.client.request, HELLO, token=token)
                    if self._disconnect:
                        break
                    self.receive(*parse_hello(self.client.server, pilot, data))
                    delay = REFRESH_SECONDS
                except (OSError, ValueError) as error:
                    if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403):
                        status = 'PAC AUTH FAILED'
                        break
                    self.booking, self.notams = None, ()
                    self.status = 'PAC SYNC UNAVAILABLE'
                    delay = min(300, delay * 2)
                self.wake()
                try:
                    await asyncio.wait_for(self._refresh.wait(), delay)
                except TimeoutError:
                    pass
                self._refresh.clear()
        except (OSError, ValueError) as error:
            status = ('PAC AUTH FAILED' if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403)
                      else 'PAC SIGN-IN FAILED')
        finally:
            if managed and isinstance(token, str) and re.fullmatch(r'pac_[A-Za-z0-9_-]{1,128}', token):
                try:
                    await asyncio.to_thread(self.client.request, REVOKE, token=token, body={})
                except (OSError, ValueError):
                    status = 'PAC REVOCATION UNKNOWN'
            self.booking, self.notams = None, ()
            self._messages.clear()
            self.status = status
            self.wake()
