"""Loopback datalink for BeyondATC simulator installations."""
import asyncio
from dataclasses import replace
from http.client import HTTPConnection, HTTPException
import re
from time import monotonic
from urllib.parse import urlencode

from .cpdlc_handoff import FACILITY_ID, valid_facility
from .cpdlc_codec import CodecError, decode
from .departure_clearance import DepartureDialogue, DepartureRequest, FSM, clearance_destination
from .hoppie import CALL, Link, ProtocolError, TransmissionCancelled, groups, parse_response
from .live_atc import LAUNCH_REPLAY_LIMIT, LiveATC
from .weather.hoppie import parsed_report
from .weather.models import AIRPORT, MAX_TEXT, Report, Result, utcnow

CONNECT = '/system/connect.html'
MAX_REPLY = 262144
METAR_HEADER = re.compile(r'^(?:(?:METAR|SPECI)\s+)?([A-Z]{4})\s+(\d{6}Z)\b')
CONTACT = re.compile(rf'CONTACT ({FACILITY_ID})(?: [A-Z0-9-]+)* \d{{3}}\.\d{{2,3}}\.?')
ALTITUDE = re.compile(r'(?:CLIMB|DESCEND) TO AND MAINTAIN FL[0-9]{3}')
CLEARANCE_WAIT = 60
VOICE_WAIT = 120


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
        query = {'from': flight, 'to': peer, 'type': kind}
        if packet:
            query['packet'] = packet.lower()
        status, raw = await self.get(CONNECT, query, guard)
        if status != 200:
            raise ProtocolError('BATC HTTP ERROR')
        if not raw.strip():
            raise ProtocolError('BATC EMPTY RESPONSE')
        if kind in ('cpdlc', 'telex') and raw.strip().lower() != 'ok':
            raise ProtocolError('BATC SEND UNCONFIRMED')
        parsed = parse_response(raw, kind)
        if kind == 'ping' and packet:
            return [item.upper() for item in groups(raw.strip()[2:])] == [packet.upper()]
        return parsed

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
        if status == 204 or (status == 200 and not text.strip()):
            return Result('NO DATA')
        if status == 404:
            return Result('AIRPORT UNAVAILABLE')
        if status == 400:
            return Result('INVALID AIRPORT')
        if status != 200:
            return Result('PROVIDER ERROR')
        if len(text) > MAX_TEXT or any(ord(char) < 32 and char not in '\r\n\t' for char in text):
            return Result('MALFORMED')
        now = utcnow()
        if product == 'atis':
            result = parsed_report(text, airport, now)
            if result.status != 'OK':
                return Result(result.status)
            return Result('OK', tuple(replace(report, provider='BEYONDATC', received_at=now, kind='COMBINED')
                                      for report in result.reports))
        match = METAR_HEADER.match(text.lstrip().upper())
        if match is None or match[1] != airport:
            return Result('MALFORMED')
        return Result('OK', (Report('BEYONDATC', airport, 'UNSPECIFIED', text, now,
                                    received_at=now, reported_time=match[2], product='METAR'),))


class BeyondATCLink(Link):
    """Reuse the paced ATC queue and recovery rules without a company inbox."""
    def __init__(self, wake, client, *, poll_seconds=5):
        super().__init__(wake, atc_only=True)
        self.mode = 'live'
        self.client = client
        self.poll_seconds = poll_seconds if type(poll_seconds) is int and 3 <= poll_seconds <= 60 else 5

    def schedule_poll(self):
        self.next_poll = monotonic() + min(120, self.poll_seconds * 2 ** self.poll_failures)

    async def execute(self, action, args):
        if action == 'pdc':
            peer, packet, done, guard = args
            try:
                await self.request('telex', peer, packet, guard=guard)
            except TransmissionCancelled:
                done(None)
            except ProtocolError as error:
                self.error = str(error)
                done(False)
            else:
                done(True)
            return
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
        await self.request('poll')  # Discard queued traffic before any local dialogue exists.
        self.status = 'LINK READY'
        self.schedule_poll()

    async def request(self, kind, peer='SERVER', packet='', *, guard=None):
        if kind not in ('ping', 'poll', 'cpdlc', 'telex') or not self.active:
            raise ProtocolError('REQUEST NOT SUPPORTED')
        handler = self.cpdlc_handler
        if kind in ('cpdlc', 'telex') and (handler is None or not handler.send_peer(peer) or guard is None):
            raise ProtocolError('CPDLC NOT AVAILABLE')
        if kind == 'poll' and handler:
            peer = handler.poll_station
        if kind == 'telex' or kind == 'cpdlc' and decode(packet).body == 'REQUEST LOGON':
            try:
                available = await self.request('ping', packet=peer, guard=guard)
            except ProtocolError as error:
                self.error = str(error)
                raise TransmissionCancelled from None
            if not available:
                self.error = 'STATION UNAVAILABLE'
                raise TransmissionCancelled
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

    def submit_cpdlc(self, peer, packet, done, guard=None):
        if not self.cpdlc_handler.send_peer(peer) or guard is None:
            return 'CPDLC NOT AVAILABLE'
        return self.submit('cpdlc', peer, packet, done, guard)


class BeyondATC(LiveATC):
    provider = 'BEYONDATC'
    handoff_entry_phase = 'AWAITING TUNE'
    kusa_service = False
    logoff_attribute = 'NE'
    service_end_state = 'PEER CLOSED'
    request_kinds = frozenset(('ALTITUDE', 'ROUTE'))

    def __init__(self, link, *, history_path):
        super().__init__(link, history_path=history_path)
        self.accepted_scopes = set()
        self.restrict_unreferenced = False
        self.first_direct_request = {}
        self.flight_fields = lambda: {}
        self.pdc = None
        self.clearance_seen = {}
        self.instruction_deadlines = {}

    @property
    def poll_station(self):
        return self.peer if self.locked and self.peer else self.flight_fields().get('origin') or 'SERVER'

    def send_peer(self, peer):
        return peer == self.peer or self.pdc is not None and self.pdc.pending and peer == self.pdc.peer

    @property
    def can_end(self):
        return super().can_end and not (self.pdc and self.pdc.message and self.pdc.pending)

    @property
    def request_available(self):
        return super().request_available and not (self.pdc and self.pdc.message and self.pdc.pending)

    def valid_station(self, value):
        return super().valid_station(value) and value not in (
            self.flight_fields().get(key) for key in ('origin', 'destination', 'alternate'))

    def accepts_service_end(self, packet):
        return packet.ra == 'NE' and (
            packet.mrn == self.logon_id or packet.mrn is None and not self.restrict_unreferenced
            and self.logon_reply_id is not None and packet.min > self.logon_reply_id)

    def response_choices(self, message):
        if self.pdc and message is self.pdc.message:
            return ('WILCO', 'UNABLE') if self.pdc.status == 'REVIEW CLEARANCE' else ()
        return tuple(choice for choice in super().response_choices(message) if choice != 'STANDBY')

    def wire_response(self, response):
        return response

    def _begin_session(self, station, previous_peer, previous_flight):
        if self.pdc and self.pdc.pending:
            self.finish_clearance('REVERT TO VOICE')
        super()._begin_session(station, previous_peer, previous_flight)
        self.restrict_unreferenced = (self.flight, station) in self.accepted_scopes
        self.instruction_deadlines.clear()

    def _receive_logon_reply(self, packet, notice, kusa):
        received = super()._receive_logon_reply(packet, notice, kusa)
        if received and self.active:
            self.accepted_scopes.add((self.flight, self.peer))
            fields = self.flight_fields()
            if self.peer == 'KUSA' and fields.get('origin') and fields.get('destination'):
                request = DepartureRequest(self.flight, fields['origin'], fields['destination'])
                self.pdc = DepartureDialogue(request, True, self.link.connection_epoch, self.session_id,
                                             'WAIT CLEARANCE', monotonic() + CLEARANCE_WAIT)
        return received

    @property
    def worker_deadline(self):
        deadlines = list(self.instruction_deadlines.values())
        if super().worker_deadline is not None:
            deadlines.append(super().worker_deadline)
        if self.pdc and self.pdc.deadline is not None:
            deadlines.append(self.pdc.deadline)
        return min(deadlines, default=None)

    def advance(self):
        super().advance()
        now = monotonic()
        if self.pdc and self.pdc.deadline is not None and now >= self.pdc.deadline:
            if self.pdc.automatic and self.pdc.message is None:
                self.pdc = None  # Ordinary KUSA enroute logon.
            else:
                self.finish_clearance('REVERT TO VOICE')
        for min_id, deadline in list(self.instruction_deadlines.items()):
            message = self.dialogues.get(min_id)
            actionable = message is not None and message.status in ('OPEN', 'REVIEWED', 'QUEUED')
            if now >= deadline or not actionable:
                del self.instruction_deadlines[min_id]
                if actionable:
                    message.status = 'STALE'
                    packet = self.refs.get(message.ident)
                    request = self.requests.get(packet.mrn) if packet else None
                    if request and request.status == 'REPLY OPEN':
                        request.status = 'STALE'
                    self.error = 'ATC REPLY EXPIRED'
                    self.log_changed()
                    self.link.wake()

    def connection_reset(self):
        super().connection_reset()
        if self.pdc and self.pdc.pending:
            self.finish_clearance('REVERT TO VOICE')

    def can_start_pdc(self, request):
        return (bool(request.packet) and self.link_online and request.flight == self.link.active
                and not (self.locked or self.link.busy or self.inflight)
                and (not self.pdc or not self.pdc.pending)
                and not (self.pdc and self.pdc.epoch is self.link.connection_epoch
                         and self.pdc.status in ('DELIVERY UNKNOWN', 'REVERT TO VOICE', 'CONFLICT / USE VOICE')))

    def start_pdc(self, request):
        if not self.can_start_pdc(request):
            return False

        def current():
            return self.clearance_current(dialogue) and dialogue.status == 'PDC SENDING'

        def done(ok):
            self.record('TX', request.packet, status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        response_required=False, unread=False)
            if ok:
                dialogue.status = 'WAIT CLEARANCE'
                dialogue.deadline = monotonic() + CLEARANCE_WAIT
            else:
                self.finish_clearance((self.link.error or 'PDC NOT SENT') if ok is None else 'DELIVERY UNKNOWN')

        if self.link.submit('pdc', request.origin, request.packet, done, current):
            return False
        previous_flight = self.flight
        self.flight = request.flight
        self._begin_session(request.origin, self.peer, previous_flight)
        self._set_state('PDC')
        self.pdc = dialogue = DepartureDialogue(request, False, self.link.connection_epoch, self.session_id, 'PDC SENDING')
        return True

    def clearance_current(self, dialogue):
        fields = self.flight_fields()
        request = dialogue.request
        return (self.pdc is dialogue and self.online and dialogue.epoch is self.link.connection_epoch
                and dialogue.session == self.session_id and request.flight == self.link.active
                and (not dialogue.automatic or self.active and self.peer == 'KUSA')
                and fields.get('origin', request.origin) == request.origin
                and fields.get('destination', request.destination) == request.destination)

    def finish_clearance(self, status):
        self.pdc.status, self.pdc.deadline = status, None
        message = self.pdc.message
        if message and message.status in ('OPEN', 'REVIEWED', 'QUEUED'):
            message.status = 'STALE'
        if not self.pdc.automatic and self.state == 'PDC':
            self._set_state('OFF')
        self.log_changed()
        self.link.wake()

    def clearance_to_voice(self):
        if self.pdc and self.pdc.pending and not (self.link.busy or self.inflight):
            self.finish_clearance('REVERT TO VOICE')

    def receive(self, owner, peer, raw):
        if self.receive_clearance(owner, peer, raw):
            return True
        fields = raw.split('/', 5)
        if len(fields) == 6 and fields[5].lstrip().upper().startswith(
                ('CLRD TO ', 'CLR TO ', 'PRE DEPARTURE CLEARANCE ', 'FSM ')):
            return False  # Departure traffic cannot settle an enroute request.
        received = super().receive(owner, peer, raw)
        min_id = self.last_uplink_min
        message = self.dialogues.get(min_id)
        if received and message is not None and message.status == 'OPEN':
            self.instruction_deadlines.setdefault(min_id, monotonic() + VOICE_WAIT)
        return received

    def receive_clearance(self, owner, peer, raw):
        dialogue = self.pdc
        if (not dialogue or not dialogue.pending or owner != self.flight
                or peer not in (dialogue.request.origin, 'KUSA' if dialogue.automatic else dialogue.request.origin)
                or not self.clearance_current(dialogue)):
            return False
        try:
            packet = decode(raw)
        except CodecError:
            return False
        if not packet.min or len(self.clearance_seen) >= LAUNCH_REPLAY_LIMIT:
            return False
        key = owner, peer, packet.min
        if key in self.clearance_seen:
            if (self.clearance_seen[key] != packet and dialogue.peer == peer
                    and dialogue.packet is not None and packet.min == dialogue.packet.min):
                self.finish_clearance('CONFLICT / USE VOICE')
            return True
        text = ' '.join(self._display_text(packet).upper().split()).rstrip('.')
        request = dialogue.request
        fsm = FSM.fullmatch(text)
        if fsm and fsm[1] == request.origin and fsm[2] == request.flight:
            text = fsm[3]
        elif fsm:
            return False
        if (dialogue.status == 'WAIT CLEARANCE' and packet.ra == 'WU'
                and clearance_destination(text, dialogue.automatic) == request.destination
                and (peer != self.peer or not dialogue.automatic or packet.min > self.logon_reply_id)):
            dialogue.packet, dialogue.peer = packet, peer
            dialogue.message = self.record('RX', self._display_text(packet), packet=packet)
            dialogue.status = 'REVIEW CLEARANCE'
            dialogue.deadline = monotonic() + VOICE_WAIT
        elif (dialogue.status == 'WAIT CLEARANCE' and packet.ra == 'NE' and fsm
                and text.startswith('RCD REJECTED - ')):
            self.record('RX', self._display_text(packet), status='REJECTED', response_required=False, packet=packet)
            self.finish_clearance('REJECTED / USE VOICE')
        elif (dialogue.status in ('WAIT CONFIRM', 'WAIT VOICE') and peer == dialogue.peer and packet.ra == 'NE'
                and packet.mrn in (dialogue.acknowledgement, dialogue.packet.min)
                and (text == 'REVERT TO VOICE' or dialogue.status == 'WAIT CONFIRM'
                     and fsm and text == 'CDA RECEIVED CLEARANCE CONFIRMED')):
            status = 'CONFIRMED' if text.startswith('CDA ') else 'VOICE ADVISED'
            self.record('RX', self._display_text(packet), status=status, response_required=False, packet=packet)
            self.finish_clearance(status)
        else:
            return False
        self.clearance_seen[key] = packet
        self.link.wake()
        return True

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

    def response_peer(self, message):
        return self.pdc.peer if self.pdc and message is self.pdc.message else self.peer

    def response_time_valid(self, msg):
        packet = self.refs.get(msg.ident)
        deadline = self.instruction_deadlines.get(packet.min) if packet else None
        return deadline is not None and monotonic() < deadline

    def can_respond_to(self, message, *, for_send=True):
        if self.pdc and message is not None and message is self.pdc.message:
            return (self.pdc.status == 'REVIEW CLEARANCE' and self.clearance_current(self.pdc)
                    and self.pdc.deadline > monotonic() and message.status == 'REVIEWED'
                    and not (self.inflight or self.uncertain or self.handoff_pending or for_send and self.link.busy))
        return super().can_respond_to(message, for_send=for_send) and (
            not self.handoff_pending or self.response_contact_unit(message) == self.next_authority)

    def respond(self, msg, response):
        dialogue = self.pdc
        if not dialogue or msg is not dialogue.message:
            return super().respond(msg, response)
        if not self.can_respond_to(msg) or msg.unread or response not in self.response_choices(msg):
            return False

        def permitted():
            return (self.clearance_current(dialogue) and dialogue.status == 'ACK SENDING'
                    and dialogue.deadline > monotonic())

        def complete(ok, packet):
            status = 'RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN'
            self.record('TX', response, status=status, packet=packet, response_required=False,
                        unread=False, request_ref=msg.ident)
            if ok:
                msg.status = status
                dialogue.acknowledgement = packet.min
                dialogue.status = 'WAIT CONFIRM' if response == 'WILCO' else 'WAIT VOICE'
                dialogue.deadline = monotonic() + CLEARANCE_WAIT
            else:
                self.finish_clearance('DELIVERY UNKNOWN' if ok is False else 'REVERT TO VOICE')

        if not self._send('N', response, dialogue.packet.min, complete, recipient=dialogue.peer, guard=permitted):
            return False
        dialogue.status = 'ACK SENDING'
        msg.status = 'QUEUED'
        return True

    def supports_response(self, packet):
        if packet.mrn is None and self.restrict_unreferenced:
            return False
        text = ' '.join(self._display_text(packet).upper().split())
        if text.startswith('CONTACT '):
            return packet.ra == 'WU' and bool(self.contact_unit(text)) and (
                packet.mrn is not None or self.logon_reply_id is not None and packet.min > self.logon_reply_id)
        if packet.mrn is None:
            return (packet.ra == 'WU' and self.logon_reply_id is not None
                    and packet.min > self.logon_reply_id and ALTITUDE.fullmatch(text) is not None)
        return packet.ra in ('WU', 'R', 'AN') and not text.startswith('MONITOR ') and packet.mrn in self.requests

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
