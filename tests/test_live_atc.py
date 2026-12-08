"""No network access; all external CPDLC exchanges use a fixture."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
from opencmu.services.hoppie import Link, ProtocolError, parse_response
from opencmu.services.live_atc import LiveATC
from opencmu.services.cpdlc_codec import decode
from opencmu.core.session import Session

class LiveTrialTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.calls=[]; self.failures={}; self.poll=[]
        def exchange(key,owner,kind,peer,body):
            self.assertEqual(key,'FAKE-KEY'); self.calls.append((owner,kind,peer,body))
            if kind in self.failures:
                raise self.failures[kind]
            if kind == 'inforeq':
                return [('SERVER', 'INFO', 'MOCK WEATHER')]
            return list(self.poll) if kind=='poll' else []
        self.link=Link(lambda:None,root=Path(self.tmp.name),exchange=exchange,credential='FAKE-KEY'); self.link.mode='live'
        self.svc=LiveATC(self.link,'TESTPEER'); self.link.active='TEST1'; self.link.status='LINK READY'
        self.task=asyncio.create_task(self.link.run())
    async def asyncTearDown(self):
        self.task.cancel(); await asyncio.gather(self.task,return_exceptions=True)
    async def drain(self):
        for _ in range(200):
            if not self.link.busy: return
            await asyncio.sleep(.005)
        self.fail('queue stalled')
    async def transmit(self):
        self.link.last_request=0; await self.drain()
    async def start(self):
        self.assertTrue(self.svc.connect('TESTPEER','TEST1')); self.assertEqual(self.svc.state,'LOGON SENDING'); await self.transmit()
        self.assertEqual(self.svc.state,'LOGON RELAYED'); self.assertFalse(self.svc.active)
        self.assertEqual(self.svc.messages[-1].status, 'RELAYED')
        self.assertFalse(self.svc.confirm_peer_closed())
        self.assertEqual(decode(self.calls[-1][3]).body,'REQUEST LOGON')
        self.assertEqual(self.link.submit('disconnect'),'END ATC SESSION FIRST')
        self.link.receive([('TESTPEER','cpdlc','/data2/12/1/NE/LOGON ACCEPTED')]); self.assertTrue(self.svc.active)
    async def test_live_workflow(self):
        await self.start(); self.poll=[('TESTPEER','cpdlc','/data2/13//WU/LOCAL TEST'),('DISPATCH','telex','HELLO'),('OTHER','cpdlc','/data2/14//WU/OTHER')]
        self.link.last_request=0; self.assertEqual(self.link.submit('poll'),''); await self.drain()
        self.assertEqual(self.link.history[-1]['body'],'HELLO'); self.assertEqual(self.link.dispatcher.held[-1]['peer'],'OTHER')
        m=self.svc.messages[-1]; self.assertFalse(self.svc.respond(m,'WILCO')); self.svc.mark_read(m)
        self.link.last_request=0; self.assertTrue(self.svc.respond(m,'WILCO')); self.assertEqual(m.status,'SENDING'); self.assertFalse(self.svc.respond(m,'WILCO')); await self.drain()
        p=decode(self.calls[-1][3]); self.assertEqual((p.mrn,p.ra,p.body),(13,'N','WILCO')); self.assertEqual(m.status,'RELAYED')
        self.assertEqual(self.svc.messages[-1].status, 'RELAYED')
        n=len(self.svc.messages); self.link.receive(self.poll[:1]); self.assertEqual(len(self.svc.messages),n); self.assertEqual(self.svc.duplicates,1)
        self.link.last_request=0; self.assertTrue(self.svc.disconnect()); await self.drain(); self.assertEqual(self.svc.state,'END RELAYED'); self.assertEqual(self.link.active,'TEST1'); self.assertEqual(decode(self.calls[-1][3]).body,'LOGOFF')
        self.assertEqual(self.link.submit('disconnect'), 'END ATC SESSION FIRST')
        self.assertFalse(self.svc.disconnect())
        self.assertTrue(self.svc.confirm_peer_closed())
        self.assertEqual(self.svc.state, 'PEER CLOSED')
        self.assertEqual(self.link.submit('disconnect'), '')
    async def test_invalid_reply_and_isolation(self):
        self.assertFalse(self.svc.connect('KUSA','TEST1')); self.assertFalse(self.svc.connect('TESTPEER','WRONG'))
        self.assertTrue(self.svc.connect('TESTPEER','TEST1')); await self.transmit()
        self.link.receive([('OTHER','cpdlc','/data2/1/1/NE/LOGON ACCEPTED'),('TESTPEER','cpdlc','/data2/2/99/NE/LOGON ACCEPTED')]); self.assertFalse(self.svc.active); self.assertEqual(len(self.link.dispatcher.held),2)
        self.link.receive([('TESTPEER','cpdlc','/data2/3/1/NE/LOGON REJECTED')]); self.assertEqual(self.svc.state,'REJECTED')
        self.assertFalse(self.svc.connect('TESTPEER','TEST1')); self.assertFalse(self.svc.inject()); self.assertFalse(self.svc.request('TEST')); self.assertEqual(len(self.calls),1)
    async def test_uncertain_and_acars_preserved(self):
        await self.start(); self.link.receive([('TESTPEER','cpdlc','/data2/13//AN/TEST')]); m=self.svc.messages[-1]; self.svc.mark_read(m)
        self.failures['cpdlc'] = TimeoutError()
        self.link.last_request=0; self.assertTrue(self.svc.respond(m,'AFFIRM')); await self.drain(); self.assertEqual(m.status,'UNKNOWN'); self.assertTrue(self.svc.uncertain); self.assertEqual(self.link.active,'TEST1'); self.assertFalse(self.svc.respond(m,'AFFIRM'))
        self.assertEqual(self.svc.state, 'UNCERTAIN')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.link.submit('weather', 'metar', 'KSBD'), '')
        await self.transmit()
        self.assertEqual(self.link.history[-1]['body'], 'MOCK WEATHER')
        self.assertTrue(self.svc.reset())
        self.assertEqual(self.svc.state, 'LOCAL CLOSED')
        self.assertFalse(self.svc.active)
    async def test_handoff_and_link_loss(self):
        await self.start(); self.link.status='LINK DEGRADED'; self.assertFalse(self.svc.online); self.link.status='CONNECTED'
        self.link.receive([('TESTPEER','cpdlc','/data2/13//NE/HANDOVER @OTHER')]); self.assertEqual(self.svc.state,'REVIEW REQUIRED'); self.assertFalse(self.svc.active); self.assertFalse(self.svc.disconnect()); self.assertEqual(len(self.calls),1)
    async def test_ui(self):
        sess=Session(lambda:None,link=self.link,atc_service=self.svc); sess.menu(); sess.cdu.fields['flight']='TEST1'; sess.key(3); a=sess.cdu.atc
        sess.key(7); await self.transmit(); self.link.receive([('TESTPEER','cpdlc','/data2/12/1/NE/LOGON ACCEPTED')]); sess.key(6); self.assertEqual(a.screen,'INDEX'); sess.key(3); self.assertEqual(a.screen,'INDEX'); sess.key(11); self.assertEqual(len(self.calls),1)
        self.link.receive([('TESTPEER','cpdlc','/data2/13//R/LOCAL TEST')])
        sess.key(4); sess.render(); sess.key(7)
        self.assertEqual(a.selected.body, 'LOCAL TEST')
        sess.key(11); sess.key(11)
        self.assertEqual(a.screen, 'UPLINK')
        self.assertEqual(a.selected.status, 'OPEN')
        self.assertEqual(len(self.calls), 1)
        sess.key(11); sess.render()
        self.link.last_request = 0
        sess.key(11); await self.drain()
        self.assertEqual(a.selected.status, 'RELAYED')

    async def test_connection_reset_revokes_selected_response_across_reconnects(self):
        await self.start()
        uplink = ('TESTPEER', 'cpdlc', '/data2/13//WU/LOCAL TEST')
        self.link.receive([uplink])
        session = Session(lambda: None, link=self.link, atc_service=self.svc)
        session.menu()
        session.key(3)
        session.render()
        session.key(7)
        session.key(11)
        page = session.cdu.atc
        self.assertEqual(page.screen, 'VERIFY RESPONSE')
        old_message = page.selected

        self.failures['poll'] = ProtocolError('HOPPIE AUTH FAILED')
        self.assertEqual(self.link.submit('poll'), '')
        await self.transmit()
        self.assertEqual(self.link.active, '')
        self.assertIsNone(self.link.next_poll)
        self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        self.assertFalse(self.svc.active)
        self.assertEqual(old_message.status, 'STALE')
        self.assertEqual(self.svc.service_availability, 'UNKNOWN')
        self.assertFalse(self.svc.disconnect())
        self.assertFalse(self.svc.confirm_peer_closed())
        self.assertTrue(self.svc.locked)
        del self.failures['poll']

        # The first reconnect uses the same callsign. Even its queued logon
        # reply and a new uplink cannot re-arm the old trial session.
        self.assertEqual(self.link.submit('connect', 'TEST1'), '')
        await self.transmit()
        self.poll = [('TESTPEER', 'cpdlc', '/data2/14/1/NE/LOGON ACCEPTED'),
                     uplink, ('TESTPEER', 'cpdlc', '/data2/15//WU/NEW UPLINK')]
        self.assertEqual(self.link.submit('poll'), '')
        await self.transmit()
        self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        self.assertEqual(len(self.link.dispatcher.held), 3)
        self.assertFalse(self.svc.respond(old_message, 'WILCO'))
        session.key(11)
        self.assertEqual(page.screen, 'UPLINK')
        self.assertEqual(old_message.status, 'STALE')
        self.assertEqual(self.link.submit('telex', 'DISPATCH', 'MOCK TEXT'), '')
        await self.transmit()
        self.assertEqual(self.link.history[-1]['body'], 'MOCK TEXT')

        self.failures['poll'] = ProtocolError('CALLSIGN IN USE')
        self.assertEqual(self.link.submit('poll'), '')
        await self.transmit()
        self.assertEqual(self.link.submit('connect', 'TEST2'), '')
        await self.transmit()
        self.assertFalse(self.svc.respond(old_message, 'WILCO'))
        self.assertTrue(self.svc.reset())
        self.assertEqual(self.svc.state, 'LOCAL CLOSED')
        self.assertFalse(self.svc.connect('TESTPEER', 'TEST2'))
        self.assertEqual([call[1] for call in self.calls].count('cpdlc'), 1)

    async def test_connection_reset_while_logon_awaits_peer(self):
        self.assertTrue(self.svc.connect('TESTPEER', 'TEST1'))
        await self.transmit()
        self.failures['poll'] = ProtocolError('SET HOPPIE CODE')
        self.assertEqual(self.link.submit('poll'), '')
        await self.transmit()
        self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        self.assertEqual(self.link.submit('connect', 'TEST1'), '')
        await self.transmit()
        reply = ('TESTPEER', 'cpdlc', '/data2/12/1/NE/LOGON ACCEPTED')
        self.link.receive([reply])
        self.assertFalse(self.svc.active)
        self.assertEqual(self.link.dispatcher.held[-1]['body'], reply[2])

    async def test_logon_acceptance_and_service_evidence(self):
        await self.start()
        self.assertEqual(self.svc.state, 'LOGON ACCEPTED')
        self.assertEqual(self.svc.service_availability, 'UNKNOWN')
        self.assertFalse(self.svc.responses_enabled)
        self.link.receive([('TESTPEER', 'cpdlc', '/data2/13//NE/INFORMATION'),
                           ('TESTPEER', 'cpdlc', '/data2/14/1/WU/REFERENCED PACKET')])
        self.assertEqual(self.svc.service_availability, 'UNKNOWN')
        self.link.receive([('TESTPEER', 'cpdlc', '/data2/15//WU/LOCAL TEST')])
        message = self.svc.messages[-1]
        self.svc.mark_read(message)
        self.assertTrue(self.svc.responses_enabled)
        self.link.receive([
            ('TESTPEER', 'cpdlc', '/data2/16//NE/PREVIOUS NOTICE: CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'),
            ('TESTPEER', 'cpdlc', '/data2/17//Y/CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'),
        ])
        self.assertEqual(self.svc.service_availability, 'AVAILABLE')
        self.assertIn(message, self.svc.pending)
        self.link.receive([
            ('TESTPEER', 'cpdlc', '/data2/18//NE/  cpdlc\tNot in USE@until\r\nfurther notification  '),
            ('TESTPEER', 'cpdlc', '/data2/19//WU/LATER UPLINK'),
        ])
        self.assertEqual(self.svc.state, 'LOGON ACCEPTED')
        self.assertEqual(self.svc.service_availability, 'UNAVAILABLE')
        self.assertEqual(message.status, 'STALE')
        self.assertFalse(self.svc.pending)
        self.assertFalse(self.svc.respond(message, 'WILCO'))
        self.assertFalse(self.svc.messages[-1].response_required)

    async def test_conflicting_min_revokes_queued_controlled_peer_reply(self):
        await self.start()
        uplink = ('TESTPEER', 'cpdlc', '/data2/13//WU/ORIGINAL SIMULATION UPLINK')
        self.link.receive([uplink, uplink])
        self.assertEqual(self.svc.duplicates, 1)
        message = self.svc.pending[0]
        self.svc.mark_read(message)
        self.assertTrue(self.svc.respond(message, 'WILCO'))
        self.link.receive([('TESTPEER', 'cpdlc', '/data2/13//WU/CONFLICTING SIMULATION UPLINK')])
        await self.transmit()
        self.assertEqual(message.status, 'CONFLICT')
        self.assertEqual(self.svc.messages[-1].status, 'NOT SENT')
        self.assertFalse(self.svc.respond(message, 'WILCO'))
        self.assertEqual(len(self.calls), 1)

    async def test_poll_backoff_caps_and_resets_after_success(self):
        self.failures['poll'] = TimeoutError()
        with patch('opencmu.services.hoppie.random.uniform', side_effect=lambda low, high: low) as delay:
            for expected in ((45, 75), (90, 150), (180, 300), (360, 600), (360, 600)):
                self.assertEqual(self.link.submit('poll'), '')
                await self.transmit()
                self.assertEqual(delay.call_args.args, expected)
                self.assertEqual(self.link.status, 'LINK DEGRADED')
                self.assertEqual(self.link.active, 'TEST1')
            del self.failures['poll']
            self.assertEqual(self.link.submit('poll'), '')
            await self.transmit()
            self.assertEqual(delay.call_args.args, (45, 75))
            self.assertEqual(self.link.status, 'CONNECTED')
            self.failures['poll'] = ProtocolError('SERVER REJECTED')
            self.assertEqual(self.link.submit('poll'), '')
            await self.transmit()
            self.assertEqual(delay.call_args.args, (45, 75))
            self.assertEqual(self.link.status, 'LINK DEGRADED')

    async def test_explicit_relay_rejections_stop_polling(self):
        for raw, reason in (('error {Invalid logon code}', 'HOPPIE AUTH FAILED'),
                            ('error {Callsign already in use}', 'CALLSIGN IN USE')):
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ProtocolError, reason) as rejected:
                    parse_response(raw, 'poll')
                self.link.active = 'TEST1'
                self.failures['poll'] = rejected.exception
                self.assertEqual(self.link.submit('poll'), '')
                await self.transmit()
                self.assertEqual(self.link.error, reason)
                self.assertIsNone(self.link.next_poll)
                self.assertEqual(self.link.active, '')

    async def test_poll_timeout_revokes_live_dialogues_without_reconnecting_acars(self):
        await self.start()
        uplink = ('TESTPEER', 'cpdlc', '/data2/13//WU/OLD SIMULATION UPLINK')
        self.link.receive([uplink])
        message = self.svc.pending[0]
        epoch = self.link.connection_epoch
        self.failures['poll'] = TimeoutError()
        self.assertFalse(self.link.submit('poll'))
        await self.transmit()
        self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        self.assertEqual(message.status, 'STALE')
        self.assertEqual(self.link.status, 'LINK DEGRADED')
        del self.failures['poll']
        self.poll = [uplink, ('DISPATCH', 'telex', 'SIM ACARS STILL AVAILABLE')]
        self.assertFalse(self.link.submit('poll'))
        await self.transmit()
        self.assertEqual(self.link.status, 'CONNECTED')
        self.assertIs(self.link.connection_epoch, epoch)
        self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        self.assertFalse(self.svc.respond(message, 'WILCO'))
        self.assertEqual(self.link.history[-1]['body'], 'SIM ACARS STILL AVAILABLE')
        self.assertEqual([call[1] for call in self.calls], ['cpdlc', 'poll', 'poll'])

    async def test_late_relay_callback_does_not_rearm_dialogue_after_reset(self):
        await self.start()
        self.link.receive([('TESTPEER', 'cpdlc', '/data2/13//WU/SIM STANDBY TEST')])
        message = self.svc.pending[0]
        self.svc.mark_read(message)
        submitted, release = asyncio.Event(), Event()
        loop = asyncio.get_running_loop()
        exchange = self.link.exchange

        def delayed_exchange(*args):
            loop.call_soon_threadsafe(submitted.set)
            if not release.wait(2):
                raise TimeoutError()
            return exchange(*args)

        self.link.exchange = delayed_exchange
        self.link.last_request = 0
        self.assertTrue(self.svc.respond(message, 'STANDBY'))
        try:
            await asyncio.wait_for(submitted.wait(), 1)
            self.link.clear_connection()
            self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        finally:
            release.set()
        await self.drain()
        self.assertEqual(message.status, 'STALE')
        self.assertEqual(self.svc.messages[-1].status, 'UNKNOWN')
        self.assertEqual(self.svc.state, 'RECOVERY REQUIRED')
        self.assertFalse(self.svc.responses_enabled)
        self.assertEqual([decode(call[3]).body for call in self.calls], ['REQUEST LOGON', 'STANDBY'])

    async def test_logoff_timeout_requires_local_recovery(self):
        await self.start()
        self.failures['cpdlc'] = TimeoutError()
        self.assertTrue(self.svc.disconnect())
        self.assertEqual(self.svc.state, 'END SENDING')
        await self.transmit()
        self.assertEqual(self.svc.state, 'UNCERTAIN')
        self.assertEqual(self.svc.messages[-1].status, 'UNKNOWN')
        self.assertFalse(self.svc.confirm_peer_closed())
        self.assertFalse(self.svc.disconnect())
        self.assertTrue(self.svc.reset())
        self.assertEqual(self.svc.state, 'LOCAL CLOSED')
        self.assertEqual(len(self.calls), 2)
