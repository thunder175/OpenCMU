"""Opt-in, single-peer Hoppie flight simulation interoperability trial.
No real aviation use; no automatic messages, handoffs or flight control.
"""
from .virtual_atc import VirtualATC
from .cpdlc_codec import Packet, encode, decode, CodecError, RESPONSES
from .hoppie import CALL

class LiveATC(VirtualATC):
    external_trial=True
    def __init__(self,link,peer,*,kusa_trial=False):
        super().__init__()
        if not CALL.fullmatch(peer) or peer in ('SERVER','DEMO') or (peer=='KUSA') != bool(kusa_trial):
            raise ValueError('Choose a private cooperating test peer')
        self.link=link; self.peer=peer; self.station=peer; self.kusa_trial=kusa_trial
        self.state='OFF'; self.error=''; self.uncertain=False
        self.refs={}; self.seen={}; self.next_min=1; self.logon_id=None
        self.duplicates=0; self.rejected=0; self.inflight=False
        link.cpdlc_handler=self

    @property
    def locked(self): return self.state not in ('OFF','REJECTED','CLOSED')
    @property
    def online(self):
        return self.link.mode=='live' and bool(self.link.active) and self.link.status in ('LINK READY','CONNECTED') and (not self.locked or self.link.active==self.flight)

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
            complete(ok,packet)
            self.link.wake()
        error=self.link.submit_cpdlc(self.peer,encode(packet),done)
        if error: self.error=error; return False
        self.next_min+=1; self.inflight=True; self.error=''; return True

    def connect(self,station,flight):
        if self.locked or not self.online or station!=self.peer or flight!=self.link.active or flight==station:
            self.error='CHECK FLIGHT ID / LINK'; return False
        # One trial session per launch: avoid reusing IDs or accepting old replies.
        if self.session_id:
            self.error='RESTART WITH FRESH ID'; return False
        self.flight=flight
        def complete(ok,p):
            self.logon_id=p.min
            if ok: self.state='LOGON PENDING'
            self.record('TX',p.body,status='SENT' if ok else 'UNKNOWN',unread=False,response_required=False)
        if not self._send('Y','REQUEST LOGON',None,complete): return False
        self.session_id+=1; self.state='LOGON SENDING'; return True

    def receive(self,owner,peer,raw):
        # False means preserve in the existing diagnostic inbox.
        if owner!=self.flight or peer!=self.peer or not self.locked: return False
        try: p=decode(raw)
        except CodecError:
            self.rejected+=1
            if self.kusa_trial: self._diagnostic(raw)
            return False
        if p.min in self.seen:
            if self.seen[p.min]==p: self.duplicates+=1; return True
            self.rejected+=1; return False
        body=p.body.strip().upper()
        if self.state=='LOGON PENDING':
            if p.mrn!=self.logon_id or p.ra not in ('N','NE') or body not in ('LOGON ACCEPTED','LOGON REJECTED'):
                if self.kusa_trial: self._diagnostic(raw)
                return False
            self.active=body=='LOGON ACCEPTED'; self.state='ACTIVE' if self.active else 'REJECTED'
            self.record('RX',p.body,status='INFO',response_required=False)
        elif self.state=='ACTIVE':
            if body.startswith(('HANDOVER','NEXT DATA AUTHORITY')) or body in ('LOGOFF','LOG OFF','END SERVICE'):
                self.record('RX',p.body.replace('@','\n'),status='INFO',response_required=False)
                self.state='REVIEW REQUIRED'; self.active=False; self.error='CHECK PEER / END TRIAL'
            elif body.startswith(('LOGON ACCEPTED','LOGON REJECTED','REQUEST LOGON')): return False
            else:
                supported=bool(RESPONSES.get(p.ra)) and not self.kusa_trial
                m=self.record('RX',p.body.replace('@','\n'),status='OPEN' if supported else 'INFO' if p.ra in ('N','NE') else 'UNSUPPORTED',response_required=supported)
                self.refs[m.ident]=p
        else: return False
        self.seen[p.min]=p; self.link.wake(); return True

    def _diagnostic(self,raw):
        body=str(raw)[:16000]
        if not any(m.body==body and m.status=='UNVERIFIED' for m in self.messages):
            self.record('RX',body,status='UNVERIFIED',response_required=False)
        self.error='CHECK ATC LOG'; self.link.wake()

    def response_choices(self,m):
        if self.kusa_trial: return ()
        p=self.refs.get(m.ident) if m else None
        return tuple(r for r in RESPONSES.get(p.ra,()) if not (r=='STANDBY' and m.status=='STANDBY')) if p else ()

    def respond(self,msg,response):
        if (not self.active or self.state!='ACTIVE' or not self.online or self.inflight or msg.unread or
            not any(m is msg for m in self.messages) or msg.status not in ('OPEN','STANDBY') or response not in self.response_choices(msg)):
            self.error='RESPONSE NOT AVAILABLE'; return False
        def complete(ok,p):
            msg.status=response if ok else 'UNKNOWN'
            self.record('TX',f'{response} / MSG {msg.ident}',status='SENT' if ok else 'UNKNOWN',unread=False,response_required=False)
        if not self._send('N',response,self.refs[msg.ident].min,complete): return False
        msg.status='SENDING'; return True

    def disconnect(self):
        if self.state!='ACTIVE' or self.pending:
            self.error='REVIEW / CLOSE MESSAGES'; return False
        def complete(ok,p):
            self.record('TX','LOGOFF',status='SENT' if ok else 'UNKNOWN',unread=False,response_required=False)
            if ok:
                super(LiveATC,self).disconnect(); self.state='CLOSED'; self.error='LOGOFF RELAYED'
        if not self._send('Y','LOGOFF',None,complete): return False
        self.state='END SENDING'; return True

    def reset(self):
        if self.inflight: return False
        super().disconnect(); self.state='CLOSED'; self.active=False; self.uncertain=False
        self.error='LOCAL ONLY - CHECK PEER'; return True

    # Never send synthetic scenarios or arbitrary test messages externally.
    def inject(self,scenario='basic'): return False
    def request(self,text): return False
