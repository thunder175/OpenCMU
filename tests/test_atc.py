import json, unittest
from opencmu.core.session import Session
from opencmu.core.keys import CHARS
from tests.test_core import Fake
from opencmu.aircraft.flightfactor_menu import row_text

class ATCTests(unittest.TestCase):
    def setUp(self):
        self.s=Session(lambda:None,link=Fake()); self.s.menu(); self.s.key(3)
        self.c=self.s.cdu; self.a=self.c.atc; self.v=self.a.service
        self.c.link.history.clear()
        self.c.link.active=False
    def type(self,text):
        rev={v:k for k,v in CHARS.items()}
        for c in text: self.s.key(rev[c])
    def key(self,k):
        self.s.key(k); self.assertEqual(len(json.loads(self.s.render())['Data']),336)
    def connect(self):
        self.type('DEMO'); self.key(1); self.type('CPXTST1'); self.key(2); self.key(7)
        self.assertTrue(self.v.active)
    def inject(self):
        self.key(6); self.assertEqual(self.a.screen,'INDEX'); self.key(11); self.assertTrue(self.s.msg)
        self.key(4); self.key(7); self.assertEqual(self.a.screen,'UPLINK')
    def test_logon_validation_and_logoff(self):
        self.assertEqual(self.a.screen,'LOGON'); self.key(7); self.assertFalse(self.v.active)
        self.type('ABCD'); self.key(1); self.assertEqual(self.c.notice,'INVALID ENTRY'); self.assertEqual(self.a.station,'')
        self.c.scratch=''; self.connect(); self.assertTrue(self.s.msg)
        self.key(7); self.assertEqual(self.a.screen,'END VERIFY'); self.key(6); self.assertTrue(self.v.active)
        self.key(7); self.key(11); self.assertFalse(self.v.active); self.assertFalse(self.s.msg)
    def test_response_and_standby(self):
        self.connect(); self.inject(); m=self.a.selected
        self.key(4); self.assertEqual(self.a.screen,'VERIFY RESPONSE'); self.key(6); self.assertEqual(m.status,'OPEN')
        self.key(4); self.key(11); self.assertEqual(m.status,'STANDBY'); self.key(4); self.assertEqual(self.a.screen,'UPLINK')
        self.key(5); self.key(11); self.assertEqual(m.status,'WILCO'); n=len(self.v.messages); self.key(11); self.assertEqual(len(self.v.messages),n)
    def test_free_text_no_network_and_session_preserved(self):
        self.c.link.submit=lambda *a: self.fail('ATC called ACARS network')
        self.connect(); self.key(6); self.key(9); self.type('LOCAL CHECK'); self.key(1); self.key(11); self.key(11)
        self.assertEqual(self.v.messages[-2].body,'LOCAL CHECK'); self.assertEqual(self.a.screen,'LOG')
        self.s.menu(); self.s.key(2); self.assertEqual(self.c.fields['flight'],'CPXTST1'); self.s.menu(); self.s.key(3); self.assertTrue(self.v.active); self.assertEqual(self.a.screen,'LOG')
    def test_pagination_and_read_only(self):
        self.connect(); m=self.v.record('RX','LOCAL TEST '*60); self.key(6); self.key(4); self.key(7)
        self.assertEqual(self.a.selected,m); self.key(5); self.assertEqual(self.a.screen,'UPLINK')
        for _ in range(len(self.a.body_pages())-1): self.key(29)
        self.key(11); self.assertEqual(self.a.screen,'VERIFY RESPONSE'); self.key(11); self.assertEqual(m.status,'UNABLE')
        self.key(12); self.key(7); self.assertEqual(self.a.selected.direction,'TX'); self.key(5); self.assertEqual(self.a.screen,'UPLINK')
    def test_log_snapshot_and_isolated_session(self):
        self.connect(); self.key(6); self.key(4); original=self.a.snapshot[0]; self.v.inject(); self.s.key(7); self.assertIs(self.a.selected,original)
        self.assertFalse(Session(lambda:None,link=Fake()).cdu.atc.service.active)
    def test_active_acars_callsign_shared_and_transport_untouched(self):
        self.c.link.active='CPXTST1'; self.c.link.mode='live'; self.c.fields['flight']='CPXTST1'
        self.c.link.submit=lambda *a: self.fail('ATC sent external traffic')
        self.type('DEMO'); self.key(1); self.key(7); self.assertTrue(self.v.active)
        self.assertEqual(self.v.flight,'CPXTST1'); self.assertEqual(self.c.link.active,'CPXTST1')
        self.s.menu(); self.s.key(2); self.key(11); self.type('OTHER'); self.key(1)
        self.assertEqual(self.c.fields['flight'],'CPXTST1')
