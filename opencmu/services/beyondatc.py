"""Loopback datalink for BeyondATC simulator installations."""
import asyncio
from dataclasses import replace
from http.client import HTTPConnection, HTTPException
import re
from time import monotonic
from urllib.parse import urlencode

from .cpdlc_handoff import FACILITY_ID, valid_facility
from .hoppie import CALL, Link, ProtocolError, TransmissionCancelled, parse_response
from .live_atc import LAUNCH_REPLAY_LIMIT, LiveATC
from .weather.hoppie import parsed_report
from .weather.models import AIRPORT, MAX_TEXT, Report, Result, utcnow

CONNECT = '/acars/system/connect.html'
MAX_REPLY = 262144
METAR_HEADER = re.compile(r'^(?:(?:METAR|SPECI)\s+)?([A-Z]{4})\s+(\d{6}Z)\b')
CONTACT = re.compile(rf'CONTACT ({FACILITY_ID})(?: [A-Z0-9-]+)* \d{{3}}\.\d{{2,3}}\.?')


def http_get(path, query):
    """Use one direct, non-retrying HTTP exchange against the loopback listener."""
    target = path + ('?' + urlencode(query) if query else '')
    connection = HTTPConnection('localhost', 57698, timeout=10)
    try:
        connection.request('GET', target, headers={'Accept': 'text/plain'})
        with connection.getresponse() as response:
            if response.status != 200:
                return response.status, ''
            data = response.read(MAX_REPLY + 1)
            if len(data) > MAX_REPLY:
                raise ProtocolError('BATC RESPONSE TOO LARGE')
            return response.status, data.decode('utf-8-sig')
    except TimeoutError:
        raise ProtocolError('BATC TIMEOUT') from None
    except (OSError, HTTPException):
        raise ProtocolError('BATC UNREACHABLE') from None
    except UnicodeError:
        raise ProtocolError('BATC INVALID ENCODING') from None
    finally:
        connection.close()


class BeyondATCClient:
    def __init__(self, exchange=http_get):
        self.exchange = exchange
        self.lock = asyncio.Lock()

    async def get(self, path, query, guard=None):
        async with self.lock:
            if guard is not None and not guard():
                raise TransmissionCancelled
            return await asyncio.to_thread(self.exchange, path, query)

    async def acars(self, flight, kind, peer, packet, guard):
        query = {'from': flight, 'to': flight if kind == 'poll' else peer, 'type': kind}
        if packet:
            query['packet'] = packet
        status, raw = await self.get(CONNECT, query, guard)
        if status != 200:
            raise ProtocolError('BATC HTTP ERROR')
        if not raw.strip():
            raise ProtocolError('BATC EMPTY RESPONSE')
        if kind == 'cpdlc' and raw.strip() != 'ok':
            raise ProtocolError('BATC SEND UNCONFIRMED')
        return parse_response(raw, kind)

    async def weather(self, product, airport, guard):
        if product not in ('metar', 'atis') or not AIRPORT.fullmatch(airport):
            return Result('MALFORMED')
        try:
            status, text = await self.get(f'/acars/{product}/{airport}', {}, guard)
        except TransmissionCancelled:
            return Result('CANCELLED')
        except ProtocolError as error:
            return Result({'BATC TIMEOUT': 'TIMEOUT', 'BATC UNREACHABLE': 'PROVIDER ERROR'}.get(str(error), 'MALFORMED'))
        if not guard():
            return Result('CANCELLED')
        if status == 404 or (status == 200 and not text.strip()):
            return Result('NO DATA')
        if status != 200:
            return Result('PROVIDER ERROR')
        if len(text) > MAX_TEXT or any(ord(char) < 32 and char not in '\r\n\t' for char in text):
            return Result('MALFORMED')
        now = utcnow()
        if product == 'atis':
            result = parsed_report(text, airport, now)
            if result.status != 'OK':
                return Result(result.status)
            return Result('OK', tuple(replace(report, provider='BEYONDATC', received_at=now)
                                      for report in result.reports))
        match = METAR_HEADER.match(text.lstrip().upper())
        if match is None or match[1] != airport:
            return Result('MALFORMED')
        return Result('OK', (Report('BEYONDATC', airport, 'UNSPECIFIED', text, now,
                                    received_at=now, reported_time=match[2], product='METAR'),))


class BeyondATCLink(Link):
    """Reuse the paced ATC queue and recovery rules without a company inbox."""
    def __init__(self, wake, client):
        super().__init__(wake, atc_only=True)
        self.mode = 'live'
        self.client = client

    async def execute(self, action, args):
        if action != 'connect':
            await super().execute(action, args)
            return
        flight, = args
        if not CALL.fullmatch(flight):
            raise ProtocolError('INVALID CALLSIGN')
        self.connection_epoch = object()
        self.active, self.status = flight, 'CONNECTING'
        self.wake()
        await self.request('ping')
        await self.request('ping', packet=flight)
        await self.request('poll')  # Discard queued traffic before any local dialogue exists.
        self.status = 'LINK READY'
        self.schedule_poll()

    async def request(self, kind, peer='SERVER', packet='', *, guard=None):
        if kind not in ('ping', 'poll', 'cpdlc') or not self.active:
            raise ProtocolError('REQUEST NOT SUPPORTED')
        if kind == 'cpdlc' and (self.cpdlc_handler is None or peer != self.cpdlc_handler.peer or guard is None):
            raise ProtocolError('CPDLC NOT AVAILABLE')
        epoch, flight = self.connection_epoch, self.active
        await asyncio.sleep(max(0, 3 - (self.loop_time() - self.last_request)))

        def current():
            if epoch is not self.connection_epoch or (guard is not None and not guard()):
                return False
            self.last_request = self.loop_time()
            return True

        return await self.client.acars(flight, kind, peer, packet, current)

    @staticmethod
    def loop_time():
        return asyncio.get_running_loop().time()

    def receive(self, records):
        for peer, kind, body in records:
            if kind.lower() == 'cpdlc' and CALL.fullmatch(peer.upper()):
                self.cpdlc_handler.receive(self.active, peer.upper(), body)
        self.cpdlc_handler.advance()


class BeyondATC(LiveATC):
    provider = 'BEYONDATC'
    handoff_entry_phase = 'AWAITING TUNE'
    kusa_service = False
    request_kinds = frozenset(('ALTITUDE', 'ROUTE'))

    def __init__(self, link, *, history_path):
        super().__init__(link, history_path=history_path)
        self.accepted_scopes = set()
        self.restrict_unreferenced = False
        self.first_direct_request = {}

    def _begin_session(self, station, previous_peer, previous_flight):
        super()._begin_session(station, previous_peer, previous_flight)
        self.restrict_unreferenced = (self.flight, station) in self.accepted_scopes

    def _receive_logon_reply(self, packet, notice, kusa):
        received = super()._receive_logon_reply(packet, notice, kusa)
        if received and self.active:
            self.accepted_scopes.add((self.flight, self.peer))
        return received

    def _observe_handoff(self, packet, target):
        if (packet.ra != 'NE' or packet.mrn is not None or self.restrict_unreferenced
                or self.logon_reply_id is None or packet.min <= self.logon_reply_id):
            return 'UNSUPPORTED'
        previous = self.handoff
        status = super()._observe_handoff(packet, target)
        return 'TRANSFER' if self.handoff is not previous else status

    @property
    def can_confirm_handoff_tuned(self):
        return (self.handoff_pending and self.handoff.phase == 'AWAITING TUNE'
                and monotonic() < self.handoff.deadline and self.active and self.online
                and not (self.link.busy or self.inflight or self.uncertain))

    def confirm_handoff_tuned(self):
        if not self.can_confirm_handoff_tuned:
            return False
        self.invalidate_pending()
        self._release_handoff_source(self.handoff)
        self.advance_handoff()
        return True

    def _stop_handoff(self, outcome):
        awaiting_tune = self.handoff.phase == 'AWAITING TUNE'
        super()._stop_handoff(outcome)
        if awaiting_tune:
            self.connection_reset()
        elif self.state == 'END RELAYED':
            self._set_state('REVIEW REQUIRED')  # No source LOGOFF was sent.

    @staticmethod
    def contact_unit(text):
        match = CONTACT.fullmatch(text)
        return match[1] if match and valid_facility(match[1]) else ''

    def response_contact_unit(self, message):
        packet = self.refs.get(message.ident)
        return self.contact_unit(' '.join(self._display_text(packet).upper().split())) if packet else ''

    def can_respond_to(self, message, *, for_send=True):
        return super().can_respond_to(message, for_send=for_send) and (
            not self.handoff_pending or self.response_contact_unit(message) == self.next_authority)

    def supports_response(self, packet):
        if packet.ra != 'WU':
            return False
        if packet.mrn is None and self.restrict_unreferenced:
            return False
        text = ' '.join(self._display_text(packet).upper().split())
        if text.startswith('CONTACT '):
            return bool(self.contact_unit(text)) and (
                packet.mrn is not None or self.logon_reply_id is not None and packet.min > self.logon_reply_id)
        return not text.startswith('MONITOR ') and packet.mrn in self.requests

    def submit_request(self, draft):
        reference = self.next_min
        if not super().submit_request(draft):
            return False
        if draft.elements[0].kind == 'ROUTE' and len(self.first_direct_request) < LAUNCH_REPLAY_LIMIT:
            self.first_direct_request.setdefault((self.flight, self.peer, draft.body), reference)
        return True

    def unreferenced_clearance(self, packet, notice):
        if (packet.ra != 'NE' or self.logon_reply_id is None or packet.min <= self.logon_reply_id
                or not notice.startswith('CLEARED DIRECT TO ')):
            return None
        body = 'REQUEST ' + notice.removeprefix('CLEARED ')
        reference = self.first_direct_request.get((self.flight, self.peer, body))
        request = self.requests.get(reference)
        if request is not None and request.status in ('PENDING', 'STANDBY'):
            return reference
        return None

    def matches_no_reply_clearance(self, packet, request, notice):
        return (packet.ra == 'NE' and request.body.startswith('REQUEST DIRECT TO ')
                and notice == 'CLEARED ' + request.body.removeprefix('REQUEST '))

    def related_message(self, message):
        for other in self.archive + self.messages:
            if other.session == message.session and other.direction != message.direction and (
                    message.request_ref == other.ident or other.request_ref == message.ident):
                return other
        return super().related_message(message)

    def link_action(self, flight):
        if self.link.busy or self.locked:
            return ''
        if self.link.active:
            return 'disconnect'
        if CALL.fullmatch(flight):
            return 'connect'
        return ''
