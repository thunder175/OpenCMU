"""In-process simulated ATC transport exercise. No sockets or Hoppie protocol.

The mock server owns session and response state. The client owns its display
log and correlates inbound envelopes to local message IDs. No real clearances.
"""
from dataclasses import dataclass
from typing import Protocol
import re
from .atc_interface import RequestCapabilities
from .virtual_atc import VirtualATC, SCENARIOS


@dataclass(frozen=True)
class Envelope:
    session: int
    station: str
    flight: str
    ident: int
    body: str
    required: bool


class TransportError(Exception):
    pass


class MockTransport(Protocol):
    online: bool
    def logon(self, station: str, flight: str) -> int: ...
    def poll(self, session: int) -> tuple: ...
    def acknowledge(self, session: int, ident: int) -> None: ...
    def respond(self, session: int, ident: int, response: str) -> None: ...
    def request(self, session: int, ident: int, text: str) -> None: ...
    def end(self, session: int) -> None: ...


class MockServer:
    def __init__(self):
        self.online = True
        self.session = 0
        self.active = False
        self.station = self.flight = ''
        self.next_id = 1
        self.queue = []
        self.messages = {}
        self.responses = {}
        self.requests = {}
        self.lose_next_reply = False

    def check(self, session=None):
        if not self.online: raise TransportError('MOCK LINK DOWN')
        if session is not None and (session != self.session or not self.active):
            raise TransportError('MOCK SESSION INVALID')

    def logon(self, station, flight):
        self.check()
        if self.active or station != 'DEMO' or not re.fullmatch('[A-Z0-9]{1,8}', flight):
            raise TransportError('MOCK LOGON REJECTED')
        self.session += 1
        self.active = True; self.station = station; self.flight = flight
        self.queue.clear(); self.messages.clear(); self.responses.clear(); self.requests.clear()
        self.emit('MOCK TRANSPORT SESSION ESTABLISHED. NO EXTERNAL ATC CONNECTION.', False)
        return self.session

    def emit(self, body, required):
        if not self.active: raise TransportError('MOCK SESSION INVALID')
        e = Envelope(self.session, self.station, self.flight, self.next_id, body, required)
        self.next_id += 1
        self.messages[e.ident] = e
        self.queue.append(e)
        return e

    def poll(self, session):
        self.check(session)
        return tuple(self.queue)

    def acknowledge(self, session, ident):
        self.check(session)
        self.queue = [e for e in self.queue if e.ident != ident]

    def respond(self, session, ident, response):
        self.check(session)
        if ident not in self.messages or not self.messages[ident].required or response not in ('WILCO','UNABLE','STANDBY'):
            raise TransportError('MOCK RESPONSE REJECTED')
        old = self.responses.get(ident)
        if old == response: return  # idempotent retry after lost acknowledgement
        if old not in (None, 'STANDBY'): raise TransportError('MOCK MESSAGE CLOSED')
        self.responses[ident] = response
        if self.lose_next_reply:
            self.lose_next_reply = False
            raise TransportError('MOCK ACK LOST - RETRY')

    def request(self, session, ident, text):
        self.check(session)
        if ident in self.requests:
            if self.requests[ident] != text: raise TransportError('MOCK ID CONFLICT')
            return
        self.requests[ident] = text
        self.emit('MOCK TEST REQUEST RECEIVED. NO EXTERNAL MESSAGE WAS SENT.', False)

    def end(self, session):
        self.check(session)
        self.active = False
        self.queue.clear()


class MockNetworkATC(VirtualATC):
    """Opt-in test service. No live transport, no persistent test history."""
    mock_network = True
    capabilities = RequestCapabilities(local_structured=True, simulated_remote=True)


    def __init__(self, server=None, *, structured_requests=False):
        super().__init__(structured_requests=structured_requests)
        self.server = server if server is not None else MockServer()
        self.transport: MockTransport = self.server
        self.remote_session = None
        self.received = {}  # remote identifier -> (envelope, local message)
        self.remote_ids = {}  # local message identifier -> remote identifier
        self.error = ''
        self.pending_response = None
        self.duplicates = 0
        self.rejected = 0
        self.last_envelope = None

    @property
    def online(self): return self.transport.online

    @property
    def request_ready(self):
        if not super().request_ready:
            return False
        try:
            self.server.check(self.remote_session)
        except TransportError:
            return False
        return True

    def connect(self, station, flight):
        if self.active: return False
        try: remote = self.transport.logon(station, flight)
        except TransportError as e: self.error = str(e); return False
        self.archive.extend(self.messages); self.messages.clear(); self.session_id += 1
        self.station, self.flight, self.active = station, flight, True
        self.remote_session = remote; self.received.clear(); self.remote_ids.clear()
        self.pending_response = None; self.last_envelope = None
        self.error = ''; self.pump()
        return True

    def pump(self):
        if not self.active: return False
        try:
            for e in self.transport.poll(self.remote_session):
                if (not isinstance(e, Envelope) or e.session != self.remote_session or
                    e.station != self.station or e.flight != self.flight or
                    type(e.ident) is not int or e.ident < 1 or not isinstance(e.body,str) or
                    not e.body.strip() or len(e.body)>16000 or type(e.required) is not bool):
                    self.rejected += 1
                    # Do not acknowledge another session's traffic.
                    continue
                if e.ident in self.received:
                    if self.received[e.ident][0] != e:
                        self.rejected += 1
                        continue
                    self.duplicates += 1
                else:
                    m = self.record('RX',e.body,status='OPEN' if e.required else 'INFO',response_required=e.required)
                    self.received[e.ident] = (e,m); self.remote_ids[m.ident] = e.ident
                    self.last_envelope = e
                self.transport.acknowledge(self.remote_session,e.ident)
            # A response awaiting retry must remain visible as such.
            if self.pending_response is None: self.error = ''
            return True
        except TransportError as e: self.error = str(e); return False

    def inject(self, scenario='basic'):
        if not self.active or scenario not in SCENARIOS: return False
        self.server.emit(*SCENARIOS[scenario])
        self.pump()
        return True

    def replay(self):
        if not self.active or self.last_envelope is None: return False
        self.server.queue.append(self.last_envelope)
        self.pump(); return True

    def toggle_link(self):
        self.server.online = not self.server.online
        if self.server.online: self.pump()
        else: self.error = 'MOCK LINK DOWN'
        return self.server.online

    def respond(self, msg, response):
        if (not self.active or not any(m is msg for m in self.messages) or
            msg.direction != 'RX' or msg.unread or not msg.response_required or
            msg.status not in ('OPEN','STANDBY') or response not in ('WILCO','UNABLE','STANDBY') or
            (msg.status == 'STANDBY' and response == 'STANDBY') or msg.ident not in self.remote_ids): return False
        key = (msg.ident,response)
        if self.pending_response is not None and self.pending_response != key:
            self.error = 'RETRY ORIGINAL RESPONSE'; return False
        self.pending_response = key
        try: self.transport.respond(self.remote_session,self.remote_ids[msg.ident],response)
        except TransportError as e: self.error = str(e); return False
        self.pending_response = None; self.error = ''
        return super().respond(msg,response)

    def request(self,text):
        if not self.capabilities.simulated_remote or not self.active or not text.strip(): return False
        try: self.transport.request(self.remote_session,self.next_id,text)
        except TransportError as e: self.error = str(e); return False
        self.record('TX',text,status='SENT',unread=False,response_required=False)
        self.pump(); return True

    def disconnect(self):
        if not self.active: return True
        try: self.transport.end(self.remote_session)
        except TransportError as e: self.error = str(e); return False
        super().disconnect()
        self.pending_response = None; self.error = ''
        return True
