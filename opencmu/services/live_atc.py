"""Opt-in Hoppie flight simulation interoperability profiles.
No real aviation use; no automatic messages, handoffs or flight control.
"""
from .virtual_atc import VirtualATC
from .cpdlc_codec import Packet, encode, decode, CodecError, RESPONSES
from .hoppie import CALL
import re

UNAVAILABLE_NOTICES = frozenset({
    'CPDLC NOT IN USE',
    'CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION',
    'CPDLC IS NOT IN USE',
    'CPDLC SERVICE UNAVAILABLE',
})


class LiveATC(VirtualATC):
    external_trial=True
    def __init__(self,link,peer='',*,kusa_trial=False,manual_station=False,manual=False):
        super().__init__()
        if manual and (peer or kusa_trial):
            raise ValueError('Manual mode requires pilot station selection')
        if not manual and (not CALL.fullmatch(peer) or peer in ('SERVER','DEMO') or (peer=='KUSA') != bool(kusa_trial)):
            raise ValueError('Choose a private cooperating test peer')
        self.link=link; self.peer=peer; self.station=peer; self.kusa_trial=kusa_trial
        self.manual = manual
        self.manual_station = manual or (manual_station and not kusa_trial)
        self.session_stations = {}
        self.reused_station = False
        self.connection_generation = 0
        self.state='OFF'; self.error=''; self.uncertain=False
        self.service_availability = 'UNKNOWN'
        self.refs={}; self.seen={}; self.next_min=1; self.logon_id=None
        self.duplicates=0; self.rejected=0; self.inflight=False
        link.cpdlc_handler=self

    @classmethod
    def from_config(cls, link):
        """Compose an explicitly enabled trial from private settings."""
        config = link.config.get('experimental_atc', {})
        if not isinstance(config, dict):
            raise ValueError('experimental_atc must be an object')
        profile = config.get('profile', 'local')
        if profile == 'local':
            return None
        if link.mode != 'live':
            raise ValueError('experimental ATC requires live ACARS mode')
        if profile == 'manual' and 'peer' not in config:
            return cls(link, manual=True)
        if profile == 'kusa-probe' and 'peer' not in config:
            return cls(link, 'KUSA', kusa_trial=True)
        peer = config.get('peer')
        if profile == 'controlled-peer' and isinstance(peer, str):
            return cls(link, peer.strip().upper(), manual_station=True)
        raise ValueError('choose a manual, controlled-peer or kusa-probe profile with valid settings')

    def valid_station(self, value):
        if self.manual:
            return re.fullmatch(r'[A-Z0-9]{4}', value) is not None and value != 'DEMO'
        return value == self.peer

    @property
    def can_start(self):
        return not self.locked and (self.manual or not self.session_id)

    @property
    def can_confirm_closure(self):
        return not self.inflight and (self.state == 'END RELAYED' or
            self.manual and self.state in ('RECOVERY REQUIRED', 'UNCERTAIN', 'REVIEW REQUIRED'))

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

    def connection_reset(self):
        self.connection_generation += 1
        if not self.locked or self.state == 'RECOVERY REQUIRED':
            return
        self.active = False
        self.service_availability = 'UNKNOWN'
        for message in self.pending:
            message.status = 'STALE'
        self.state = 'RECOVERY REQUIRED'
        self.error = 'CHECK PEER / RESET'

    def _send(self,ra,body,mrn,complete):
        if not self.online or self.inflight or self.uncertain or self.link.active!=self.flight:
            self.error='CHECK LINK / SESSION'; return False
        if self.next_min>63 or (self.next_min==63 and body!='LOGOFF'):
            self.error='ID LIMIT - END TRIAL'; return False
        packet=Packet(self.next_min,mrn,ra,body)
        def done(ok):
            self.inflight=False
            if not ok:
                self.uncertain=True; self.error='DELIVERY UNKNOWN'; self.state='UNCERTAIN'
                self.active = False
                self.service_availability = 'UNKNOWN'
            complete(ok,packet)
            self.link.wake()
        error=self.link.submit_cpdlc(self.peer,encode(packet),done)
        if error: self.error=error; return False
        self.next_min+=1; self.inflight=True; self.error=''; return True

    def connect(self,station,flight):
        if self.locked or not self.online or not self.valid_station(station) or flight!=self.link.active or flight==station:
            self.error='CHECK FLIGHT ID / LINK'; return False
        # One trial session per launch: avoid reusing IDs or accepting old replies.
        if not self.can_start:
            self.error='RESTART WITH FRESH ID'; return False
        previous_peer = self.peer
        if self.manual:
            self.peer = station
        self.flight=flight
        def complete(ok,p):
            self.logon_id=p.min
            if ok: self.state='LOGON RELAYED'
            self.record('TX',p.body,status='RELAYED' if ok else 'UNKNOWN',unread=False,response_required=False)
        if not self._send('Y','REQUEST LOGON',None,complete):
            self.peer = previous_peer
            return False
        if self.manual:
            self.reused_station = station in self.session_stations.values()
            for message in self.messages:
                message.unread = False
            self.archive.extend(self.messages)
            self.messages.clear()
            self.seen.clear()
            self.refs.clear()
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
        if self.manual and ((p.mrn is not None and p.mrn != self.logon_id)
                            or (self.reused_station and p.mrn is None)):
            # An unsolicited uplink has no session discriminator on the wire.
            self.rejected += 1
            return False
        if p.min in self.seen:
            if self.seen[p.min]==p: self.duplicates+=1; return True
            self.rejected+=1; return False
        body=p.body.strip().upper()
        if self.state=='LOGON RELAYED':
            if p.mrn!=self.logon_id or p.ra not in ('N','NE') or body not in ('LOGON ACCEPTED','LOGON REJECTED'):
                if self.kusa_trial: self._diagnostic(raw)
                return False
            self.active=body=='LOGON ACCEPTED'
            self.state = 'LOGON ACCEPTED' if self.active else 'LOGON REJECTED' if self.manual else 'REJECTED'
            self.record('RX',p.body,status='INFO',response_required=False)
        else:
            if body.startswith(('HANDOVER','NEXT DATA AUTHORITY')) or body in ('LOGOFF','LOG OFF','END SERVICE'):
                self.record('RX',p.body.replace('@','\n'),status='INFO',response_required=False)
                self.state='REVIEW REQUIRED'; self.active=False; self.error='CHECK PEER / END TRIAL'
                self.service_availability = 'UNKNOWN'
            elif body.startswith(('LOGON ACCEPTED','LOGON REJECTED','REQUEST LOGON')): return False
            else:
                informational = p.ra in ('N', 'NE')
                # The display already treats @ as a line break in CPDLC text.
                if informational and ' '.join(body.replace('@', ' ').split()) in UNAVAILABLE_NOTICES:
                    self.service_availability = 'UNAVAILABLE'
                    for message in self.pending:
                        message.status = 'STALE'
                supported = (bool(RESPONSES.get(p.ra)) and (p.mrn is None or self.manual) and not self.kusa_trial
                             and self.service_availability != 'UNAVAILABLE')
                if supported:
                    self.service_availability = 'AVAILABLE'
                status = ('READ ONLY' if self.manual else 'OPEN') if supported else ('INFO' if informational else 'UNSUPPORTED')
                m=self.record('RX',p.body.replace('@','\n'),status=status,response_required=supported and not self.manual)
                self.refs[m.ident]=p
        self.seen[p.min]=p; self.link.wake(); return True

    def _diagnostic(self,raw):
        body=str(raw)[:16000]
        if not any(m.body==body and m.status=='UNVERIFIED' for m in self.messages):
            self.record('RX',body,status='UNVERIFIED',response_required=False)
        self.error='CHECK ATC LOG'; self.link.wake()

    def response_choices(self,m):
        if self.kusa_trial or self.manual: return ()
        p=self.refs.get(m.ident) if m else None
        return tuple(r for r in RESPONSES.get(p.ra,()) if not (r=='STANDBY' and m.status=='STANDBY')) if p else ()

    def respond(self,msg,response):
        if (not self.responses_enabled or msg is None or msg.unread or
            not any(m is msg for m in self.messages) or msg.status not in ('OPEN','STANDBY') or response not in self.response_choices(msg)):
            self.error='RESPONSE NOT AVAILABLE'; return False
        def complete(ok,p):
            msg.status = ('STANDBY' if response == 'STANDBY' else 'RELAYED') if ok else 'UNKNOWN'
            self.record('TX',f'{response} / MSG {msg.ident}',status='RELAYED' if ok else 'UNKNOWN',unread=False,response_required=False)
        if not self._send('N',response,self.refs[msg.ident].min,complete): return False
        msg.status='SENDING'; return True

    def disconnect(self):
        if self.state!='LOGON ACCEPTED' or self.pending:
            self.error='REVIEW / CLOSE MESSAGES'; return False
        def complete(ok,p):
            self.record('TX','LOGOFF',status='RELAYED' if ok else 'UNKNOWN',unread=False,response_required=False)
            if ok:
                self.active = False
                self.service_availability = 'UNKNOWN'
                self.state = 'END RELAYED'
                self.error = 'CHECK REMOTE PEER'
        if not self._send('Y','LOGOFF',None,complete): return False
        self.state='END SENDING'; return True

    def confirm_peer_closed(self):
        """Record the operator's independent confirmation of remote closure."""
        if not self.can_confirm_closure:
            return False
        super().disconnect()
        self.state = 'PEER CLOSED'
        self.uncertain = False
        self.service_availability = 'UNKNOWN'
        self.error = ''
        return True

    def reset(self):
        if self.inflight or not self.locked: return False
        if self.manual:
            self.connection_reset()
            self.error = 'VERIFY PEER CLOSED'
            return True
        super().disconnect(); self.state='LOCAL CLOSED'; self.uncertain=False
        self.service_availability = 'UNKNOWN'
        self.error='LOCAL ONLY - CHECK PEER'; return True

    # Never send synthetic scenarios or arbitrary test messages externally.
    def inject(self,scenario='basic'): return False
    def request(self,text): return False
