"""Local simulation test service. No networking or aircraft control."""
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import tempfile
from .atc_interface import Message

SCENARIOS = {
    'basic': ('SIMULATOR TEST MESSAGE. CONFIRM RECEIPT OF THIS LOCAL TEST. THIS MESSAGE IS NOT A CLEARANCE.', True),
    'info': ('LOCAL TEST INFORMATION. NO RESPONSE REQUIRED. NO EXTERNAL ATC CONNECTION.', False),
    'long': ('LOCAL TEST PAGE ONE. REVIEW EACH PAGE BEFORE RESPONDING. '
             'THIS EXERCISE CHECKS PAGINATION AND THE MESSAGE INDICATOR. '
             'LOCAL TEST PAGE TWO. CHECK THAT THE RESPONSE PROMPTS REMAIN HIDDEN UNTIL ALL PAGES HAVE BEEN VIEWED. '
             'END OF LOCAL TEST. THIS IS NOT A CLEARANCE.', True),
}

class VirtualATC:
    def __init__(self, history_path=None):
        self.station = ''; self.flight = ''; self.active = False
        self.messages = []; self.archive = []; self.next_id = 1; self.session_id = 0
        self.history_path = Path(history_path) if history_path else None
        self.storage_error = False; self._blocked = False
        self._load()

    def _load(self):
        if self.history_path is None: return
        try:
            raw = json.loads(self.history_path.read_text(encoding='utf-8'))
            if raw['version'] != 1 or not isinstance(raw['messages'], list): raise ValueError('schema')
            items = [Message(**m) for m in raw['messages']]
            ids = set()
            for m in items:
                if (type(m.ident) is not int or m.ident < 1 or m.ident in ids or
                    type(m.session) is not int or m.session < 1 or m.direction not in ('RX','TX') or
                    not isinstance(m.body,str) or not isinstance(m.utc,str) or not isinstance(m.flight,str) or
                    not isinstance(m.date,str) or m.status not in ('OPEN','STANDBY','CLOSED','INFO','SENT','WILCO','UNABLE') or
                    type(m.unread) is not bool or type(m.response_required) is not bool): raise ValueError('invalid message')
                ids.add(m.ident)
                if m.status in ('OPEN','STANDBY'): m.status = 'CLOSED'
                m.unread = False
            self.archive = items
            self.next_id = max(ids,default=0)+1
            self.session_id = max((m.session for m in items),default=0)
        except FileNotFoundError: pass
        except (OSError, ValueError, TypeError, KeyError):
            self.storage_error = self._blocked = True  # preserve unreadable original

    def save(self):
        if self.history_path is None or self._blocked: return
        temp = None
        try:
            self.history_path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.history_path.parent,delete=False) as f:
                temp = Path(f.name)
                json.dump({'version':1,'messages':[asdict(m) for m in self.archive+self.messages]},f,indent=2)
            os.replace(temp,self.history_path)
            self.storage_error = False
        except OSError: self.storage_error = True
        finally:
            if temp is not None:
                try: temp.unlink(missing_ok=True)
                except OSError: pass

    def record(self, direction, body, *, status='OPEN', unread=True, response_required=True, save=True):
        now = datetime.now(timezone.utc)
        m = Message(self.next_id,direction,body,now.strftime('%H%MZ'),status,unread,response_required,self.flight,self.session_id,now.strftime('%Y-%m-%d'))
        self.next_id += 1; self.messages.append(m)
        if save: self.save()
        return m

    def connect(self, station, flight):
        if self.active or station != 'DEMO' or not re.fullmatch('[A-Z0-9]{1,8}',flight): return False
        self.archive.extend(self.messages); self.messages.clear(); self.session_id += 1
        self.station, self.flight, self.active = station, flight, True
        self.record('RX','LOCAL SIMULATOR SESSION ESTABLISHED. NO EXTERNAL ATC CONNECTION.',status='INFO',response_required=False)
        return True

    def disconnect(self):
        self.active = False
        for m in self.messages:
            if m.status in ('OPEN','STANDBY'): m.status='CLOSED'
            m.unread=False
        self.save()

    def inject(self, scenario='basic'):
        if not self.active or scenario not in SCENARIOS: return False
        body, required=SCENARIOS[scenario]
        self.record('RX',body,status='OPEN' if required else 'INFO',response_required=required)
        return True

    def request(self,text):
        if not self.active or not text.strip(): return False
        self.record('TX',text,status='SENT',unread=False,response_required=False,save=False)
        self.record('RX','LOCAL TEST REQUEST RECEIVED. NO EXTERNAL MESSAGE WAS SENT.',status='INFO',response_required=False)
        return True

    def mark_read(self,msg):
        if msg.unread and any(m is msg for m in self.messages):
            msg.unread=False; self.save()

    def respond(self,msg,response):
        if not self.active or not any(m is msg for m in self.messages) or msg.direction!='RX' or not msg.response_required or msg.status not in ('OPEN','STANDBY') or response not in ('WILCO','UNABLE','STANDBY') or (msg.status=='STANDBY' and response=='STANDBY'): return False
        msg.status=response; msg.unread=False
        self.record('TX',f'{response} / MSG {msg.ident}',status='SENT',unread=False,response_required=False)
        return True

    @property
    def unread(self): return [m for m in self.messages if m.unread]
    @property
    def pending(self): return [m for m in self.messages if m.direction=='RX' and m.response_required and m.status in ('OPEN','STANDBY')]
