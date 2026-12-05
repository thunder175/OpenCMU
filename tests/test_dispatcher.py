"""Synthetic mixed-message batches only; never open a network connection."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from opencmu.core.session import Session
from opencmu.services.hoppie import Link, ProtocolError, parse_response
from opencmu.services.dispatcher import MessageDispatcher


class DispatcherTests(unittest.TestCase):
    def test_mixed_poll_and_local_isolation(self):
        async def scenario(root):
            calls = []
            def exchange(code, owner, kind, peer, body):
                calls.append(kind)
                if kind == 'poll':
                    return parse_response('ok {TESTPAL telex {HELLO}} {MOCK cpdlc {LOCAL TEST PLACEHOLDER}} {MOCK future {UNSUPPORTED}} {SERVER info {MOCK WX}}', 'poll')
                return []
            link = Link(lambda: None, root=root, exchange=exchange, credential='FAKE-KEY')
            link.mode = 'live'
            session = Session(lambda: None, link=link)
            atc = session.cdu.atc.service
            self.assertTrue(atc.connect('DEMO', 'TEST123'))
            local_before = list(atc.messages)
            await link.execute('connect', ('TEST123',))
            link.last_request = 0
            await link.execute('poll', ())
            self.assertEqual(calls, ['ping', 'poll'])
            self.assertEqual([m['kind'] for m in link.history], ['TELEX', 'INFO'])
            self.assertEqual([m['kind'] for m in link.dispatcher.held], ['CPDLC', 'FUTURE'])
            self.assertEqual(local_before, atc.messages)
            self.assertTrue(atc.request('LOCAL CHECK'))
            self.assertEqual(calls, ['ping', 'poll'])
            with self.assertRaises(ProtocolError):
                await link.request('cpdlc', 'MOCK', 'LOCAL TEST')
            self.assertEqual(calls, ['ping', 'poll'])
            self.assertNotIn('FAKE-KEY', (root/'unhandled_network.json').read_text())
            self.assertEqual(Link(lambda:None, root=root).dispatcher.held, link.dispatcher.held)
        with tempfile.TemporaryDirectory() as d:
            asyncio.run(scenario(Path(d)))

    def test_case_normalization_and_order(self):
        with tempfile.TemporaryDirectory() as d:
            seen=[]; route=MessageDispatcher(d, lambda *a: seen.append(a))
            self.assertEqual(route.dispatch([('A','telex','ONE'),('B','CPDLC','TWO'),('C','info','THREE')],owner='TEST',mode='live'),(2,1))
            self.assertEqual([r[3] for r in seen],['ONE','THREE'])
            self.assertEqual(route.held[0]['body'],'TWO')
            self.assertEqual(route.held[0]['owner'],'TEST')

    def test_corrupt_inbox_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'unhandled_network.json'; p.write_text('bad json')
            seen=[]; route=MessageDispatcher(d,lambda *a:seen.append(a))
            route.dispatch([('A','cpdlc','TEST'),('B','telex','HELLO')],owner='TEST',mode='live')
            self.assertTrue(route.storage_error)
            self.assertEqual(p.read_text(),'bad json')
            self.assertEqual(len(route.held),1)
            self.assertEqual(len(seen),1)

    def test_bounded_storage(self):
        with tempfile.TemporaryDirectory() as d:
            route=MessageDispatcher(d,lambda *a:None)
            route.dispatch([('A','unknown',str(i)) for i in range(210)],owner='TEST',mode='live')
            self.assertEqual(len(route.held),200)
            self.assertEqual(route.held[0]['body'],'10')
            self.assertEqual(json.loads(route.path.read_text()),route.held)

if __name__ == '__main__': unittest.main()
