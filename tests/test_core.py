"""Golden v0.6.2 display snapshots and shared bridge contract; offline only."""
import asyncio, hashlib, json, os, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import patch
from opencmu.core import cdu
from opencmu.core.session import Session
from opencmu.core.configuration import resolve_credential
from opencmu.services.hoppie import Link, parse_response

class Clock:
    @classmethod
    def now(cls,tz): return datetime(2026,12,4,12,34,tzinfo=timezone.utc)

class Fake:
    active='TEST123'; mode='demo'; status='DEMO ONLINE'; busy=False; error=''
    @property
    def transmission_context(self):
        return ('fixture', self.active) if self.active and not self.busy else None

    def visible(self,call): return self.history
    def save(self): pass
    def __init__(self):
        self.history=[dict(owner='TEST123',direction='RX',peer='DEMO',kind='TELEX',body='SIMULATOR TEST MESSAGE '*16,utc='1234Z',mode='demo',unread=True),dict(owner='TEST123',direction='TX',peer='DEMO',kind='TELEX',body='HELLO',utc='1234Z',mode='demo',unread=False)]
    def submit(self,*args): return ''

class CoreTests(unittest.TestCase):
    def test_golden_frames(self):
        cases=json.loads(Path(__file__).with_name('golden_frames.json').read_text())
        with patch.object(cdu,'datetime',Clock):
            for case in cases:
                with self.subTest(case=case):
                    page,num=case['page'],case['index']
                    if page=='ATC HOME': continue  # superseded by local ATC pages
                    c=cdu.CDU(Fake()); c.select(1 if page=='ATC HOME' else 2)
                    c.screen=page;c.page=num;c.detail=num if page=='DETAIL' else 0;c.selected=c.link.history[0]
                    c.fields.update(flight='TEST123',origin='KSBD',destination='KJFK');c.recipients['TELEX']='DEMO';c.drafts['TELEX'][0]='HELLO'
                    frame=c.render(); self.assertEqual(len(json.loads(frame)['Data']),336)
                    self.assertEqual(hashlib.sha256(frame.encode()).hexdigest(),case['sha256'])
    def test_credential_priority(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'OPENCMU_HOPPIE_CODE':''}):
            p=Path(d); self.assertEqual(resolve_credential(None,p),'')
            (p/'credentials.json').write_text('{"hoppie_code":"FAKE-FILE"}')
            self.assertEqual(resolve_credential(None,p),'FAKE-FILE')
            os.environ['OPENCMU_HOPPIE_CODE']='FAKE-ENV';self.assertEqual(resolve_credential(None,p),'FAKE-ENV')
            self.assertEqual(resolve_credential('FAKE-SESSION',p),'FAKE-SESSION')
    def test_parser(self):
        self.assertEqual(parse_response('ok {ABC telex {hello\nworld}}','poll'),[('ABC','telex','hello\nworld')])
    def test_bridge_parity(self):
        # No stock aircraft package, socket connection, or simulator needed.
        stub=ModuleType('opencmu.aircraft.flightfactor'); stub.ff=SimpleNamespace()
        with patch.dict(sys.modules,{'opencmu.aircraft.flightfactor':stub}):
            from opencmu.interfaces.lua_bridge import Bridge, MODE_REF, SEQ_REF, CURSOR_REF, SLOT_REFS
            from opencmu.interfaces.mobiflight import DisplayState
        with tempfile.TemporaryDirectory() as d:
            a=Session(lambda:None,root=Path(d)); b=Session(lambda:None,root=Path(d)); a.select(2)
            state=SimpleNamespace(app=b.cdu,current=b.render,changed=asyncio.Event(),menu_changed=asyncio.Event(),withdraw_overlay=lambda:None,mode='AOC'); bridge=Bridge(state)
            bridge.update({MODE_REF:2,SEQ_REF:0,CURSOR_REF:0,**{k:0 for k in SLOT_REFS}})
            for seq,key in enumerate([11,44,57,65,30,31,32,1,6,8,10,1,52,60,43,45,1,6],1):
                a.key(key);bridge.update({SEQ_REF:seq,CURSOR_REF:seq,SLOT_REFS[(seq-1)%16]:seq*100+key}); self.assertEqual(a.render(),b.render())
            # Repeat sequence cannot duplicate key; switch to native via event.
            prior=b.render();bridge.update({SEQ_REF:seq});self.assertEqual(prior,b.render())
            seq+=1;bridge.update({MODE_REF:0,SEQ_REF:seq,CURSOR_REF:seq,SLOT_REFS[(seq-1)%16]:seq*100+90}); self.assertEqual(b.cdu.mode,0)
            # Overrun discards stale input.
            bridge.update({MODE_REF:2,SEQ_REF:seq+17,CURSOR_REF:seq+17}); self.assertEqual(b.cdu.notice,'KEY INPUT OVERRUN')

if __name__=='__main__': unittest.main()
