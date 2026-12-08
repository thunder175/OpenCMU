"""Opt-in Hoppie CPDLC for flight simulation and offline protocol fixtures.
For flight simulation only. Facility transfers use explicit simulation protocol messages.
"""
from .virtual_atc import VirtualATC
from .cpdlc_codec import Packet, encode, decode, CodecError, MAX_MESSAGE_ID, NO_RESPONSE, RESPONSES, response_wire_text
from .hoppie import CALL
from .cpdlc_handoff import HANDOFF_TIMEOUT, Handoff, handoff_destination
from .structured_atc import LIVE_REQUEST_KINDS, RequestDraft, live_request_body
import re
from time import monotonic

VALIDATION_PEER = re.compile(r'OCMUT[A-Z0-9]{1,3}')
VALIDATION_PENDING = frozenset(('OPEN', 'REVIEWED', 'STANDBY'))
ACTIONABLE_STATES = VALIDATION_PENDING | {'QUEUED', 'SENDING'}
REQUEST_PENDING = frozenset(('PENDING', 'STANDBY', 'REPLY OPEN'))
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


class LiveATC(VirtualATC):
    external_trial=True
    def __init__(self,link,peer='',*,kusa_trial=False,manual_station=False,manual=False,validation_peers=(),live_sim=False):
        super().__init__()
        if live_sim and (link.mode != 'live' or peer or manual or kusa_trial or validation_peers):
            raise ValueError('Live Simulation requires a live link and pilot-selected station')
        self.live_sim = live_sim
        self.handoff = None
        self.requests = {}  # Local wire MIN to current outbound request
        self.request_answers = {}  # Local wire MIN to the first recognized final uplink
        self.logon_reply_id = None
        self.manual_logon_deadline = None
        self.validation_peers = frozenset(validation_peers)
        self.response_validation = bool(self.validation_peers)
        if self.response_validation and (peer or manual or kusa_trial or not all(
                VALIDATION_PEER.fullmatch(value) for value in self.validation_peers)):
            raise ValueError('Response validation requires explicitly agreed OCMUT test peers')
        if manual and (peer or kusa_trial):
            raise ValueError('Manual mode requires pilot station selection')
        if not (manual or self.response_validation or live_sim) and (not CALL.fullmatch(peer) or peer in ('SERVER','DEMO') or (peer=='KUSA') != bool(kusa_trial)):
            raise ValueError('Choose a private cooperating test peer')
        self.link=link; self.peer=peer; self.station=peer; self.kusa_trial=kusa_trial
        self.manual = manual
        self.sequential = manual or self.response_validation or live_sim
        self.require_review = self.response_validation or live_sim
        self.manual_station = self.sequential or (manual_station and not kusa_trial)
        self.dialogues = {}  # Current peer MIN to local inbound message
        self.session_stations = {}
        self.reused_station = False
        self.prior_unreferenced = {}
        self.connection_generation = 0
        self.state='OFF'; self.error=''; self.uncertain=False
        self.service_availability = 'UNKNOWN'
        self.refs={}; self.seen={}; self.next_min=1; self.logon_id=None
        self.duplicates=0; self.rejected=0; self.inflight=False
        link.cpdlc_handler=self

    @classmethod
    def from_config(cls, link, config=None):
        """Compose an explicitly enabled live simulation profile."""
        if config is None:
            config = link.config.get('experimental_atc', {})
        if not isinstance(config, dict):
            raise ValueError('experimental_atc must be an object')
        profile = config.get('profile', 'local')
        if profile == 'local':
            return None
        if link.mode != 'live':
            raise ValueError('experimental ATC requires live ACARS mode')
        if profile == 'live-sim' and not {'peer', 'peers', 'peer_consent'}.intersection(config):
            return cls(link, live_sim=True)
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
        if self.live_sim:
            return re.fullmatch(r'[A-Z]{4}', value) is not None and value != 'DEMO'
        if self.manual:
            return re.fullmatch(r'[A-Z0-9]{4}', value) is not None and value != 'DEMO'
        return value == self.peer

    @property
    def can_start(self):
        return not self.locked and (self.sequential or not self.session_id)

    @property
    def can_confirm_closure(self):
        return not self.inflight and ((not self.live_sim and self.state == 'END RELAYED') or
            self.sequential and self.state in ('RECOVERY REQUIRED', 'UNCERTAIN', 'REVIEW REQUIRED'))

    @property
    def can_end(self):
        return (self.state == 'LOGON ACCEPTED' and self.online and not self.inflight
                and not self.uncertain and not self.handoff_pending and not self.pending and not self.pending_request)

    @property
    def locked(self):
        if self.live_sim and self.state == 'END RELAYED':
            return False
        return self.state not in ('OFF', 'REJECTED', 'LOGON REJECTED', 'PEER CLOSED', 'LOCAL CLOSED')
    @property
    def link_online(self):
        return self.link.mode == 'live' and bool(self.link.active) and self.link.status in ('LINK READY', 'CONNECTED')

    @property
    def online(self):
        return self.link_online and (not self.locked or self.link.active == self.flight)

    @property
    def responses_enabled(self):
        return (not (self.kusa_trial or self.manual) and self.state == 'LOGON ACCEPTED'
                and self.service_availability == 'AVAILABLE' and self.online
                and not self.inflight and not self.uncertain)

    @property
    def pending(self):
        if not self.require_review:
            return super().pending
        return [m for m in self.dialogues.values() if m.status in VALIDATION_PENDING]

    @property
    def pending_request(self):
        return any(msg.status in REQUEST_PENDING for msg in self.requests.values())

    def _request_service_available(self):
        if self.peer == 'KUSA':
            return self.service_availability == 'AVAILABLE'
        return self.service_availability != 'UNAVAILABLE'

    @property
    def request_ready(self):
        return (self.live_sim and self.active and self.state == 'LOGON ACCEPTED' and self.online
                and not self.uncertain and not self.inflight and self._request_service_available()
                and not self.handoff_pending and not self.pending_request and self.next_min < MAX_MESSAGE_ID)

    @property
    def request_kinds(self):
        return LIVE_REQUEST_KINDS

    def prepare_request(self, kind, entry):
        if self.request_ready and live_request_body(kind, entry):
            self._request_draft = RequestDraft(self.session_id, kind, entry, live=True)
            return self._request_draft
        return None

    def submit_request(self, draft):
        if (not self.request_ready or draft is None or draft is not self._request_draft
                or draft.session != self.session_id):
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

        if not self._send('Y', draft.body, None, complete, guard=permitted):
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
            self.connection_reset()
            self.error = 'LOGON TIMEOUT - ASK ATC'
            self.link.wake()

    def advance(self):
        self.expire_manual_logon()
        self.advance_handoff()

    @property
    def can_cancel_handoff(self):
        return self.handoff_pending and self.handoff.phase in ('DRAINING', 'LOGON READY', 'AWAITING REPLY')

    def cancel_handoff(self):
        if not self.can_cancel_handoff:
            return False
        self._stop_handoff('TRANSFER CANCELLED')
        return True

    def _stop_handoff(self, outcome):
        """Keep the old authority before LOGOFF, or reconcile a relayed target logon."""
        phase = self.handoff.phase
        self.handoff.outcome = outcome
        if phase == 'AWAITING REPLY':
            self.connection_reset()
        elif self.handoff.source_released:
            self.state = 'END RELAYED'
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
        self.handoff = Handoff(self.peer, target, monotonic() + HANDOFF_TIMEOUT)
        self._request_draft = None
        return 'INFO'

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
                        unread=False, response_required=False)
            if not transfer.pending:
                return
            if ok is False:
                transfer.outcome = 'TRANSFER UNCERTAIN' if self.uncertain else 'TRANSFER INTERRUPTED'
            elif ok is None:
                if monotonic() >= transfer.deadline:
                    self._stop_handoff('TRANSFER TIMEOUT')
                elif closing and (self.pending or self.pending_request):
                    transfer.phase = 'DRAINING'
                    self.error = ''
                else:
                    self._stop_handoff('TRANSFER STOPPED')
            elif closing:
                transfer.source_released = True
                self.active = False
                self._begin_session(transfer.target, self.peer, self.flight, preserve_unread=True)
                self.state = 'TRANSFER PENDING'
                transfer.phase = 'LOGON READY'
            else:
                self.logon_id = packet.min
                self.state = 'LOGON RELAYED'
                transfer.phase = 'AWAITING REPLY'
                transfer.deadline = monotonic() + HANDOFF_TIMEOUT

        if self._send('N' if closing else 'Y', 'LOGOFF' if closing else 'REQUEST LOGON', None,
                      complete, guard=permitted):
            transfer.phase = 'LOGOFF SENDING' if closing else 'LOGON SENDING'
        else:
            self._stop_handoff('TRANSFER STOPPED')

    def connection_reset(self):
        self.manual_logon_deadline = None
        if self.handoff_pending:
            self.handoff.outcome = 'TRANSFER INTERRUPTED'
        self.connection_generation += 1
        if not self.locked or self.state == 'RECOVERY REQUIRED':
            return
        self.active = False
        self.service_availability = 'UNKNOWN'
        self.invalidate_pending()
        self.state = 'RECOVERY REQUIRED'
        self.error = 'CHECK PEER / RESET'

    def _send(self,ra,body,mrn,complete,*,guard=None):
        if not self.online or self.inflight or self.uncertain or self.link.active!=self.flight:
            self.error='CHECK LINK / SESSION'; return False
        limit = MAX_MESSAGE_ID if self.live_sim else 63
        if self.next_min > limit or (self.next_min == limit and body != 'LOGOFF'):
            self.error = 'ID LIMIT - END SESSION'
            return False
        packet=Packet(self.next_min,mrn,ra,body)
        generation = self.connection_generation
        epoch = self.link.connection_epoch
        peer, flight = self.peer, self.flight

        def permitted():
            return (epoch is self.link.connection_epoch and generation == self.connection_generation and peer == self.peer
                    and self.link.active == flight and self.online and (guard is None or guard()))

        def done(ok):
            self.inflight=False
            if epoch is not self.link.connection_epoch or generation != self.connection_generation:
                complete(None if ok is None else False, packet)
                self.link.wake()
                return
            if ok is None:
                self.error = 'RESPONSE NOT SENT'
            if ok is False:
                self.uncertain=True; self.error='DELIVERY UNKNOWN'; self.state='UNCERTAIN'
                self.active = False
                self.service_availability = 'UNKNOWN'
            complete(ok,packet)
            if ok is False:
                self.invalidate_pending()
            self.link.wake()
        error=self.link.submit_cpdlc(peer,encode(packet),done,permitted)
        if error: self.error=error; return False
        self.next_min+=1; self.inflight=True; self.error=''; return True

    def connect(self,station,flight):
        if self.locked or not self.online or not self.valid_station(station) or flight!=self.link.active or flight==station:
            self.error='CHECK FLIGHT ID / LINK'; return False
        # Legacy trials allow one session. Sequential profiles retain the launch-wide ID budget.
        if not self.can_start:
            self.error='RESTART WITH FRESH ID'; return False
        previous_peer, previous_flight = self.peer, self.flight
        if self.sequential:
            self.peer = station
        self.flight=flight
        def complete(ok,p):
            if ok:
                self.logon_id=p.min
                self.state = 'LOGON RELAYED'
                self.manual_logon_deadline = monotonic() + MANUAL_LOGON_TIMEOUT
            elif ok is None and self.state == 'LOGON SENDING':
                self.state = 'LOGON REJECTED'  # Guard stopped transmission before network I/O.
                self.error = 'LOGON NOT SENT'
            self.record('TX', p.body, status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        unread=False, response_required=False)
        if not self._send('Y','REQUEST LOGON',None,complete):
            self.peer, self.flight = previous_peer, previous_flight
            return False
        self.handoff = None
        self._begin_session(station, previous_peer, previous_flight)
        self.state = 'LOGON SENDING'
        return True

    def _begin_session(self, station, previous_peer, previous_flight, *, preserve_unread=False):
        if self.sequential:
            if self.live_sim and self.seen:
                prior = self.prior_unreferenced.setdefault((previous_flight, previous_peer), set())
                prior.update(packet for packet in self.seen.values() if packet.mrn is None)
            self.reused_station = self.manual and station in self.session_stations.values()
            if not preserve_unread:
                for message in self.messages:
                    message.unread = False
            self.archive.extend(self.messages)
            self.messages.clear()
            self.seen.clear()
            if not self.response_validation:
                self.refs.clear()
            self.dialogues.clear()
            self.requests.clear()
            self.request_answers.clear()
            self.logon_reply_id = None
            self.service_availability = 'UNKNOWN'
            self.logon_id = None
            self.peer = self.station = station
        self.session_id += 1
        self.session_stations[self.session_id] = station

    def receive(self,owner,peer,raw):
        # False means preserve in the existing diagnostic inbox.
        self.expire_manual_logon()
        if self.handoff_pending and self.handoff.phase == 'AWAITING REPLY' and monotonic() >= self.handoff.deadline:
            self._stop_handoff('TRANSFER TIMEOUT')
        if (not self.online or owner != self.flight or peer != self.peer
                or self.state not in ('LOGON RELAYED', 'LOGON ACCEPTED', 'LOGON REJECTED', 'REJECTED')):
            return False
        try: p=decode(raw)
        except CodecError:
            self.rejected+=1
            if self.kusa_trial: self._diagnostic(raw)
            return False
        if self.state in ('LOGON REJECTED', 'REJECTED'):
            if p.mrn == self.logon_id and self.seen.get(p.min) == p:
                self.duplicates += 1
                return True
            return False
        if self.response_validation and (p.min < 1 or p.mrn != self.logon_id):
            # The validation peer must correlate uplinks to the current logon.
            self.rejected += 1
            return False
        request = self.requests.get(p.mrn)
        if self.live_sim and (p.min < 1 or (p.mrn is not None and p.mrn != self.logon_id and request is None)):
            self.rejected += 1
            return False
        if self.manual and ((p.mrn is not None and p.mrn != self.logon_id)
                            or (self.reused_station and p.mrn is None)):
            # An unsolicited uplink has no session discriminator on the wire.
            self.rejected += 1
            return False
        if self.live_sim and p.mrn is None and p in self.prior_unreferenced.get((owner, peer), ()):
            self.rejected += 1
            return False
        if p.min in self.seen:
            if self.seen[p.min]==p: self.duplicates+=1; return True
            self.rejected += 1
            message = self.dialogues.get(p.min)
            if self.live_sim:
                earlier_ref = self.seen[p.min].mrn
                conflicting_ref = earlier_ref if earlier_ref in self.requests else p.mrn
                if conflicting_ref in self.requests:
                    return self._request_conflict(conflicting_ref, p)
                if self.state == 'LOGON RELAYED' or p.min == self.logon_reply_id or (
                        self.handoff_pending and handoff_destination(self.seen[p.min].body)):
                    self.connection_reset()
            if message and message.status in ACTIONABLE_STATES:
                message.status = 'CONFLICT'
                self.link.wake()
            return False
        body=p.body.strip().upper()
        text = ' '.join(body.replace('@_@', ' ').replace('@', ' ').split())
        kusa = self.live_sim and peer == 'KUSA'
        notice = text.rstrip('.')
        if self.state=='LOGON RELAYED':
            if p.mrn is None or p.mrn != self.logon_id or p.ra not in ('N', 'NE'):
                if self.kusa_trial: self._diagnostic(raw)
                return False
            # Correlation determines where the message is reviewed. Only a known
            # outcome can change the session or end its reply timer.
            self.record('RX', p.body, status='INFO', response_required=False)
            accepted = notice == 'LOGON ACCEPTED'
            denied = notice in LOGON_DENIALS or (kusa and notice == KUSA_OUTSIDE_COVERAGE)
            if accepted or denied:
                self.manual_logon_deadline = None
                self.active = accepted
                self.logon_reply_id = p.min
                self.state = 'LOGON ACCEPTED' if accepted else 'LOGON REJECTED' if self.sequential else 'REJECTED'
                if self.handoff_pending and self.handoff.phase == 'AWAITING REPLY':
                    self.handoff.outcome = 'TRANSFER COMPLETE' if accepted else 'TRANSFER REJECTED'
        elif self.live_sim and text.startswith(('HANDOVER', 'NEXT DATA AUTHORITY')):
            status = self._observe_handoff(p, handoff_destination(p.body))
            self.record('RX', self._display_text(p), status=status, response_required=False)
        else:
            informational = p.ra in ('N', 'NE')
            management = informational or not self.response_validation
            if management and (text.startswith(('HANDOVER', 'NEXT DATA AUTHORITY'))
                               or notice in ('LOGOFF', 'LOG OFF', 'END SERVICE')
                               or (kusa and informational and notice == KUSA_OUTSIDE_COVERAGE)):
                self.record('RX',self._display_text(p),status='INFO',response_required=False)
                if self.handoff_pending:
                    self.handoff.outcome = 'TRANSFER INTERRUPTED'
                self.state='REVIEW REQUIRED'; self.active=False; self.error='CHECK ATC / SESSION'
                self.service_availability = 'UNKNOWN'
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
                reply_required = bool(RESPONSES.get(p.ra))
                if request is not None:
                    if p.mrn in self.request_answers and (reply_required or denial):
                        return self._request_conflict(p.mrn, p)
                    if request.status not in REQUEST_PENDING and not (available or unavailable):
                        return False

                supported = (reply_required and (p.mrn is None or self.sequential) and not self.kusa_trial
                             and self.service_availability != 'UNAVAILABLE')
                if available or supported:
                    self.service_availability = 'AVAILABLE'
                final_answer = request is not None and request.status in REQUEST_PENDING and (supported or denial)
                if final_answer:
                    request.status = 'REPLY OPEN' if supported else 'UNABLE'
                elif request and request.status != 'REPLY OPEN' and informational and notice == 'STANDBY':
                    request.status = 'STANDBY'
                if unavailable:
                    self.service_availability = 'UNAVAILABLE'
                    self.invalidate_pending()
                    if self.handoff_pending:
                        self._stop_handoff('TRANSFER UNAVAILABLE')
                status = ('READ ONLY' if self.manual else 'OPEN') if supported else ('INFO' if informational else 'UNSUPPORTED')
                m = self.record('RX', self._display_text(p), status=status, response_required=supported and not self.manual)
                self.refs[m.ident] = p
                if final_answer:
                    self.request_answers[p.mrn] = m
                if supported and not self.manual:
                    self.dialogues[p.min] = m
        self.seen[p.min]=p; self.link.wake(); return True

    def _request_conflict(self, reference, packet):
        self.requests[reference].status = 'CONFLICT'
        original = self.request_answers.get(reference)
        if original and original.status != 'RELAYED':
            original.status = 'CONFLICT'
        message = self.record('RX', self._display_text(packet), status='CONFLICT', response_required=False)
        self.refs[message.ident] = packet
        self.connection_reset()
        self.error = 'CONFLICT - CHECK ATC'
        self.link.wake()
        return True

    @staticmethod
    def _display_text(packet):
        return packet.body.replace('@_@', '\n').replace('@', '\n')

    def _diagnostic(self,raw):
        body=str(raw)[:16000]
        if not any(m.body==body and m.status=='UNVERIFIED' for m in self.messages):
            self.record('RX',body,status='UNVERIFIED',response_required=False)
        self.error='CHECK ATC LOG'; self.link.wake()

    @property
    def unread(self):
        return super().unread + [msg for msg in self.archive if msg.unread]

    def mark_read(self, msg):
        if any(msg is item for item in self.archive):
            msg.unread = False
            return
        super().mark_read(msg)
        if self.require_review and msg.session == self.session_id and not msg.unread and msg.status == 'OPEN':
            msg.status = 'REVIEWED'

    def response_choices(self, msg):
        if self.kusa_trial or self.manual or not msg or msg.session != self.session_id:
            return ()
        if self.require_review and msg.status not in VALIDATION_PENDING:
            return ()
        packet = self.refs.get(msg.ident)
        if not packet:
            return ()
        return tuple(response for response in RESPONSES.get(packet.ra, ())
                     if response != 'STANDBY' or msg.status != 'STANDBY')

    def can_respond_to(self, msg):
        return (self.responses_enabled and msg is not None and msg.session == self.session_id
                and msg.direction == 'RX' and msg.response_required
                and any(m is msg for m in self.messages)
                and msg.status in (('REVIEWED', 'STANDBY') if self.require_review else ('OPEN', 'STANDBY')))

    def respond(self, msg, response):
        if not self.can_respond_to(msg) or msg.unread or response not in self.response_choices(msg):
            self.error = 'RESPONSE NOT AVAILABLE'
            return False

        wire_text = response_wire_text(response)
        original_status = msg.status
        packet = self.refs[msg.ident]
        request = self.requests.get(packet.mrn)
        queued_status = 'QUEUED' if self.require_review else 'SENDING'
        outgoing = None

        def complete(ok, packet):
            status = 'RELAYED' if ok else 'NOT SENT' if ok is None else 'UNCERTAIN' if self.require_review else 'UNKNOWN'
            if msg.status == queued_status:
                session_available = self.state == 'LOGON ACCEPTED' and self.service_availability == 'AVAILABLE'
                if ok is None:
                    msg.status = original_status if session_available else 'STALE'
                elif ok and response == 'STANDBY':
                    msg.status = 'STANDBY' if session_available else 'STALE'
                else:
                    msg.status = status
            if ok and request and request.status == 'REPLY OPEN' and response != 'STANDBY':
                request.status = 'ANSWERED'
            if self.require_review:
                outgoing.status = status
                self.refs[outgoing.ident] = packet
            else:
                self.record('TX', f'{wire_text} / MSG {msg.ident}', status=status, unread=False,
                            response_required=False)

        def still_queued():
            return (self.state == 'LOGON ACCEPTED' and self.service_availability == 'AVAILABLE'
                    and msg.session == self.session_id and msg.status == queued_status
                    and (request is None or request.status == 'REPLY OPEN'))

        if not self._send(NO_RESPONSE, wire_text, packet.min, complete, guard=still_queued):
            return False
        msg.status = queued_status
        if self.require_review:
            outgoing = self.record('TX', f'{wire_text} / MSG {msg.ident}', status='QUEUED',
                                   unread=False, response_required=False)
        return True

    def disconnect(self):
        if not self.can_end:
            self.error='REVIEW / CLOSE MESSAGES'; return False
        def complete(ok,p):
            self.record('TX', 'LOGOFF', status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        unread=False, response_required=False)
            if ok is None and self.state == 'END SENDING':
                self.connection_reset()
                self.error = 'LOGOFF NOT SENT'
            if ok:
                self.active = False
                self.service_availability = 'UNKNOWN'
                self.state = 'END RELAYED'
                self.error = '' if self.live_sim else 'CHECK REMOTE PEER'
        if not self._send(NO_RESPONSE, 'LOGOFF', None, complete): return False
        self.state='END SENDING'; return True

    def confirm_peer_closed(self):
        """Record the operator's independent confirmation of remote closure."""
        if not self.can_confirm_closure:
            return False
        if self.live_sim:
            self.invalidate_pending()
        super().disconnect()
        if self.require_review:
            for msg in self.dialogues.values():
                if msg.status in ('RELAYED', 'REVIEWED'):
                    msg.status = 'CLOSED'
        self.state = 'PEER CLOSED'
        self.uncertain = False
        self.service_availability = 'UNKNOWN'
        self.error = ''
        return True

    def reset(self):
        if self.inflight or not self.locked: return False
        if self.sequential:
            self.connection_reset()
            self.error = 'VERIFY PEER CLOSED'
            return True
        super().disconnect(); self.state='LOCAL CLOSED'; self.uncertain=False
        self.service_availability = 'UNKNOWN'
        self.error='LOCAL ONLY - CHECK PEER'; return True

    # Never send synthetic scenarios or arbitrary test messages externally.
    def inject(self,scenario='basic'): return False
    def request(self,text): return False
