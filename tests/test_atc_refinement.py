import tempfile
import unittest
from pathlib import Path
from opencmu.services.virtual_atc import VirtualATC
from opencmu.core.session import Session
from tests.test_core import Fake
from opencmu.aircraft.flightfactor_menu import row_text
import json

class RefinementTests(unittest.TestCase):
    def make(self, path=None):
        s=Session(lambda:None,link=Fake(),atc_history=path)
        s.cdu.link.history.clear(); s.cdu.link.active=False
        s.menu(); s.key(3)
        return s,s.cdu.atc,s.cdu.atc.service

    def test_history_restart_and_readonly(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'atc.json'; s,a,v=self.make(path)
            self.assertTrue(v.connect('DEMO','TEST1')); v.inject(); m=v.messages[-1]
            self.assertTrue(v.respond(m,'STANDBY')); v.inject('info')
            s2,a2,v2=self.make(path)
            self.assertFalse(v2.active); self.assertFalse(s2.msg)
            self.assertEqual(len(v2.archive),4)
            self.assertEqual(v2.archive[1].status,'CLOSED')
            self.assertTrue(v2.connect('DEMO','TEST2'))
            self.assertGreater(v2.messages[0].ident,v2.archive[-1].ident)
            self.assertFalse(v2.respond(v2.archive[1],'WILCO'))
            self.assertEqual(v2.archive[0].flight,'TEST1')
            a2.go('INDEX'); s2.key(1); s2.render(); s2.key(7)
            self.assertFalse(a2.can_respond())
            s2.key(12); self.assertEqual(a2.log_scope,'ARCHIVE')

    def test_corruption_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'atc.json'; path.write_text('bad json')
            v=VirtualATC(path); self.assertTrue(v.storage_error)
            self.assertTrue(v.connect('DEMO','TEST')); v.inject()
            self.assertEqual(path.read_text(),'bad json')

    def test_all_pages_unread(self):
        s,a,v=self.make(); v.connect('DEMO','TEST'); v.mark_read(v.messages[0]); v.inject('long')
        s.select(1); self.assertEqual(a.screen,'UPLINK'); self.assertTrue(s.msg)
        n=len(a.body_pages()); self.assertGreater(n,1)
        s.key(5); self.assertEqual(a.screen,'UPLINK')
        for i in range(n-1):
            self.assertTrue(s.msg); s.key(29)
        self.assertTrue(a.reviewed); self.assertFalse(s.msg)
        s.key(5); self.assertEqual(a.screen,'VERIFY RESPONSE'); s.key(11)
        self.assertEqual(a.selected.status,'WILCO')

    def test_atc_key_context(self):
        s,a,v=self.make(); self.assertEqual(a.screen,'LOGON')
        v.connect('DEMO','TEST'); s.select(1); self.assertEqual(a.screen,'UPLINK')
        while a.page<len(a.body_pages())-1: s.key(29)
        s.select(1); self.assertEqual(a.screen,'INDEX')
        s.key(3); self.assertEqual(a.screen,'TEST SCENARIOS'); s.key(2)
        s.select(1); self.assertEqual(a.screen,'UPLINK'); self.assertFalse(a.can_respond())
        v.inject(); v.inject(); s.select(1); self.assertEqual(a.screen,'LOG')

    def test_new_session_archives_old(self):
        v=VirtualATC(); v.connect('DEMO','T1'); v.inject(); v.disconnect()
        v.connect('DEMO','T2'); self.assertEqual(len(v.archive),2)
        self.assertFalse(v.archive[1].unread); self.assertEqual(v.archive[1].status,'CLOSED')
        self.assertEqual(v.messages[0].flight,'T2')

if __name__=='__main__': unittest.main()
