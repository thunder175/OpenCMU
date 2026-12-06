import unittest
import tempfile
from pathlib import Path
from opencmu.services.cpdlc_codec import Packet, encode, decode, CodecError
from opencmu.services.cpdlc_lab import ProtocolLabATC
from opencmu.services.hoppie import Link, ALLOWED_REQUESTS
from opencmu.core.session import Session
from tests.test_core import Fake

class CodecTests(unittest.TestCase):
    def test_roundtrip(self):
        p=Packet(15,None,'WU','LOCAL / TEST\nSECOND LINE')
        self.assertEqual(decode(encode(p)),p)
        self.assertEqual(decode('/data2/15/0/NE/TEST').mrn,0)
        self.assertEqual(decode('/data2/2//FUTURE/TEST').ra,'FUTURE')
    def test_bad(self):
        for text in ('','/data2/a//WU/TEST','/data2/1/-1/NE/T','/data2/1//NE/','/data2/1//NE/\x00','/other/1//NE/TEST'):
            with self.subTest(text=text), self.assertRaises(CodecError): decode(text)
        with self.assertRaises(CodecError): encode(Packet(1,None,'FUTURE','TEST'))
    def test_live_disabled(self):
        self.assertNotIn('cpdlc',ALLOWED_REQUESTS)

class LabTests(unittest.TestCase):
    def start(self):
        svc=ProtocolLabATC(); self.assertTrue(svc.connect('KUSA','TEST1')); self.assertFalse(svc.active); self.assertTrue(svc.accept(True)); self.assertTrue(svc.active); return svc
    def test_logon_correlation(self):
        s=ProtocolLabATC(); s.connect('KUSA','TEST1'); self.assertEqual(decode(s.wire[0][2]),Packet(1,None,'Y','REQUEST LOGON'))
        s.ingest_poll('ok {OTHER cpdlc {/data2/12/1/NE/LOGON ACCEPTED}} {KUSA cpdlc {/data2/13/999/NE/LOGON ACCEPTED}}'); self.assertEqual(s.rejected,2); self.assertFalse(s.active)
        s.accept(False); self.assertEqual(s.state,'REJECTED'); self.assertFalse(s.active)
        s.connect('KUSA','TEST1'); s.accept(True); self.assertEqual(s.state,'ACTIVE')
    def test_response_attributes_and_correlation(self):
        s=self.start()
        for scenario,response in [('basic','WILCO'),('roger','ROGER'),('affirm','NEGATIVE')]:
            s.inject(scenario); m=s.messages[-1]; self.assertFalse(s.respond(m,response)); s.mark_read(m)
            self.assertTrue(s.respond(m,response)); self.assertEqual(decode(s.wire[-1][2]).mrn,s.refs[m.ident].min); self.assertEqual(m.status,response); self.assertFalse(s.respond(m,response))
        for scenario in ('info','unknown'):
            s.inject(scenario); m=s.messages[-1]; s.mark_read(m); self.assertEqual(s.response_choices(m),()); self.assertFalse(s.respond(m,'WILCO'))
    def test_affirm_lab_uses_external_wire_text(self):
        svc = self.start()
        svc.inject('affirm')
        message = svc.messages[-1]
        svc.mark_read(message)
        self.assertTrue(svc.respond(message, 'AFFIRM'))
        packet = decode(svc.wire[-1][2])
        self.assertEqual((packet.mrn, packet.ra, packet.body),
                         (svc.refs[message.ident].min, 'N', 'AFFIRMATIVE'))

    def test_duplicates_conflicts_and_bad(self):
        s=self.start(); s.inject(); n=len(s.messages); s.replay(); self.assertEqual(s.duplicates,1); self.assertEqual(len(s.messages),n)
        peer,body=s.last_record; s.ingest_poll(f'ok {{{peer} cpdlc {{{body} CHANGED}}}} {{KUSA cpdlc {{INVALID}}}}'); self.assertEqual(s.rejected,2)
    def test_uncertain_no_replay(self):
        s=self.start(); s.inject(); m=s.messages[-1]; s.mark_read(m); s.lose_next_ack=True
        self.assertFalse(s.respond(m,'WILCO')); self.assertTrue(s.uncertain); n=len(s.wire); self.assertFalse(s.respond(m,'WILCO')); self.assertEqual(len(s.wire),n); self.assertEqual(m.status,'OPEN'); s.reset(); self.assertFalse(s.active)
    def test_end_pending(self):
        s=self.start(); s.inject(); m=s.messages[-1]; s.mark_read(m); self.assertTrue(s.disconnect()); self.assertEqual(s.state,'END PENDING'); self.assertFalse(s.respond(m,'WILCO')); self.assertTrue(s.finish()); self.assertEqual(s.state,'CLOSED'); self.assertFalse(s.active)
    def test_mixed_poll(self):
        with tempfile.TemporaryDirectory() as d:
            l=Link(lambda:None,root=Path(d)); l.active='TEST1'; s=ProtocolLabATC(l.receive); s.connect('KUSA','TEST1'); s.accept(True)
            s.ingest_poll('ok {DISPATCH telex {LOCAL TEST}} {KUSA cpdlc {/data2/999//NE/LOCAL TEST}} {OTHER something {UNKNOWN}}')
            self.assertEqual(l.history[-1]['body'],'LOCAL TEST'); self.assertEqual(s.messages[-1].body,'LOCAL TEST'); self.assertEqual(l.dispatcher.held[-1]['kind'],'SOMETHING'); self.assertEqual(l.active,'TEST1')
    def test_ui(self):
        svc=ProtocolLabATC(); sess=Session(lambda:None,link=Fake(),atc_service=svc); sess.menu(); sess.key(3); c=sess.cdu; a=c.atc; c.link.active=False
        c.scratch='KUSA'; sess.key(1); c.scratch='TEST1'; sess.key(2); sess.key(7); self.assertEqual(svc.state,'LOGON PENDING'); sess.key(8); self.assertTrue(svc.active)
        sess.key(6); sess.key(3); sess.key(8); sess.key(4); sess.render(); sess.key(7); self.assertEqual(a.selected.body,'LOCAL TEST QUESTION. CONFIRM TEST CONDITION.'); self.assertEqual(a.response_keys()[11],'NEGATIVE'); sess.key(11); sess.key(11); self.assertEqual(a.selected.status,'NEGATIVE')
        sess.key(12); sess.key(6); sess.key(5); sess.key(7); sess.key(11); self.assertEqual(svc.state,'END PENDING'); sess.key(8); self.assertEqual(svc.state,'CLOSED')
