"""Opt-in Hoppie flight simulation interoperability profiles.
No real aviation use; no automatic messages, handoffs or flight control.
"""
from .virtual_atc import VirtualATC
from .cpdlc_codec import Packet, encode, decode, CodecError, NO_RESPONSE, RESPONSES, response_wire_text
from .hoppie import CALL
import re

VALIDATION_PEER = re.compile(r'OCMUT[A-Z0-9]{1,3}')
VALIDATION_PENDING = frozenset(('OPEN', 'REVIEWED', 'STANDBY'))
ACTIONABLE_STATES = VALIDATION_PENDING | {'QUEUED', 'SENDING'}
MANUAL_PROFILES = ('manual', 'live-sim')
UNAVAILABLE_NOTICES = frozenset({
    'CPDLC NOT IN USE',
    'CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION',
    'CPDLC IS NOT IN USE',
    'CPDLC SERVICE UNAVAILABLE',
})


class LiveATC(VirtualATC):
    external_trial=True
    def __init__(self,link,peer='',*,kusa_trial=False,manual_station=False,manual=False,validation_peers=()):
        super().__init__()
        self.validation_peers = frozenset(validation_peers)
        self.response_validation = bool(self.validation_peers)
        if self.response_validation and (peer or manual or kusa_trial or not all(
                VALIDATION_PEER.fullmatch(value) for value in self.validation_peers)):
            raise ValueError('Response validation requires explicitly agreed OCMUT test peers')
        if manual and (peer or kusa_trial):
            raise ValueError('Manual mode requires pilot station selection')
        if not (manual or self.response_validation) and (not CALL.fullmatch(peer) or peer in ('SERVER','DEMO') or (peer=='KUSA') != bool(kusa_trial)):
            raise ValueError('Choose a private cooperating test peer')
        self.link=link; self.peer=peer; self.station=peer; self.kusa_trial=kusa_trial
        self.manual = manual
        self.sequential = manual or self.response_validation
        self.manual_station = self.sequential or (manual_station and not kusa_trial)
        self.dialogues = {}  # Current peer MIN to local inbound message
        self.session_stations = {}
        self.reused_station = False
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
        if profile in MANUAL_PROFILES and 'peer' not in config:
            return cls(link, manual=True)
        if profile == 'kusa-probe' and 'peer' not in config:
            return cls(link, 'KUSA', kusa_trial=True)
        if profile == 'response-validation':
            peers = config.get('peers')
            if ('peer' in config or config.get('peer_consent') is not True or not isinstance(peers, list)
                    or not peers or not all(isinstance(peer, str) and VALIDATION_PEER.fullmatch(peer) for peer in peers)):
                raise ValueError('Response validation requires peer_consent and an OCMUT test peer allowlist')
            return cls(link, validation_peers=peers)
        peer = config.get('peer')
        if profile == 'controlled-peer' and isinstance(peer, str):
            return cls(link, peer.strip().upper(), manual_station=True)
        raise ValueError('choose a valid experimental ATC profile')

    def valid_station(self, value):
        if self.response_validation:
            return value in self.validation_peers
        if self.manual:
            return re.fullmatch(r'[A-Z0-9]{4}', value) is not None and value != 'DEMO'
        return value == self.peer

    @property
    def can_start(self):
        return not self.locked and (self.sequential or not self.session_id)

    @property
    def can_confirm_closure(self):
        return not self.inflight and (self.state == 'END RELAYED' or
            self.sequential and self.state in ('RECOVERY REQUIRED', 'UNCERTAIN', 'REVIEW REQUIRED'))

    @property
    def can_end(self):
        return (self.state == 'LOGON ACCEPTED' and self.online and not self.inflight
                and not self.uncertain and not self.pending)

    @property
    def locked(self): return self.state not in ('OFF','REJECTED','LOGON REJECTED','PEER CLOSED','LOCAL CLOSED')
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
        if not self.response_validation:
            return super().pending
        return [m for m in self.dialogues.values() if m.status in VALIDATION_PENDING]

    def invalidate_pending(self):
        for message in self.messages:
            if message.response_required and message.status in ACTIONABLE_STATES:
                message.status = 'STALE'

    def connection_reset(self):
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
        if self.next_min>63 or (self.next_min==63 and body!='LOGOFF'):
            self.error='ID LIMIT - END TRIAL'; return False
        packet=Packet(self.next_min,mrn,ra,body)
        generation = self.connection_generation
        peer, flight = self.peer, self.flight

        def permitted():
            return (generation == self.connection_generation and peer == self.peer
                    and self.link.active == flight and self.online and (guard is None or guard()))

        def done(ok):
            self.inflight=False
            if generation != self.connection_generation:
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
        previous_peer = self.peer
        if self.sequential:
            self.peer = station
        self.flight=flight
        def complete(ok,p):
            if ok:
                self.logon_id=p.min
                self.state = 'LOGON RELAYED'
            elif ok is None and self.state == 'LOGON SENDING':
                self.state = 'LOGON REJECTED'  # Guard stopped transmission before network I/O.
                self.error = 'LOGON NOT SENT'
            self.record('TX', p.body, status='RELAYED' if ok else 'NOT SENT' if ok is None else 'UNKNOWN',
                        unread=False, response_required=False)
        if not self._send('Y','REQUEST LOGON',None,complete):
            self.peer = previous_peer
            return False
        if self.sequential:
            self.reused_station = station in self.session_stations.values()
            for message in self.messages:
                message.unread = False
            self.archive.extend(self.messages)
            self.messages.clear()
            self.seen.clear()
            if not self.response_validation:
                self.refs.clear()
            self.dialogues.clear()
            self.service_availability = 'UNKNOWN'
            self.logon_id = None
            self.station = station
        self.session_id += 1
        self.session_stations[self.session_id] = station
        self.state='LOGON SENDING'
        return True

    def receive(self,owner,peer,raw):
        # False means preserve in the existing diagnostic inbox.
        if (not self.online or owner != self.flight or peer != self.peer
                or self.state not in ('LOGON RELAYED', 'LOGON ACCEPTED')):
            return False
        try: p=decode(raw)
        except CodecError:
            self.rejected+=1
            if self.kusa_trial: self._diagnostic(raw)
            return False
        if self.response_validation and (p.min < 1 or p.mrn != self.logon_id):
            # The validation peer must correlate uplinks to the current logon.
            self.rejected += 1
            return False
        if self.manual and ((p.mrn is not None and p.mrn != self.logon_id)
                            or (self.reused_station and p.mrn is None)):
            # An unsolicited uplink has no session discriminator on the wire.
            self.rejected += 1
            return False
        if p.min in self.seen:
            if self.seen[p.min]==p: self.duplicates+=1; return True
            self.rejected += 1
            message = self.dialogues.get(p.min)
            if message and message.status in ACTIONABLE_STATES:
                message.status = 'CONFLICT'
                self.link.wake()
            return False
        body=p.body.strip().upper()
        if self.state=='LOGON RELAYED':
            if p.mrn!=self.logon_id or p.ra not in ('N','NE') or body not in ('LOGON ACCEPTED','LOGON REJECTED'):
                if self.kusa_trial: self._diagnostic(raw)
                return False
            self.active=body=='LOGON ACCEPTED'
            self.state = 'LOGON ACCEPTED' if self.active else 'LOGON REJECTED' if self.sequential else 'REJECTED'
            self.record('RX',p.body,status='INFO',response_required=False)
        else:
            informational = p.ra in ('N', 'NE')
            management = informational or not self.response_validation
            if management and (body.startswith(('HANDOVER', 'NEXT DATA AUTHORITY'))
                               or body in ('LOGOFF', 'LOG OFF', 'END SERVICE')):
                self.record('RX',p.body.replace('@','\n'),status='INFO',response_required=False)
                self.state='REVIEW REQUIRED'; self.active=False; self.error='CHECK PEER / END TRIAL'
                self.service_availability = 'UNKNOWN'
                self.invalidate_pending()
            elif management and body.startswith(('LOGON ACCEPTED', 'LOGON REJECTED', 'REQUEST LOGON')):
                return False
            else:
                # The display already treats @ as a line break in CPDLC text.
                if informational and ' '.join(body.replace('@', ' ').split()) in UNAVAILABLE_NOTICES:
                    self.service_availability = 'UNAVAILABLE'
                    self.invalidate_pending()
                supported = (bool(RESPONSES.get(p.ra)) and (p.mrn is None or self.sequential) and not self.kusa_trial
                             and self.service_availability != 'UNAVAILABLE')
                if supported:
                    self.service_availability = 'AVAILABLE'
                status = ('READ ONLY' if self.manual else 'OPEN') if supported else ('INFO' if informational else 'UNSUPPORTED')
                m=self.record('RX',p.body.replace('@','\n'),status=status,response_required=supported and not self.manual)
                self.refs[m.ident]=p
                if supported and not self.manual:
                    self.dialogues[p.min] = m
        self.seen[p.min]=p; self.link.wake(); return True

    def _diagnostic(self,raw):
        body=str(raw)[:16000]
        if not any(m.body==body and m.status=='UNVERIFIED' for m in self.messages):
            self.record('RX',body,status='UNVERIFIED',response_required=False)
        self.error='CHECK ATC LOG'; self.link.wake()

    def mark_read(self, msg):
        super().mark_read(msg)
        if self.response_validation and msg.session == self.session_id and not msg.unread and msg.status == 'OPEN':
            msg.status = 'REVIEWED'

    def response_choices(self, msg):
        if self.kusa_trial or self.manual or not msg or msg.session != self.session_id:
            return ()
        if self.response_validation and msg.status not in VALIDATION_PENDING:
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
                and msg.status in (('REVIEWED', 'STANDBY') if self.response_validation else ('OPEN', 'STANDBY')))

    def respond(self, msg, response):
        if not self.can_respond_to(msg) or msg.unread or response not in self.response_choices(msg):
            self.error = 'RESPONSE NOT AVAILABLE'
            return False

        wire_text = response_wire_text(response)
        original_status = msg.status
        queued_status = 'QUEUED' if self.response_validation else 'SENDING'
        outgoing = None

        def complete(ok, packet):
            status = 'RELAYED' if ok else 'NOT SENT' if ok is None else 'UNCERTAIN' if self.response_validation else 'UNKNOWN'
            if msg.status == queued_status:
                session_available = self.state == 'LOGON ACCEPTED' and self.service_availability == 'AVAILABLE'
                if ok is None:
                    msg.status = original_status if session_available else 'STALE'
                elif ok and response == 'STANDBY':
                    msg.status = 'STANDBY' if session_available else 'STALE'
                else:
                    msg.status = status
            if self.response_validation:
                outgoing.status = status
                self.refs[outgoing.ident] = packet
            else:
                self.record('TX', f'{wire_text} / MSG {msg.ident}', status=status, unread=False,
                            response_required=False)

        def still_queued():
            return (self.state == 'LOGON ACCEPTED' and self.service_availability == 'AVAILABLE'
                    and msg.session == self.session_id and msg.status == queued_status)

        if not self._send(NO_RESPONSE, wire_text, self.refs[msg.ident].min, complete, guard=still_queued):
            return False
        msg.status = queued_status
        if self.response_validation:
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
                self.error = 'CHECK REMOTE PEER'
        if not self._send(NO_RESPONSE, 'LOGOFF', None, complete): return False
        self.state='END SENDING'; return True

    def confirm_peer_closed(self):
        """Record the operator's independent confirmation of remote closure."""
        if not self.can_confirm_closure:
            return False
        super().disconnect()
        if self.response_validation:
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
