import unittest
from dataclasses import replace
from opencmu.services.mock_atc import MockNetworkATC, MockServer
from opencmu.core.session import Session
from tests.test_core import Fake


class MockTransportTests(unittest.TestCase):
    def setUp(self):
        self.server = MockServer()
        self.client = MockNetworkATC(self.server)
        self.assertTrue(self.client.connect('DEMO','TEST1'))
        self.client.mark_read(self.client.messages[0])

    def test_duplicate_and_conflicting_message(self):
        c=self.client; c.inject(); m=c.messages[-1]; count=len(c.messages)
        self.assertTrue(c.replay()); self.assertEqual(c.duplicates,1)
        self.assertEqual(len(c.messages),count)
        self.assertIs(c.messages[-1],m)
        self.server.queue.append(replace(c.last_envelope,body='CONFLICT'))
        self.assertTrue(c.pump()); self.assertEqual(c.rejected,1)
        self.assertEqual(len(c.messages),count)

    def test_reject_other_session_station_and_flight(self):
        c=self.client; c.inject(); e=c.last_envelope; count=len(c.messages)
        self.server.queue.extend([replace(e,session=99),replace(e,station='OTHER'),replace(e,flight='OTHER')])
        c.pump(); self.assertEqual(c.rejected,3); self.assertEqual(len(c.messages),count)

    def test_outage_recovery_and_queue(self):
        c=self.client; c.inject(); m=c.messages[-1]; c.mark_read(m)
        c.toggle_link(); self.assertTrue(c.active)
        self.assertFalse(c.respond(m,'WILCO')); self.assertEqual(m.status,'OPEN')
        self.assertFalse(c.disconnect()); self.assertTrue(c.active)
        count=len(c.messages); c.inject('info'); self.assertEqual(len(c.messages),count)
        self.assertTrue(c.toggle_link()); self.assertEqual(len(c.messages),count+1)
        self.assertTrue(c.respond(m,'WILCO')); self.assertEqual(m.status,'WILCO')
        self.assertTrue(c.disconnect()); self.assertFalse(c.active)

    def test_lost_ack_retry_and_correlation(self):
        c=self.client; c.inject(); m=c.messages[-1]; c.mark_read(m); c.inject(); other=c.messages[-1]; c.mark_read(other)
        self.server.lose_next_reply=True
        self.assertFalse(c.respond(m,'STANDBY')); self.assertEqual(m.status,'OPEN')
        self.assertEqual(self.server.responses,{c.remote_ids[m.ident]:'STANDBY'})
        self.assertFalse(c.respond(other,'WILCO')); self.assertFalse(c.respond(m,'UNABLE'))
        self.assertTrue(c.respond(m,'STANDBY')); self.assertEqual(m.status,'STANDBY')
        self.assertTrue(c.respond(m,'WILCO')); self.assertFalse(c.respond(m,'WILCO'))
        self.assertEqual(other.status,'OPEN')
        self.assertEqual(len([x for x in c.messages if x.direction=='TX']),2)

    def test_old_session_cannot_respond(self):
        c=self.client; c.inject(); old=c.messages[-1]; e=c.last_envelope
        c.disconnect(); c.connect('DEMO','TEST2'); count=len(c.messages)
        self.server.queue.append(e); c.pump()
        self.assertEqual(len(c.messages),count); self.assertFalse(c.respond(old,'WILCO'))
        self.assertEqual(old.status,'CLOSED')

    def test_free_text_and_independent_acars(self):
        c=self.client; link=Fake(); link.active=True
        s=Session(lambda:None,link=link,atc_service=c)
        c.toggle_link(); self.assertFalse(c.request('LOCAL TEST')); self.assertTrue(link.active)
        c.toggle_link(); self.assertTrue(c.request('LOCAL TEST'))
        self.assertEqual(list(self.server.requests.values()),['LOCAL TEST'])
        c.disconnect(); self.assertTrue(link.active)
        self.assertEqual(len([m for m in c.messages if m.direction=='TX']),1)

    def test_only_demo_station(self):
        c=self.client; c.disconnect()
        self.assertFalse(c.connect('KUSA','TEST1')); self.assertFalse(c.active)

if __name__=='__main__': unittest.main()
