"""Opt-in Hoppie CPDLC for flight simulation and offline protocol fixtures.
For flight simulation only. Facility transfers use explicit simulation protocol messages.
"""
import asyncio
from dataclasses import dataclass, replace
from hashlib import sha256

from .atc_interface import RequestCapabilities
from .atc_log import ATCLog
from .cpdlc_codec import Packet, encode, decode, CodecError, MAX_MESSAGE_ID, NO_RESPONSE, RESPONSES, response_wire_text
from .cpdlc_history import MAX_ROWS, LiveHistory
from .hoppie import CALL
from .cpdlc_handoff import HANDOFF_TIMEOUT, Handoff, handoff_destination, valid_facility
from .structured_atc import LIVE_REQUEST_KINDS, REQUEST_ELEMENTS, DraftElement, RequestDraft
import re
from time import monotonic

VALIDATION_PEER = re.compile(r'OCMUT[A-Z0-9]{1,3}')
VALIDATION_PENDING = frozenset(('OPEN', 'REVIEWED', 'STANDBY'))
ACTIONABLE_STATES = VALIDATION_PENDING | {'QUEUED'}
REQUEST_PENDING = frozenset(('PENDING', 'STANDBY', 'REPLY OPEN'))
REVIEWED_HISTORY = 512
PRUNE_INTERVAL = 64
SESSION_REPLAY_LIMIT = 16_384
LAUNCH_REPLAY_LIMIT = 65_536


@dataclass(frozen=True, slots=True)
class SeenUplink:
    fingerprint: bytes
    mrn: int | None
    handoff: bool
    inferred_reference: int | None = None


def packet_fingerprint(packet):
    # Include the canonical decoded fields, even for unknown response attributes.
    # An exact duplicate with leading zeros in its wire IDs stays a duplicate.
    content = f'{packet.min}/{packet.mrn}/{packet.ra}/{packet.body}'
    return sha256(content.encode('utf-8', errors='surrogatepass')).digest()


def replay_identity(owner, peer, fingerprint):
    scope = f'{owner}/{peer}/'.encode('ascii')
    return sha256(scope + fingerprint).digest()
LOGON_DENIALS = frozenset((
    'LOGON REJECTED', 'LOGON FAILED', 'UNABLE', 'UNABLE LOGON, REVERT TO VOICE',
    'FLIGHT PLAN NOT HELD',
))
MANUAL_LOGON_TIMEOUT = 360
KUSA_OUTSIDE_COVERAGE = 'OUTSIDE OF KUSA COVERAGE'
KUSA_AVAILABLE = frozenset(('ATC COMMS ESTABLISHED', 'ATC COMMS ESTABLISHED. CPDLC SERVICES AVAILABLE'))
KUSA_REQUEST_DENIED = 'UNABLE. CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'
KUSA_UNAVAILABLE = frozenset(('ATC COMMS TERMINATED', KUSA_REQUEST_DENIED))
KUSA_FINAL_DENIALS = frozenset(('UNABLE. REVERT TO VOICE', KUSA_REQUEST_DENIED))
PROXY_VOICE_DENIAL = 'UNABLE CPDLC NOT IN USE. VOICE ONLY'
UNAVAILABLE_NOTICES = frozenset({
    'CPDLC NOT IN USE',
    'CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION',
    'CPDLC IS NOT IN USE',
    'CPDLC SERVICE UNAVAILABLE',
    'CPDLC TEMPORARILY UNAVAILABLE. REVERT TO VOICE',
    'CPDLC NOT IN USE. VOICE ONLY UNTIL NOTIFIED',
    PROXY_VOICE_DENIAL,
})


class LiveATC(ATCLog):
    network_atc = True
    require_review = True
    provider = 'HOPPIE'
    automatic_handoff = True
    handoff_entry_phase = 'DRAINING'
    kusa_service = True
    logoff_attribute = 'N'
    service_end_state = 'REVIEW REQUIRED'

    def __init__(self, link, *, validation_peers=(), history_path=None):
        super().__init__()
        self.live_sim = not validation_peers
        self.capabilities = RequestCapabilities(live_transmission=self.live_sim,
                                                protocol_dialogue=bool(validation_peers))
        if self.live_sim and link.mode != 'live':
            raise ValueError('Live Simulation requires a live link')
        self.handoff = None
        self.requests = {}  # Local wire MIN to current outbound request
        self.request_answers = {}  # Local wire MIN to the first recognized final uplink
        self.logon_reply_id = None
        self.manual_logon_deadline = None
        self.validation_peers = frozenset(validation_peers)
        self.response_validation = bool(self.validation_peers)
        if not all(VALIDATION_PEER.fullmatch(value) for value in self.validation_peers):
            raise ValueError('Response validation requires an OCMUT fixture peer')
        self.link = link
        self.peer = ''
        self.dialogues = {}  # Current peer MIN to local inbound message
        self.session_stations = {}
        self.prior_unreferenced = set()
        self._unreferenced_count = 0
        self._log_changes = 0
        self.connection_generation = 0
        self.state='OFF'; self.error=''; self.uncertain=False
        self.service_availability = 'UNKNOWN'
        self.refs={}; self.seen={}; self.next_min=1; self.logon_id=None
        self.duplicates=0; self.rejected=0; self.inflight=False
        self.history = LiveHistory(history_path) if self.live_sim and history_path is not None else None
        self.wire_history = {}
        self.history_save = None
        self.history_dirty = False
        if self.history:
            for message, station, wire in self.history.read():
                self.archive.append(message)
                self.session_stations[message.session] = station
                if wire:
                    self.wire_history[message.ident] = wire
            self.session_id = max(message.session for message in self.archive) + 1 if self.archive else 0
            self.next_id = max((message.ident for message in self.archive), default=0) + 1
        link.cpdlc_handler=self

    def _journal_state(self, event, previous, outcome):
        self.link.journal_event('cpdlc', event, session=self.session_id, flight=self.flight,
                                facility=self.peer, previous=previous, outcome=outcome)

    def _set_state(self, state):
        previous = self.state
        self.state = state
        if previous != state:
            self._journal_state('session_state', previous, state)
            self.save()

    def _set_service(self, state):
        previous = self.service_availability
        self.service_availability = state
        if previous != state:
            self._journal_state('service_state', previous, state)

    def _handoff_event(self, transfer):
        self.link.journal_event('cpdlc', 'handoff', session=self.session_id, flight=self.flight,
                                facility=transfer.source, target=transfer.target,
                                outcome=transfer.outcome or transfer.phase)

    def _reject(self, peer, reason, packet=None):
        self.link.journal_event('cpdlc', 'packet_rejected', throttle=True, session=self.session_id,
                                flight=self.flight, facility=peer, error=reason, direction='RX',
                                min=packet.min if packet else None, mrn=packet.mrn if packet else None)
        return False

    @property
    def storage_error(self):
        return bool(self.history and self.history.error)

    def history_snapshot(self):
        messages = self.messages[-MAX_ROWS:]
        remaining = MAX_ROWS - len(messages)
        if remaining:
            messages = self.archive[-remaining:] + messages
        return tuple((replace(message), self.session_stations.get(message.session, ''),
                      self.wire_history.get(message.ident)) for message in messages)

    def save(self):
        if not self.history or self.history.blocked:
            return
        self.history_dirty = True
        if self.history_save is not None and not self.history_save.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self.history_dirty = False
            self.history.write(self.history_snapshot())
            return
        self.history_save = loop.create_task(self.write_history())

    async def write_history(self):
        while self.history_dirty:
            self.history_dirty = False
            status = self.history.error
            await asyncio.to_thread(self.history.write, self.history_snapshot())
            if status != self.history.error:
                self.link.wake()

    async def flush_history(self):
        if self.history_save is not None:
            await asyncio.shield(self.history_save)

    def related_message(self, message):
        packet = self.wire_history.get(message.ident)
        if packet is None:
            return None
        for other in self.archive + self.messages:
            if other.session != message.session or other.direction == message.direction:
                continue
            wire = self.wire_history.get(other.ident)
            if wire is not None and (packet[1] == wire[0] or wire[1] == packet[0]):
                return other
        return None

    def _journal_message(self, message, packet=None, *, review=False):
        if packet is not None and self.live_sim:
            self.wire_history[message.ident] = (packet.min, packet.mrn, packet.ra, packet.body)
            self.save()
        if self.link.journal is None:
            return
        fields = {}
        if packet is not None:
            fields.update(min=packet.min, mrn=packet.mrn, body=packet.body)
        self.link.journal_event('cpdlc', 'message_reviewed' if review else 'message',
                                session=message.session, flight=message.flight,
                                facility=self.session_stations.get(message.session, self.peer),
                                direction=message.direction, message_id=message.ident,
                                outcome=message.status, **fields)

    def record(self, direction, body, *, packet=None, **fields):
        message = super().record(direction, body, **fields)
        if packet is not None:
            self._journal_message(message, packet)
        return message

    @classmethod
    def from_config(cls, link, config=None, *, history_path=None):
        """Compose an explicitly enabled live simulation profile."""
        if cls.config_enabled(link, config):
            return cls(link, history_path=history_path)
        return None

    @staticmethod
    def config_enabled(link, config=None):
        if config is None:
            config = link.config.get('experimental_atc', {})
        if not isinstance(config, dict):
            raise ValueError('experimental_atc must be an object')
        profile = config.get('profile', 'local')
        if profile == 'local':
            return False
        if link.mode != 'live':
            raise ValueError('Live Simulation requires live ACARS mode')
        if profile == 'live-sim' and not {'peer', 'peers', 'peer_consent'}.intersection(config):
            return True
        raise ValueError('Select live-sim for authorized CPDLC or local for local ATC')

    @classmethod
    def validation_fixture(cls, link, config):
        peers = config.get('peers')
        if ('peer' in config or config.get('peer_consent') is not True or not isinstance(peers, list)
                or not peers or not all(isinstance(peer, str) and VALIDATION_PEER.fullmatch(peer) for peer in peers)):
            raise ValueError('Response validation requires peer_consent and an OCMUT test peer allowlist')
        return cls(link, validation_peers=peers)

    def valid_station(self, value):
        if self.response_validation:
            return value in self.validation_peers
        return valid_facility(value)

    @property
    def can_start(self):
        return not self.locked

    def can_logon(self, station, flight):
        return (self.can_start and self.online and not self.link.busy
                and self.valid_station(station) and flight == self.link.active and flight != station)

    @property
    def can_confirm_closure(self):
        return not self.inflight and (
            self.state in ('RECOVERY REQUIRED', 'UNCERTAIN', 'REVIEW REQUIRED')
            or (self.response_validation and self.state == 'END RELAYED')
        )

    @property
    def can_end(self):
        return (self.state == 'LOGON ACCEPTED' and self.online and not self.inflight
                and not self.link.busy and not self.uncertain and not self.handoff_pending
                and not self.pending and not self.pending_request)

    @property
    def locked(self):
        if self.live_sim and self.state == 'END RELAYED':
            return False
        return self.state not in ('OFF', 'LOGON REJECTED', 'PEER CLOSED')
    @property
    def can_reset(self):
        return self.locked and not self.inflight and not self.handoff_pending

    @property
    def needs_recovery(self):
        return self.can_reset and (
            self.can_confirm_closure or self.pending_request or bool(self.pending)
            or any(message.status == 'CONFLICT' for message in self.dialogues.values())
            or (self.handoff is not None and self.handoff.source_released
                and self.handoff.outcome in ('TRANSFER CANCELLED', 'TRANSFER INTERRUPTED', 'TRANSFER TIMEOUT'))
        )

    @property
    def recovery_context(self):
        if self.can_reset:
            return self.session_id, self.connection_generation, self.flight, self.state
        return None

    @property
    def link_online(self):
        return self.link.mode == 'live' and bool(self.link.active) and self.link.status in ('LINK READY', 'CONNECTED')

    @property
    def online(self):
        return self.link_online and (not self.locked or self.link.active == self.flight)

    @property
    def responses_enabled(self):
        return not self.link.busy and self.responses_available

    @property
    def responses_available(self):
        return (self.state == 'LOGON ACCEPTED'
                and self.service_availability == 'AVAILABLE' and self.online
                and not self.inflight and not self.uncertain)

    @property
    def pending(self):
        return [m for m in self.dialogues.values() if m.status in VALIDATION_PENDING]

    @property
    def pending_request(self):
        return any(msg.status in REQUEST_PENDING for msg in self.requests.values())

    def _request_service_available(self):
        if self.kusa_service and self.peer == 'KUSA':
            return self.service_availability == 'AVAILABLE'
        return self.service_availability != 'UNAVAILABLE'

    @property
    def request_ready(self):
        return not self.link.busy and self.request_available

    @property
    def request_available(self):
        return (self.capabilities.live_transmission and self.live_sim and self.active
                and self.state == 'LOGON ACCEPTED' and self.online
                and not self.uncertain and not self.inflight and self._request_service_available()
                and not self.handoff_pending and not self.pending_request and self.next_min < MAX_MESSAGE_ID)

    @property
    def request_kinds(self):
        return LIVE_REQUEST_KINDS

    def request_context(self):
        return self.peer, self.flight, self.connection_generation, self.link.connection_epoch

    def prepare_request(self, kind, entry):
        self._request_draft = None
        spec = REQUEST_ELEMENTS.get(kind)
        if spec and kind in self.request_kinds and self.request_available:
            value = spec.field.normalize(entry)
            if value:
                self._request_draft = RequestDraft(self.session_id, (DraftElement(kind, value),),
                                                   live=True, context=self.request_context())
        return self._request_draft

    def can_submit_request(self, draft):
        return (self.request_ready and draft is not None and draft is self._request_draft
                and draft.session == self.session_id and draft.context == self.request_context()
                and draft.live and bool(draft.body))

    def submit_request(self, draft):
        if not self.can_submit_request(draft):
            return False
        min_id = self.next_min
        message = None

        def permitted():
            return (self.active and self.state == 'LOGON ACCEPTED'
                    and not self.handoff_pending and self._request_service_available() and message.status == 'QUEUED')

        def complete(ok, packet):
            if ok and message.status == 'QUEUED':
                message.status = 'PENDING'
            elif not ok and message.status in ('QUEUED', 'STALE'):
                message.status = 'UNCERTAIN' if ok is False else 'NOT SENT'
            self._journal_message(message, packet)

        spec = REQUEST_ELEMENTS[draft.elements[0].kind]
        if not self._send(spec.response_attribute, draft.body, None, complete, guard=permitted):
            return False
        self._request_draft = None
        message = self.record('TX', draft.body, status='QUEUED', unread=False, response_required=False)
        self.requests[min_id] = message
        return True

    def invalidate_pending(self):
        self._request_draft = None
        for message in self.requests.values():
            if message.status in REQUEST_PENDING or message.status == 'QUEUED':
                message.status = 'STALE'
        for message in self.messages:
            if message.response_required and message.status in ACTIONABLE_STATES:
                message.status = 'STALE'

    @property
    def current_authority(self):
        return self.station if self.active else ''

    @property
    def next_authority(self):
        return self.handoff.target if self.handoff_pending else ''

    @property
    def handoff_pending(self):
        return self.handoff is not None and self.handoff.pending

    @property
    def worker_deadline(self):
        return self.handoff.deadline if self.handoff_pending else self.manual_logon_deadline

    def expire_manual_logon(self):
        if self.manual_logon_deadline is not None and monotonic() >= self.manual_logon_deadline:
            self.link.journal_event('cpdlc', 'logon_timeout', session=self.session_id, flight=self.flight,
                                    facility=self.peer, min=self.logon_id, error='LOGON TIMEOUT')
            self.connection_reset()
            self.error = 'LOGON TIMEOUT - ASK ATC'
            self.link.wake()

    def advance(self):
        self.expire_manual_logon()
        self.advance_handoff()

    @property
    def can_cancel_handoff(self):
        return self.handoff_pending and self.handoff.phase in (
            'DRAINING', 'AWAITING TUNE', 'LOGON READY', 'AWAITING REPLY')

    def cancel_handoff(self):
        if not self.can_cancel_handoff:
            return False
        self._stop_handoff('TRANSFER CANCELLED')
        return True

    def _stop_handoff(self, outcome):
        """Keep the old authority before LOGOFF, or reconcile a relayed target logon."""
        phase = self.handoff.phase
        self.handoff.outcome = outcome
        self._handoff_event(self.handoff)
        if phase == 'AWAITING REPLY':
            self.connection_reset()
        elif self.handoff.source_released:
            self._set_state('END RELAYED')
        self.link.wake()

    def _observe_handoff(self, packet, target):
        authorized = (target and self.valid_station(target) and target != self.flight
                      and packet.ra in ('N', 'NE') and packet.mrn in (None, self.logon_id))
        if not authorized:
            return 'UNSUPPORTED'
        if target == self.peer:
            return 'INFO'
        if self.handoff_pending:
            if target != self.next_authority:
                self._stop_handoff('TRANSFER CONFLICT')
                self.connection_reset()
                return 'CONFLICT'
            return 'INFO'
        if (not self.active or self.uncertain or not self._request_service_available()
                or (self.handoff and self.handoff.source == self.peer and self.handoff.outcome != 'TRANSFER COMPLETE')):
            return 'INFO'
        self.handoff = Handoff(self.peer, target, monotonic() + HANDOFF_TIMEOUT,
                               phase=self.handoff_entry_phase)
        self._handoff_event(self.handoff)
        self._request_draft = None
        return 'INFO'

    def _release_handoff_source(self, transfer):
        transfer.source_released = True
        self.active = False
        self._begin_session(transfer.target, self.peer, self.flight)
        self._set_state('TRANSFER PENDING')
        transfer.phase = 'LOGON READY'
        self._handoff_event(transfer)

    def advance_handoff(self):
        """Called by the serialized link worker after it finishes an entire poll."""
        if not self.handoff_pending:
            return
        transfer = self.handoff
        if monotonic() >= transfer.deadline:
            self._stop_handoff('TRANSFER TIMEOUT')
            return
        if (self.link.busy or self.inflight or not self.online
                or transfer.phase not in ('DRAINING', 'LOGON READY')):
            return
        closing = transfer.phase == 'DRAINING'
        if closing and (self.pending or self.pending_request):
            return

        def permitted():
            return (self.handoff is transfer and transfer.pending and monotonic() < transfer.deadline
                    and (not closing or (self._request_service_available()
                                         and not self.pending and not self.pending_request)))

        def complete(ok, packet):
            self.record('TX', packet.body, status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        unread=False, response_required=False, packet=packet)
            if not transfer.pending:
                return
            if ok is False:
                transfer.outcome = 'TRANSFER UNCERTAIN' if self.uncertain else 'TRANSFER INTERRUPTED'
                self._handoff_event(transfer)
            elif ok is None:
                if monotonic() >= transfer.deadline:
                    self._stop_handoff('TRANSFER TIMEOUT')
                elif closing and (self.pending or self.pending_request):
                    transfer.phase = 'DRAINING'
                    self._handoff_event(transfer)
                    self.error = ''
                else:
                    self._stop_handoff('TRANSFER STOPPED')
            elif closing:
                self._release_handoff_source(transfer)
            else:
                self.logon_id = packet.min
                self._set_state('LOGON RELAYED')
                transfer.phase = 'AWAITING REPLY'
                self._handoff_event(transfer)
                transfer.deadline = monotonic() + HANDOFF_TIMEOUT

        if self._send(self.logoff_attribute if closing else 'Y', 'LOGOFF' if closing else 'REQUEST LOGON', None,
                      complete, guard=permitted):
            transfer.phase = 'LOGOFF SENDING' if closing else 'LOGON SENDING'
            self._handoff_event(transfer)
        else:
            self._stop_handoff('TRANSFER STOPPED')

    def connection_reset(self):
        self.manual_logon_deadline = None
        if self.handoff_pending:
            self.handoff.outcome = 'TRANSFER INTERRUPTED'
            self._handoff_event(self.handoff)
        self.connection_generation += 1
        if not self.locked or self.state == 'RECOVERY REQUIRED':
            return
        self.active = False
        self._set_service('UNKNOWN')
        self.invalidate_pending()
        self._set_state('RECOVERY REQUIRED')
        self.error = 'CHECK PEER / RESET'

    def _send(self,ra,body,mrn,complete,*,guard=None,recipient=None):
        if not self.online or self.inflight or self.uncertain or self.link.active!=self.flight:
            self.error='CHECK LINK / SESSION'; return False
        if self.link.busy:
            self.error = 'LINK BUSY'
            return False
        limit = MAX_MESSAGE_ID if self.live_sim else 63
        if self.next_min > limit or (self.next_min == limit and body != 'LOGOFF'):
            self.error = 'ID LIMIT - END SESSION'
            return False
        packet=Packet(self.next_min,mrn,ra,body)
        generation = self.connection_generation
        epoch = self.link.connection_epoch
        peer, flight = self.peer, self.flight
        recipient = recipient or peer

        def permitted():
            return (epoch is self.link.connection_epoch and generation == self.connection_generation and peer == self.peer
                    and self.link.active == flight and self.online and (guard is None or guard()))

        def done(ok):
            self.inflight=False
            if ok is False:
                self.link.journal_event('cpdlc', 'delivery_uncertain', session=self.session_id,
                                        flight=flight, facility=recipient, direction='TX', min=packet.min,
                                        mrn=packet.mrn, error='DELIVERY UNKNOWN')
            if epoch is not self.link.connection_epoch or generation != self.connection_generation:
                complete(None if ok is None else False, packet)
                self.link.wake()
                return
            if ok is None:
                self.error = 'RESPONSE NOT SENT'
            if ok is False:
                self.uncertain=True; self.error='DELIVERY UNKNOWN'; self._set_state('UNCERTAIN')
                self.active = False
                self._set_service('UNKNOWN')
            complete(ok,packet)
            if ok is False:
                self.invalidate_pending()
            self.link.wake()
        error=self.link.submit_cpdlc(recipient,encode(packet),done,permitted)
        if error: self.error=error; return False
        self.next_min+=1; self.inflight=True; self.error=''; return True

    def connect(self,station,flight):
        if self.locked or not self.online or not self.valid_station(station) or flight!=self.link.active or flight==station:
            self.error='CHECK FLIGHT ID / LINK'; return False
        previous_peer, previous_flight = self.peer, self.flight
        self.peer = station
        self.flight=flight
        def complete(ok,p):
            if ok:
                self.logon_id=p.min
                self._set_state('LOGON RELAYED')
                self.manual_logon_deadline = monotonic() + MANUAL_LOGON_TIMEOUT
            elif ok is None and self.state == 'LOGON SENDING':
                self._set_state('LOGON REJECTED')  # Guard stopped transmission before network I/O.
                self.error = self.link.error or 'LOGON NOT SENT'
            self.record('TX', p.body, status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        unread=False, response_required=False, packet=p)
        if not self._send('Y','REQUEST LOGON',None,complete):
            self.peer, self.flight = previous_peer, previous_flight
            return False
        self.handoff = None
        self._begin_session(station, previous_peer, previous_flight)
        self._set_state('LOGON SENDING')
        return True

    def _begin_session(self, station, previous_peer, previous_flight):
        if self.live_sim:
            self.prior_unreferenced.update(
                replay_identity(previous_flight, previous_peer, uplink.fingerprint)
                for uplink in self.seen.values() if uplink.mrn is None
            )
        self.archive.extend(self.messages)
        self.messages.clear()
        self.seen.clear()
        self._unreferenced_count = 0
        self.refs.clear()
        self.dialogues.clear()
        self.requests.clear()
        self.request_answers.clear()
        self.logon_reply_id = None
        self._set_service('UNKNOWN')
        self.logon_id = None
        self.peer = self.station = station
        self.session_id += 1
        self.session_stations[self.session_id] = station
        self.prune_reviewed_log()

    def receive(self,owner,peer,raw):
        # False means preserve in the existing diagnostic inbox.
        self.expire_manual_logon()
        if self.handoff_pending and self.handoff.phase == 'AWAITING REPLY' and monotonic() >= self.handoff.deadline:
            self._stop_handoff('TRANSFER TIMEOUT')
        if (not self.online or owner != self.flight or peer != self.peer
                or self.state not in ('LOGON RELAYED', 'LOGON ACCEPTED', 'LOGON REJECTED')):
            return self._reject(peer, 'SESSION OR FACILITY')
        try: p=decode(raw)
        except CodecError:
            self.rejected+=1
            return self._reject(peer, 'INVALID PACKET')
        fingerprint = packet_fingerprint(p)
        earlier = self.seen.get(p.min)
        if self.state == 'LOGON REJECTED':
            if p.mrn == self.logon_id and earlier and earlier.fingerprint == fingerprint:
                self.duplicates += 1
                return True
            return self._reject(peer, 'SESSION OR FACILITY', p)
        if self.response_validation and (p.min < 1 or p.mrn != self.logon_id):
            # The validation peer must correlate uplinks to the current logon.
            self.rejected += 1
            return self._reject(peer, 'CORRELATION', p)
        request = self.requests.get(p.mrn)
        reference = p.mrn
        if self.live_sim and (p.min < 1 or (p.mrn is not None and p.mrn != self.logon_id and request is None)):
            self.rejected += 1
            return self._reject(peer, 'CORRELATION', p)
        if self.live_sim and p.mrn is None and replay_identity(owner, peer, fingerprint) in self.prior_unreferenced:
            self.rejected += 1
            return self._reject(peer, 'REPLAY', p)
        if earlier:
            if earlier.fingerprint == fingerprint:
                self.duplicates += 1
                return True
            self.rejected += 1
            message = self.dialogues.get(p.min)
            if self.live_sim:
                earlier_ref = earlier.inferred_reference if earlier.mrn is None else earlier.mrn
                conflicting_ref = earlier_ref if earlier_ref in self.requests else p.mrn
                if conflicting_ref in self.requests:
                    return self._request_conflict(conflicting_ref, p)
                if self.state == 'LOGON RELAYED' or p.min == self.logon_reply_id or (
                        self.handoff_pending and earlier.handoff):
                    self.connection_reset()
            if message and message.status in ACTIONABLE_STATES:
                message.status = 'CONFLICT'
                self.link.wake()
            return self._reject(peer, 'MIN CONFLICT', p)
        if (len(self.seen) >= SESSION_REPLAY_LIMIT
                or (self.live_sim and p.mrn is None
                    and len(self.prior_unreferenced) + self._unreferenced_count >= LAUNCH_REPLAY_LIMIT)):
            self.rejected += 1
            self.connection_reset()
            self.error = 'UPLINK LIMIT - CHECK ATC'
            self.link.wake()
            return self._reject(peer, 'UPLINK LIMIT', p)
        body=p.body.strip().upper()
        text = ' '.join(body.replace('@_@', ' ').replace('@', ' ').split())
        kusa = self.live_sim and self.kusa_service and peer == 'KUSA'
        notice = text.rstrip('.')
        if self.state == 'LOGON RELAYED':
            if not self._receive_logon_reply(p, notice, kusa):
                return self._reject(peer, 'CORRELATION', p)
        elif self.live_sim and text.startswith(('HANDOVER', 'NEXT DATA AUTHORITY')):
            status = self._observe_handoff(p, handoff_destination(p.body)) if self.automatic_handoff else 'INFO'
            self.record('RX', self._display_text(p), status=status, response_required=False, packet=p)
        else:
            informational = p.ra in ('N', 'NE')
            management = informational or not self.response_validation
            if management and (text.startswith(('HANDOVER', 'NEXT DATA AUTHORITY'))
                               or notice in ('LOGOFF', 'LOG OFF', 'END SERVICE') and self.accepts_service_end(p)
                               or (kusa and informational and notice == KUSA_OUTSIDE_COVERAGE)):
                self.record('RX', self._display_text(p), status='INFO', response_required=False, packet=p)
                if self.handoff_pending:
                    self.handoff.outcome = 'TRANSFER INTERRUPTED'
                    self._handoff_event(self.handoff)
                self.active = False
                self._set_state(self.service_end_state)
                self.error = 'CHECK ATC / SESSION' if self.service_end_state == 'REVIEW REQUIRED' else ''
                self._set_service('UNKNOWN')
                self.invalidate_pending()
            elif management and body.startswith(('LOGON ACCEPTED', 'LOGON REJECTED', 'REQUEST LOGON')):
                return False
            else:
                unavailable = informational and (notice in UNAVAILABLE_NOTICES
                                                     or (kusa and notice in KUSA_UNAVAILABLE))
                available = self.live_sim and informational and (notice == 'CPDLC NOW IN USE'
                                                                  or (kusa and notice in KUSA_AVAILABLE))
                denial = informational and (notice in ('UNABLE', PROXY_VOICE_DENIAL)
                                            or (kusa and notice in KUSA_FINAL_DENIALS))
                reply_required = self.supports_response(p)
                if p.mrn is None and informational:
                    reference = self.unreferenced_clearance(p, notice)
                    request = self.requests.get(reference)
                cleared = informational and request is not None and self.matches_no_reply_clearance(p, request, notice)
                if request is not None:
                    if reference in self.request_answers and (reply_required or denial or cleared):
                        return self._request_conflict(reference, p)
                    if request.status not in REQUEST_PENDING and not (available or unavailable):
                        return False

                supported = reply_required and self.service_availability != 'UNAVAILABLE'
                if available or supported:
                    self._set_service('AVAILABLE')
                final_answer = request is not None and request.status in REQUEST_PENDING and (supported or denial or cleared)
                if final_answer:
                    request.status = 'REPLY OPEN' if supported else 'ANSWERED' if cleared else 'UNABLE'
                elif request and request.status != 'REPLY OPEN' and informational and notice == 'STANDBY':
                    request.status = 'STANDBY'
                if unavailable:
                    self._set_service('UNAVAILABLE')
                    self.invalidate_pending()
                    if self.handoff_pending:
                        self._stop_handoff('TRANSFER UNAVAILABLE')
                status = 'OPEN' if supported else 'INFO' if informational else 'UNSUPPORTED'
                if cleared:
                    status = 'CLEARED'
                m = self.record('RX', self._display_text(p), status=status, response_required=supported,
                                packet=p, request_ref=request.ident if cleared and p.mrn is None else None)
                if final_answer:
                    self.request_answers[reference] = m
                if supported:
                    self.refs[m.ident] = p
                    self.dialogues[p.min] = m
        if self.live_sim and p.mrn is None:
            self._unreferenced_count += 1
        self.seen[p.min] = SeenUplink(fingerprint, p.mrn, bool(
            self.live_sim and text.startswith('HANDOVER') and handoff_destination(p.body)),
            reference if p.mrn is None else None)
        self.log_changed()
        self.link.wake()
        return True

    def _receive_logon_reply(self, p, notice, kusa):
        if p.mrn is None or p.mrn != self.logon_id or p.ra not in ('N', 'NE'):
            return False
        # Correlation determines where the message is reviewed. Only a known
        # outcome can change the session or end its reply timer.
        self.record('RX', p.body, status='INFO', response_required=False, packet=p)
        accepted = notice == 'LOGON ACCEPTED'
        denied = notice in LOGON_DENIALS or (kusa and notice == KUSA_OUTSIDE_COVERAGE)
        if accepted or denied:
            self.manual_logon_deadline = None
            self.active = accepted
            self.logon_reply_id = p.min
            self._set_state('LOGON ACCEPTED' if accepted else 'LOGON REJECTED')
            if self.handoff_pending and self.handoff.phase == 'AWAITING REPLY':
                self.handoff.outcome = 'TRANSFER COMPLETE' if accepted else 'TRANSFER REJECTED'
                self._handoff_event(self.handoff)
        return True

    def _request_conflict(self, reference, packet):
        self.requests[reference].status = 'CONFLICT'
        original = self.request_answers.get(reference)
        if original and original.status != 'RELAYED':
            original.status = 'CONFLICT'
        self.record('RX', self._display_text(packet), status='CONFLICT', response_required=False, packet=packet)
        self.log_changed()
        self.connection_reset()
        self.error = 'CONFLICT - CHECK ATC'
        self.link.wake()
        return True

    @staticmethod
    def _display_text(packet):
        return packet.body.replace('@_@', '\n').replace('@', '\n')

    @property
    def unread(self):
        return super().unread + [msg for msg in self.archive if msg.unread]

    @property
    def last_uplink_min(self):
        return next(reversed(self.seen), None)

    def mark_read(self, msg):
        if not msg.unread:
            return
        if msg.session != self.session_id:
            if any(msg is item for item in self.archive):
                msg.unread = False
                self._journal_message(msg, review=True)
                self.log_changed()
            return
        super().mark_read(msg)
        if not msg.unread:
            if msg.status == 'OPEN':
                msg.status = 'REVIEWED'
            self._journal_message(msg, review=True)
            self.log_changed()

    def log_changed(self):
        self.save()
        if len(self.archive) + len(self.messages) <= REVIEWED_HISTORY:
            return
        self._log_changes += 1
        if self._log_changes >= PRUNE_INTERVAL:
            self.prune_reviewed_log()

    def prune_reviewed_log(self):
        self._log_changes = 0
        if len(self.archive) + len(self.messages) <= REVIEWED_HISTORY:
            return

        def reviewed(message):
            return (not message.unread and message.status not in REQUEST_PENDING | {'QUEUED'}
                    and not (message.response_required and message.status in ACTIONABLE_STATES)
                    and not (message.session == self.session_id and message.status == 'CONFLICT'))

        eligible = [message.ident for group in (self.archive, self.messages) for message in group
                    if reviewed(message)]
        if len(eligible) <= REVIEWED_HISTORY:
            return
        discarded = set(eligible[:-REVIEWED_HISTORY])
        self.archive[:] = [message for message in self.archive if message.ident not in discarded]
        self.messages[:] = [message for message in self.messages if message.ident not in discarded]
        self.dialogues = {minimum: message for minimum, message in self.dialogues.items()
                          if message.ident not in discarded}
        for ident in discarded:
            self.refs.pop(ident, None)
            self.wire_history.pop(ident, None)
        retained_sessions = {message.session for message in self.archive} | {self.session_id}
        self.session_stations = {session: station for session, station in self.session_stations.items()
                                 if session in retained_sessions}

    def response_choices(self, msg):
        if not msg or msg.session != self.session_id:
            return ()
        if msg.status not in VALIDATION_PENDING:
            return ()
        packet = self.refs.get(msg.ident)
        if not packet:
            return ()
        return tuple(response for response in RESPONSES.get(packet.ra, ())
                     if response != 'STANDBY' or msg.status != 'STANDBY')

    def supports_response(self, packet):
        return bool(RESPONSES.get(packet.ra))

    def unreferenced_clearance(self, packet, notice):
        return None

    def accepts_service_end(self, packet):
        return True

    def wire_response(self, response):
        return response_wire_text(response)

    def response_time_valid(self, msg):
        return True

    def matches_no_reply_clearance(self, packet, request, notice):
        return False

    def can_respond_to(self, msg, *, for_send=True):
        enabled = self.responses_enabled if for_send else self.responses_available
        return (enabled and msg is not None and msg.session == self.session_id
                and msg.direction == 'RX' and msg.response_required
                and any(m is msg for m in self.messages)
                and msg.status in ('REVIEWED', 'STANDBY') and self.response_time_valid(msg))

    def respond(self, msg, response):
        if not self.can_respond_to(msg) or msg.unread or response not in self.response_choices(msg):
            self.error = 'RESPONSE NOT AVAILABLE'
            return False

        wire_text = self.wire_response(response)
        original_status = msg.status
        packet = self.refs[msg.ident]
        request = self.requests.get(packet.mrn)
        outgoing = None

        def complete(ok, packet):
            status = 'RELAYED' if ok else 'NOT SENT' if ok is None else 'UNCERTAIN'
            if msg.status == 'QUEUED':
                session_available = self.state == 'LOGON ACCEPTED' and self.service_availability == 'AVAILABLE'
                if ok is None:
                    msg.status = original_status if session_available else 'STALE'
                elif ok and response == 'STANDBY':
                    msg.status = 'STANDBY' if session_available else 'STALE'
                else:
                    msg.status = status
            if ok and request and request.status == 'REPLY OPEN' and response != 'STANDBY':
                request.status = 'ANSWERED'
            outgoing.status = status
            self._journal_message(outgoing, packet)
            self.log_changed()

        def still_queued():
            return (self.state == 'LOGON ACCEPTED' and self.service_availability == 'AVAILABLE'
                    and msg.session == self.session_id and msg.status == 'QUEUED'
                    and self.response_time_valid(msg)
                    and (request is None or request.status == 'REPLY OPEN'))

        if not self._send(NO_RESPONSE, wire_text, packet.min, complete, guard=still_queued):
            return False
        msg.status = 'QUEUED'
        outgoing = self.record('TX', f'{wire_text} / MSG {msg.ident}', status='QUEUED',
                               unread=False, response_required=False)
        return True

    def disconnect(self):
        if not self.can_end:
            self.error='REVIEW / CLOSE MESSAGES'; return False
        def complete(ok,p):
            self.record('TX', 'LOGOFF', status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        unread=False, response_required=False, packet=p)
            if ok is None and self.state == 'END SENDING':
                self.connection_reset()
                self.error = 'LOGOFF NOT SENT'
            if ok:
                self.active = False
                self._set_service('UNKNOWN')
                self._set_state('END RELAYED')
                self.error = '' if self.live_sim else 'CHECK REMOTE PEER'
        if not self._send(self.logoff_attribute, 'LOGOFF', None, complete): return False
        self._set_state('END SENDING'); return True

    def confirm_peer_closed(self):
        """Record the operator's independent confirmation of remote closure."""
        if not self.can_confirm_closure:
            return False
        if self.live_sim:
            self.invalidate_pending()
        self.close_log(clear_unread=False)
        for msg in self.dialogues.values():
            if msg.status in ('RELAYED', 'REVIEWED'):
                msg.status = 'CLOSED'
        self._set_state('PEER CLOSED')
        self.uncertain = False
        self._set_service('UNKNOWN')
        self.error = ''
        return True

    def reset(self):
        if not self.can_reset: return False
        self.connection_reset()
        self.error = 'VERIFY PEER CLOSED'
        return True

    # Never send synthetic scenarios or arbitrary test messages externally.
    def inject(self,scenario='basic'): return False
    def request(self,text): return False
