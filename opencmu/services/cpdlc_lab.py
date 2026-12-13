"""Offline protocol adapter prototype. No HTTP, sockets or credentials.
The peer is a local fixture, not a real ATS station. Hoppie-style poll framing
is parsed by the same parser used by ACARS. Termination control is a lab-only
fixture until the external protocol is verified.
"""
import re
from .atc_interface import RequestCapabilities
from .virtual_atc import VirtualATC, SCENARIOS
from .cpdlc_codec import Packet, encode, decode, CodecError, NO_RESPONSE, RESPONSES, response_wire_text
from .hoppie import parse_response, ProtocolError

class ProtocolLabATC(VirtualATC):
    protocol_lab=True
    capabilities = RequestCapabilities(local_structured=True, protocol_dialogue=True)

    def __init__(self, other_records=None, *, structured_requests=False):
        super().__init__(structured_requests=structured_requests)
        self.other_records=other_records
        self.state='OFF'; self.error=''; self.online=True
        self.wire=[]; self.seen={}; self.refs={}; self.out_id=1; self.peer_id=100
        self.logon_id=None; self.end_id=None; self.duplicates=0; self.rejected=0
        self.last_record=None; self.uncertain=False; self.lose_next_ack=False

    @property
    def locked(self): return self.state not in ('OFF','REJECTED','CLOSED')

    def send(self, ra, body, mrn=None):
        if not self.capabilities.protocol_dialogue or not self.online or self.uncertain:
            self.error='LAB LINK DOWN' if not self.online else 'DELIVERY UNKNOWN'; return None
        p=Packet(self.out_id,mrn,ra,body); self.out_id+=1
        self.wire.append(('TX',self.station,encode(p)))
        if self.lose_next_ack:
            self.lose_next_ack=False; self.uncertain=True; self.error='DELIVERY UNKNOWN'; return None
        self.error=''; return p.min

    def connect(self,station,flight):
        if self.locked or not self.online or station not in ('DEMO','KUSA') or not re.fullmatch('[A-Z0-9]{1,8}',flight):
            self.error='CHECK LAB STATION / FLT'; return False
        for m in self.messages: m.unread=False
        self.archive.extend(self.messages); self.messages.clear(); self.session_id+=1
        self.station,self.flight=station,flight; self.active=False
        self.refs.clear(); self.last_record=None; self.lose_next_ack=False
        self.logon_id=self.send('Y','REQUEST LOGON')
        self.state='LOGON PENDING' if self.logon_id is not None else 'UNCERTAIN'
        return True

    def peer(self,ra,body,mrn=None):
        p=Packet(self.peer_id,mrn,ra,body); self.peer_id+=1
        return self.ingest_poll(f'ok {{{self.station} cpdlc {{{encode(p)}}}}}')

    def ingest_poll(self,raw):
        try: records=parse_response(raw,'poll')
        except ProtocolError: self.rejected+=1; return []
        other=[]
        for peer,kind,body in records:
            if kind.upper()!='CPDLC': other.append((peer,kind,body)); continue
            try: p=decode(body)
            except CodecError: self.rejected+=1; continue
            if not self.online or peer!=self.station or not self.locked:
                self.rejected+=1; continue
            if (peer,p.min) in self.seen:
                if self.seen[(peer,p.min)]==p: self.duplicates+=1
                else: self.rejected+=1
                continue
            if self.state=='LOGON PENDING':
                if p.mrn!=self.logon_id or p.ra!='NE' or p.body not in ('LOGON ACCEPTED','LOGON REJECTED'):
                    self.rejected+=1; continue
                self.active=p.body=='LOGON ACCEPTED'; self.state='ACTIVE' if self.active else 'REJECTED'
                self.record('RX',p.body,status='INFO',response_required=False)
            elif self.state=='END PENDING':
                if p.mrn!=self.end_id or p.ra!='NE' or p.body!='LAB END CONFIRMED': self.rejected+=1; continue
                super().disconnect(); self.state='CLOSED'
            elif self.state=='ACTIVE':
                if p.body in ('LOGON ACCEPTED','LOGON REJECTED','LAB END CONFIRMED'):
                    self.rejected+=1; continue
                supported=bool(RESPONSES.get(p.ra)); status='OPEN' if supported else 'INFO' if p.ra=='NE' else 'UNSUPPORTED'
                m=self.record('RX',p.body,status=status,response_required=supported)
                self.refs[m.ident]=p
            else: self.rejected+=1; continue
            self.seen[(peer,p.min)]=p; self.wire.append(('RX',peer,body)); self.last_record=(peer,body)
        if other and self.other_records is not None: self.other_records(other)
        return other

    def accept(self,yes):
        if self.state!='LOGON PENDING' or not self.online: return False
        self.peer('NE','LOGON ACCEPTED' if yes else 'LOGON REJECTED',self.logon_id); return True

    def inject(self,scenario='basic'):
        if not self.active or self.state!='ACTIVE' or not self.online: return False
        cases={'basic':('WU',SCENARIOS['basic'][0]),'info':('NE',SCENARIOS['info'][0]),
               'long':('WU',SCENARIOS['long'][0]),'roger':('R','LOCAL TEST ACKNOWLEDGEMENT.'),
               'affirm':('AN','LOCAL TEST QUESTION. CONFIRM TEST CONDITION.'),
               'unknown':('Y','LOCAL TEST UNSUPPORTED RESPONSE ATTRIBUTE.')}
        if scenario not in cases: return False
        self.peer(*cases[scenario]); return True

    def replay(self):
        if not self.last_record: return False
        peer,body=self.last_record; self.ingest_poll(f'ok {{{peer} cpdlc {{{body}}}}}'); return True

    def response_choices(self,m):
        p=self.refs.get(m.ident)
        return tuple(r for r in RESPONSES.get(p.ra,()) if not (r=='STANDBY' and m.status=='STANDBY')) if p else ()

    def respond(self,msg,response):
        if (not self.active or self.state!='ACTIVE' or not any(m is msg for m in self.messages) or msg.unread or
            msg.status not in ('OPEN','STANDBY') or response not in self.response_choices(msg)): return False
        wire_text = response_wire_text(response)
        if self.send(NO_RESPONSE, wire_text, self.refs[msg.ident].min) is None: return False
        msg.status=response; self.record('TX',wire_text+f' / MSG {msg.ident}',status='SENT',unread=False,response_required=False)
        return True

    def request(self,text):
        if not self.active or self.state!='ACTIVE' or not text.strip(): return False
        if self.send('Y',text) is None: return False
        self.record('TX',text,status='SENT',unread=False,response_required=False); return True

    def disconnect(self):
        if self.state!='ACTIVE' or not self.online or self.uncertain:
            self.error='LAB LINK DOWN' if not self.online else 'DELIVERY UNKNOWN' if self.uncertain else 'SESSION NOT ACTIVE'; return False
        self.end_id=self.send('NE','LAB END REQUEST')
        self.state='END PENDING' if self.end_id is not None else 'UNCERTAIN'
        return self.end_id is not None

    def finish(self):
        if self.state!='END PENDING' or not self.online: return False
        self.peer('NE','LAB END CONFIRMED',self.end_id); return True

    def reset(self):
        # Explicit local abandonment, never implies remote logoff.
        super().disconnect(); self.state='CLOSED'; self.uncertain=False; self.error=''; self.online=True; self.lose_next_ack=False


class ResponseValidationPeer:
    """In-process peer for the real Link/LiveATC path. It has no HTTP fallback.

    The logon-MRN convention is a fixture contract, not an assertion about
    arbitrary CPDLC peers. Poll fixtures use the actual Hoppie envelope parser.
    """

    def __init__(self, *peers):
        self.peers = frozenset(peers)
        self.outgoing = []
        self.incoming = []
        self.logons = {}
        self.peer_id = 100
        self.lose_next_poll = False
        self.lose_next_response_ack = False

    def queue(self, peer, packet):
        self.incoming.append((peer, 'cpdlc', encode(packet)))
        return packet

    def uplink(self, peer, attribute, body):
        packet = self.queue(peer, Packet(self.peer_id, self.logons[peer], attribute, body))
        self.peer_id += 1
        return packet

    def exchange(self, code, owner, kind, peer, body):
        if code != 'FAKE':
            raise AssertionError('Validation fixture requires a synthetic credential')
        if kind == 'cpdlc':
            if peer not in self.peers:
                raise AssertionError('Unexpected validation peer')
            packet = decode(body)
            self.outgoing.append((owner, peer, packet))
            if packet.body == 'REQUEST LOGON':
                self.logons[peer] = packet.min
            elif packet.body != 'LOGOFF' and self.lose_next_response_ack:
                self.lose_next_response_ack = False
                raise TimeoutError('Mock relay reply withheld')
        elif kind == 'poll':
            if self.lose_next_poll:
                self.lose_next_poll = False
                raise TimeoutError('Mock poll reply withheld')
            records, self.incoming = self.incoming, []
            return parse_response('ok ' + ' '.join(
                f'{{{station} {protocol} {{{payload}}}}}' for station, protocol, payload in records
            ), 'poll')
        elif kind == 'telex':
            self.outgoing.append((owner, peer, body))
        elif kind != 'ping':
            raise AssertionError(f'Unexpected fixture action {kind}')
        return []
