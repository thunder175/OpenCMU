"""Unified CPDLC over a fixture exchange. No external traffic."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opencmu.core.session import Session
from opencmu.services.cpdlc_codec import Packet, decode
from opencmu.services.hoppie import Link, ProtocolError, parse_response
from opencmu.services.live_atc import LiveATC
from opencmu.services.structured_atc import live_request_body


class LiveSimulationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.packets = []
        self.poll_data = 'ok'
        self.fail_send = False
        self.link = Link(lambda: None, root=Path(folder.name), exchange=self.exchange, credential='FIXTURE')
        self.link.mode = 'live'
        self.link.active, self.link.status = 'TEST42', 'LINK READY'
        self.atc = LiveATC.from_config(self.link, {'profile': 'live-sim'})
        self.session = Session(lambda: None, link=self.link, atc_service=self.atc, external_weather=False)
        self.cdu = self.session.cdu
        self.cdu.fields['flight'] = 'TEST42'
        self.pages = self.cdu.atc
        self.task = asyncio.create_task(self.link.run())
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    def exchange(self, code, flight, kind, station, body):
        self.assertEqual((code, flight), ('FIXTURE', 'TEST42'))
        if kind == 'cpdlc':
            self.packets.append((station, decode(body)))
            if self.fail_send:
                raise TimeoutError()
        return parse_response(self.poll_data if kind == 'poll' else 'ok', kind)

    async def drain(self):
        self.link.last_request = 0
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)

    async def poll(self, *messages):
        self.poll_data = 'ok ' + ' '.join(f'{{{station} cpdlc {{{packet}}}}}' for station, packet in messages)
        self.assertEqual(self.link.submit('poll'), '')
        await self.drain()

    async def logon(self, station='SIMA'):
        self.assertTrue(self.atc.connect(station, 'TEST42'))
        await self.drain()
        await self.poll((station, f'/data2/11/{self.atc.logon_id}/NE/LOGON ACCEPTED'))
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')

    async def test_fixture_catalog_cannot_reach_live_transport(self):
        from opencmu.services.structured_atc import CATALOG
        await self.logon()
        for element in CATALOG.values():
            if not element.live:
                for value in ('', '300', 'L20'):
                    self.assertIsNone(self.atc.prepare_request(element.identifier, value))
        self.assertEqual(len(self.packets), 1)
        self.assertTrue(self.link.actions.empty())

    async def test_prepared_request_is_bound_to_reviewed_peer(self):
        await self.logon()
        draft = self.atc.prepare_request('SPEED', '250')
        self.atc.peer = 'SIMB'
        self.assertFalse(self.atc.submit_request(draft))
        self.assertEqual(len(self.packets), 1)

    def test_independently_supported_request_forms_are_bounded(self):
        for kind, value, expected in (
            ('ALTITUDE', 'FL350', 'REQUEST FL350'),
            ('SPEED', '250', 'REQUEST 250K'),
            ('SPEED', 'M.78', 'REQUEST M.78'),
            ('ROUTE', 'ARTIP', 'REQUEST DIRECT TO ARTIP'),
            ('ALTITUDE', '12000', None),
            ('ROUTE', 'ARTIP DOVIL', None),
            ('ROUTE', 'FIX/ABC', None),
            ('VOICE', '', None),
        ):
            with self.subTest(kind=kind, value=value):
                self.assertEqual(live_request_body(kind, value), expected)

    async def test_operational_pages_follow_kusa_state_without_sticky_notices(self):
        def rows():
            cells = json.loads(self.session.render())['Data']
            text = ''.join(cell[0] if cell else ' ' for cell in cells)
            return [text[row:row+24].strip() for row in range(0, len(text), 24)]

        self.session.select(2)
        self.cdu.go('STATUS')
        self.assertEqual(rows()[3], 'LINK STATE')
        self.assertNotIn('NETWORK MODE', rows())
        self.assertNotIn('OFFLINE FIXTURE', ' '.join(rows()))
        self.link.error = 'TLS VERIFY ERROR'
        self.assertEqual(rows()[13], 'SECURE LINK ERROR')
        self.link.error = ''
        self.session.select(1)
        self.cdu.scratch = 'KUSA'
        self.session.key(1)
        self.session.key(7)
        self.session.render()
        self.session.key(11)
        self.assertIn('LOGON SENDING', rows()[10])
        self.assertEqual(rows()[13], '')
        await self.drain()
        self.assertIn('LOGON RELAYED', rows()[10])
        await self.poll(('KUSA', '/data2/11/1/NE/LOGON ACCEPTED'),
                        ('KUSA', '/data2/12//NE/CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'))
        for enabled in (False, True):
            self.cdu.config.diagnostic_mode = enabled
            frame = rows()
            self.assertIn('KUSA', frame[2])
            self.assertEqual(frame[6], '----')
            self.assertIn('UNAVAILABLE', frame[8])
            self.assertIn('LOGON ACCEPTED', frame[10])
            self.assertIn('NEW MSG LOG>', frame[12])
            self.assertEqual(frame[13], '')
            self.assertNotIn('LIVE SIMULATION', ' '.join(frame))
        await self.poll(('KUSA', '/data2/13//NE/ATC COMMS ESTABLISHED.'))
        self.assertTrue(rows()[8].startswith('AVAILABLE'))
        self.assertEqual(rows()[6], '----')
        self.session.key(7)
        self.session.render()
        self.session.key(11)
        self.assertIn('END SENDING', rows()[10])
        await self.drain()
        self.assertIn('END RELAYED', rows()[10])
        self.assertEqual(rows()[13], '')

    async def test_confirmed_request_and_reply_dialogue(self):
        self.session.select(1)
        self.cdu.scratch = 'SIMA'
        self.session.key(1)
        self.session.key(7)
        self.session.key(11)  # Before the confirmation frame has rendered.
        self.assertEqual(self.packets, [])
        self.session.render()
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.packets, [('SIMA', Packet(1, None, 'Y', 'REQUEST LOGON'))])
        await self.poll(('SIMB', '/data2/11/1/NE/LOGON ACCEPTED'),
                        ('SIMA', '/data2/11/99/NE/LOGON ACCEPTED'))
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        await self.poll(('SIMA', '/data2/11/1/NE/LOGON ACCEPTED'))
        self.pages.go('INDEX')
        self.session.key(2)
        self.session.key(1)
        self.cdu.scratch = 'FL350'
        self.session.key(1)
        self.session.key(11)
        self.assertEqual(self.pages.screen, 'VERIFY REQUEST')
        self.session.key(11)
        self.assertEqual(len(self.packets), 1)
        self.session.render()
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.packets[-1], ('SIMA', Packet(2, None, 'Y', 'REQUEST FL350')))
        request = self.atc.requests[2]
        self.assertEqual(request.status, 'PENDING')
        self.assertFalse(self.atc.request_ready)
        self.assertFalse(self.atc.can_end)
        await self.poll(('SIMA', '/data2/12/99/NE/UNABLE'),
                        ('SIMB', '/data2/12/2/NE/UNABLE'),
                        ('SIMA', '/data2/12/2/NE/STANDBY'))
        self.assertEqual(request.status, 'STANDBY')
        self.assertEqual(len(self.link.dispatcher.held), 4)
        clearance = 'SIMA', '/data2/13/2/WU/CLIMB TO AND MAINTAIN FL350'
        await self.poll(clearance, clearance, ('SIMA', '/data2/14/2/NE/STANDBY'))
        message = self.atc.dialogues[13]
        self.assertEqual(request.status, 'REPLY OPEN')
        self.assertEqual(self.atc.duplicates, 1)
        self.assertFalse(self.atc.respond(message, 'WILCO'))
        self.pages.open(message)
        self.session.render()
        self.session.key(11)
        self.session.render()
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.packets[-1], ('SIMA', Packet(3, 13, 'N', 'WILCO')))
        self.assertEqual(request.status, 'ANSWERED')
        await self.poll(clearance)
        self.assertEqual(self.atc.duplicates, 2)
        self.assertFalse(self.atc.respond(message, 'WILCO'))

    async def test_hoppie_direct_to_information_remains_pending(self):
        await self.logon()
        draft = self.atc.prepare_request('ROUTE', 'POROT')
        self.assertTrue(self.atc.submit_request(draft))
        await self.drain()
        await self.poll(('SIMA', '/data2/57//NE/CLEARED DIRECT TO POROT'))
        reply = self.atc.messages[-1]
        self.assertEqual((self.atc.requests[2].status, reply.status), ('PENDING', 'INFO'))
        self.assertFalse(reply.response_required)

    async def test_unreferenced_uplinks_and_revisited_station(self):
        await self.logon()
        uplink = ('SIMA', '/data2/12//WU/BENIGN STATION UPLINK')
        await self.poll(uplink, ('SIMA', '/data2/13//Y/UNSUPPORTED COMMAND'))
        message = self.atc.dialogues[12]
        self.assertEqual(self.atc.messages[-1].status, 'UNSUPPORTED')
        self.atc.mark_read(message)
        self.assertTrue(self.atc.respond(message, 'UNABLE'))
        await self.drain()
        self.assertTrue(self.atc.disconnect())
        await self.drain()
        self.assertEqual(self.atc.state, 'END RELAYED')
        self.assertFalse(self.atc.can_confirm_closure)
        await self.logon()
        await self.poll(uplink, ('SIMA', '/data2/13/1/WU/OLD SESSION REFERENCE'),
                        ('SIMA', '/data2/12//WU/NEW STATION UPLINK'))
        self.assertEqual([msg.body for msg in self.atc.pending], ['NEW STATION UPLINK'])
        self.assertEqual(len(self.link.dispatcher.held), 2)
        self.assertIn(message, self.atc.archive)

    async def test_kusa_service_lifecycle_and_message_ids_beyond_trial_limit(self):
        self.atc.next_min = 64
        await self.logon('KUSA')
        self.assertEqual(self.packets[-1], ('KUSA', Packet(64, None, 'Y', 'REQUEST LOGON')))
        self.assertFalse(self.atc.request_ready)  # Hub logon and staffed service are separate.
        await self.poll(('KUSA', '/data2/12//NE/CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'),
                        ('SIMA', '/data2/13//NE/ATC COMMS ESTABLISHED. CPDLC SERVICES AVAILABLE.'))
        self.assertFalse(self.atc.request_ready)
        await self.poll(('KUSA', '/data2/13//NE/ATC COMMS ESTABLISHED.@_@CPDLC SERVICES AVAILABLE.'))
        self.assertTrue(self.atc.request_ready)
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ROUTE', 'ARTIP')))
        await self.drain()
        self.assertEqual(self.packets[-1], ('KUSA', Packet(65, None, 'Y', 'REQUEST DIRECT TO ARTIP')))
        await self.poll(('KUSA', '/data2/14/65/NE/UNABLE. REVERT TO VOICE.'))
        self.assertEqual(self.atc.requests[65].status, 'UNABLE')
        await self.poll(('KUSA', '/data2/15//NE/ATC COMMS TERMINATED.'))
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.assertEqual(self.atc.service_availability, 'UNAVAILABLE')
        self.assertFalse(self.atc.request_ready)
        await self.poll(('KUSA', '/data2/16//NE/ATC COMMS ESTABLISHED.'))
        self.assertTrue(self.atc.request_ready)
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('SPEED', '250')))
        await self.drain()
        await self.poll(('KUSA', '/data2/17/66/NE/UNABLE. CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'))
        self.assertEqual(self.atc.requests[66].status, 'UNABLE')
        self.assertFalse(self.atc.request_ready)
        self.assertTrue(self.atc.can_end)

    async def test_kusa_coverage_denial_requires_the_pending_logon_reference(self):
        self.assertTrue(self.atc.connect('KUSA', 'TEST42'))
        await self.drain()
        await self.poll(('KUSA', '/data2/11//NE/OUTSIDE OF KUSA COVERAGE'))
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        await self.poll(('KUSA', '/data2/12/1/NE/OUTSIDE OF KUSA COVERAGE'))
        self.assertEqual(self.atc.state, 'LOGON REJECTED')
        self.assertFalse(self.atc.request_ready)

    async def test_correlated_proxy_voice_only_notice_disables_service(self):
        await self.logon()
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ROUTE', 'ARTIP')))
        await self.drain()
        await self.poll(('SIMA', '/data2/12/2/NE/UNABLE@_@CPDLC NOT IN USE. VOICE ONLY'))
        self.assertEqual(self.atc.requests[2].status, 'UNABLE')
        self.assertEqual(self.atc.service_availability, 'UNAVAILABLE')
        self.assertFalse(self.atc.request_ready)
        await self.poll(('SIMA', '/data2/13//NE/CPDLC NOW IN USE'))
        self.assertTrue(self.atc.request_ready)

    async def test_unavailability_during_pacing_cancels_queued_request(self):
        await self.logon()
        draft = self.atc.prepare_request('ROUTE', 'ARTIP')

        async def paced(_delay):
            self.link.receive([('SIMA', 'cpdlc', '/data2/12//NE/CPDLC NOT IN USE'),
                               ('SIMA', 'cpdlc', '/data2/13//NE/CPDLC NOW IN USE')])

        with patch('opencmu.services.hoppie.asyncio.sleep', side_effect=paced):
            self.assertTrue(self.atc.submit_request(draft))
            wake = asyncio.Event()
            self.link.wake = lambda: None if self.link.busy else wake.set()
            await asyncio.wait_for(wake.wait(), 1)
        self.assertEqual(len(self.packets), 1)
        self.assertEqual(self.atc.requests[2].status, 'NOT SENT')
        self.assertFalse(self.atc.submit_request(draft))

    async def test_conflicting_same_min_is_recorded_and_cancels_queued_response(self):
        await self.logon()
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('SPEED', '250')))
        await self.drain()
        await self.poll(('SIMA', '/data2/12/2/WU/MAINTAIN 250 KNOTS'))
        message = self.atc.dialogues[12]
        self.atc.mark_read(message)
        self.assertTrue(self.atc.respond(message, 'WILCO'))
        self.link.receive([('SIMA', 'cpdlc', '/data2/12/2/WU/MAINTAIN 220 KNOTS')])
        await self.drain()
        self.assertEqual(len(self.packets), 2)
        self.assertEqual(self.atc.requests[2].status, 'CONFLICT')
        self.assertEqual(message.status, 'CONFLICT')
        self.assertEqual(self.atc.messages[-1].body, 'MAINTAIN 220 KNOTS')
        self.assertEqual(self.atc.messages[-1].status, 'CONFLICT')
        self.assertEqual(self.atc.messages[-2].status, 'NOT SENT')
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')

    async def test_conflicting_different_min_during_pacing_is_reviewable_and_never_sent(self):
        await self.logon()
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ALTITUDE', 'FL350')))
        await self.drain()
        await self.poll(('SIMA', '/data2/12/2/WU/MAINTAIN FL350'))
        first = self.atc.dialogues[12]
        self.atc.mark_read(first)
        self.assertTrue(self.atc.respond(first, 'WILCO'))
        outgoing = self.atc.messages[-1]

        async def paced(_delay):
            self.link.receive([('SIMA', 'cpdlc', '/data2/13/2/WU/MAINTAIN FL310')])

        finished = asyncio.Event()
        self.link.wake = lambda: None if self.link.busy else finished.set()
        with patch('opencmu.services.hoppie.asyncio.sleep', side_effect=paced):
            await asyncio.wait_for(finished.wait(), 1)
        self.assertEqual(len(self.packets), 2)
        self.assertEqual(outgoing.status, 'NOT SENT')
        self.assertEqual(self.atc.requests[2].status, 'CONFLICT')
        self.assertEqual(first.status, 'CONFLICT')
        self.assertEqual(self.atc.messages[-1].status, 'CONFLICT')
        self.assertEqual(self.atc.messages[-1].body, 'MAINTAIN FL310')
        self.assertFalse(self.atc.responses_enabled)
        self.assertFalse(self.atc.can_end)
        self.assertTrue(self.atc.can_confirm_closure)

    async def test_correlated_denial_and_clearance_in_one_poll_are_conflicting(self):
        await self.logon()
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ALTITUDE', 'FL350')))
        await self.drain()
        await self.poll(('SIMA', '/data2/12/2/NE/UNABLE'), ('SIMA', '/data2/13/2/WU/MAINTAIN FL350'))
        self.assertEqual(self.atc.requests[2].status, 'CONFLICT')
        self.assertEqual([(msg.body, msg.status) for msg in self.atc.messages[-2:]],
                         [('UNABLE', 'CONFLICT'), ('MAINTAIN FL350', 'CONFLICT')])
        self.assertFalse(self.atc.can_end)
        self.assertEqual(len(self.packets), 2)

    async def test_busy_actions_leave_navigation_and_invalidate_end_confirmation(self):
        await self.logon()
        self.session.select(1)
        self.pages.go('LOGON')
        self.assertEqual(self.link.submit('poll'), '')
        self.assertNotIn('END>', self.display_text())
        self.session.key(7)
        self.assertEqual(self.pages.screen, 'LOGON')
        self.session.key(6)
        self.session.key(2)
        self.assertEqual(self.pages.screen, 'REQUEST')
        await self.drain()

        self.pages.go('LOGON')
        self.session.key(7)
        self.assertIn('CONFIRM>', self.display_text())
        self.assertEqual(self.link.submit('poll'), '')
        await self.drain()
        self.session.key(11)
        self.assertEqual(self.pages.screen, 'END VERIFY')
        self.assertEqual(len(self.packets), 1)
        self.assertIn('CONFIRM>', self.display_text())
        self.session.key(11)
        await self.drain()
        self.assertEqual([packet.body for _, packet in self.packets], ['REQUEST LOGON', 'LOGOFF'])

    async def test_busy_worker_keeps_response_review_but_disarms_send(self):
        await self.logon()
        await self.poll(('SIMA', '/data2/12//WU/TEST UPLINK'))
        self.session.select(1)
        self.pages.open(self.atc.messages[-1])
        self.assertEqual(self.link.submit('poll'), '')
        self.assertIn('WILCO>', self.display_text())
        self.session.key(11)
        self.assertEqual(self.pages.screen, 'VERIFY RESPONSE')
        self.assertNotIn('SEND>', self.display_text())
        self.session.key(11)
        self.assertEqual(len(self.packets), 1)
        await self.drain()
        self.session.key(11)
        self.assertIn('SEND>', self.display_text())
        self.assertEqual(self.link.submit('poll'), '')
        await self.drain()
        self.session.key(11)
        self.assertEqual(len(self.packets), 1)

    async def test_request_can_be_reviewed_while_busy_but_send_requires_fresh_frame(self):
        await self.logon()
        self.session.select(1)
        self.pages.go('INDEX')
        self.assertEqual(self.link.submit('poll'), '')
        self.session.key(2)
        self.session.key(1)
        self.cdu.scratch = 'FL350'
        self.session.key(1)
        self.session.key(11)
        self.assertEqual(self.pages.screen, 'VERIFY REQUEST')
        self.assertNotIn('SEND>', self.display_text())
        self.session.key(11)
        await self.drain()
        self.session.key(11)
        self.assertEqual(len(self.packets), 1)
        self.assertIn('SEND>', self.display_text())
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.packets[-1][1].body, 'REQUEST FL350')

    async def test_telex_confirmation_is_scoped_to_worker_activity(self):
        self.session.select(2)
        self.cdu.go('TELEX')
        self.cdu.recipients['TELEX'] = 'DISPATCH'
        self.cdu.drafts['TELEX'][0] = 'TEST MESSAGE'
        self.session.key(11)
        self.assertIn('CONFIRM*', self.display_text())
        self.assertEqual(self.link.submit('poll'), '')
        self.assertNotIn('CONFIRM*', self.display_text())
        await self.drain()
        self.session.key(11)
        self.assertFalse(self.link.busy)
        self.assertIn('CONFIRM*', self.display_text())
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.link.history[-1]['body'], 'TEST MESSAGE')
        self.assertEqual(self.cdu.drafts['TELEX'], [''] * 5)
        self.assertEqual(self.cdu.recipients['TELEX'], 'DISPATCH')
        self.assertIn('TELEX RELAYED', self.display_text())
        self.session.key(11)
        self.session.key(11)
        self.assertFalse(self.link.busy)
        self.assertEqual(len(self.link.history), 1)

    async def test_telex_failure_keeps_draft_and_requires_new_confirmation(self):
        async def failed_request(kind, *args, **kwargs):
            raise failure

        self.link.request = failed_request
        self.session.select(2)
        self.cdu.go('TELEX')
        self.cdu.recipients['TELEX'] = 'DISPATCH'
        self.cdu.drafts['TELEX'][0] = 'KEEP THIS DRAFT'
        for failure in (ProtocolError('SERVER REJECTED'), TimeoutError()):
            with self.subTest(failure=failure):
                self.session.key(11)
                self.assertFalse(self.link.busy)
                self.session.key(11)
                await self.drain()
                self.assertEqual(self.link.error, 'SEND NOT CONFIRMED')
                self.assertEqual(self.cdu.drafts['TELEX'][0], 'KEEP THIS DRAFT')
                self.assertEqual(self.cdu.recipients['TELEX'], 'DISPATCH')
                self.assertFalse(self.link.history)

    async def test_telex_completion_leaves_new_edit_and_incoming_message_intact(self):
        waiting, accept = asyncio.Event(), asyncio.Event()
        sends = []

        async def request(kind, peer, body):
            sends.append((kind, peer, body))
            waiting.set()
            await accept.wait()

        self.link.request = request
        self.session.select(2)
        self.cdu.go('TELEX')
        self.cdu.recipients['TELEX'] = 'DISPATCH'
        self.cdu.drafts['TELEX'][0] = 'FIRST'
        self.session.key(11)
        self.session.key(11)
        self.session.key(11)
        await asyncio.wait_for(waiting.wait(), 1)
        self.session.key(8)
        self.cdu.scratch = 'SECOND'
        self.session.key(1)
        self.link.receive([('DISPATCH', 'telex', 'INBOUND')])
        self.assertEqual(self.cdu.edit_lines[0], 'SECOND')
        accept.set()
        await self.drain()
        self.assertEqual(sends, [('telex', 'DISPATCH', 'FIRST')])
        self.assertEqual(self.cdu.edit_lines[0], 'SECOND')
        self.session.key(11)
        self.assertEqual(self.cdu.drafts['TELEX'][0], 'SECOND')
        self.assertEqual([msg['body'] for msg in self.link.history], ['INBOUND', 'FIRST'])

    async def test_telex_worker_cancel_keeps_unconfirmed_draft(self):
        waiting = asyncio.Event()

        async def request(*args):
            waiting.set()
            await asyncio.Future()

        self.link.request = request
        self.session.select(2)
        self.cdu.go('TELEX')
        self.cdu.recipients['TELEX'] = 'DISPATCH'
        self.cdu.drafts['TELEX'][0] = 'WAITING'
        self.session.key(11)
        self.session.key(11)
        await asyncio.wait_for(waiting.wait(), 1)
        await self.stop()
        self.assertEqual(self.cdu.drafts['TELEX'][0], 'WAITING')
        self.assertFalse(self.link.history)

    async def test_healthy_status_hides_reset_but_config_can_recover(self):
        await self.logon()
        self.session.select(1)
        self.pages.go('LOGON')
        self.assertNotIn('RESET>', self.display_text())
        self.session.key(10)
        self.assertEqual(self.pages.screen, 'LOGON')
        self.assertIn('END>', self.display_text())

        self.session.config()
        self.session.key(1)
        self.assertNotIn('DISCONNECT*', self.display_text())
        self.session.key(11)
        self.assertEqual(self.link.active, 'TEST42')
        self.session.key(6)
        self.session.key(5)
        self.assertFalse(self.cdu.config.diagnostic_mode)
        self.assertIn('ATC RECOVERY>', self.display_text())
        self.session.key(9)
        self.session.key(11)
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.assertIn('NO REMOTE LOGOFF SENT', self.display_text())
        self.session.key(11)
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertEqual(self.cdu.screen, 'CONFIG DIAGNOSTICS')
        self.assertEqual([packet.body for _, packet in self.packets], ['REQUEST LOGON'])

    async def test_reset_confirmation_rejects_changed_session_context(self):
        await self.logon()
        self.session.config()
        self.session.key(5)
        self.session.key(9)
        self.assertIn('CONFIRM>', self.display_text())
        self.atc.connection_reset()
        self.session.key(11)
        self.assertNotIn('CONFIRM>', self.display_text())
        self.assertIn('SESSION CHANGED', self.display_text())
        self.assertEqual(self.atc.error, 'CHECK PEER / RESET')

    def display_text(self):
        cells = json.loads(self.session.render())['Data']
        return ''.join(cell[0] if cell else ' ' for cell in cells)

    async def test_cdu_reset_recovers_when_unresolved_request_blocks_end(self):
        await self.logon()
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ALTITUDE', 'FL350')))
        await self.drain()
        self.session.select(1)
        self.pages.go('LOGON')
        self.assertFalse(self.atc.can_end)
        self.assertFalse(self.atc.disconnect())
        self.session.key(10)
        self.assertEqual(self.pages.screen, 'SESSION RESET')
        self.session.key(11)
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.session.render()
        self.session.key(11)
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertEqual(self.atc.requests[2].status, 'STALE')
        self.assertEqual(len(self.packets), 2)
        self.assertEqual(self.link.active, 'TEST42')
        self.session.key(8)
        self.session.render()
        self.session.key(11)
        self.assertEqual(self.atc.state, 'PEER CLOSED')
        self.assertTrue(self.atc.can_start)
        self.assertEqual(len(self.packets), 2)

    async def test_uncertain_request_cannot_be_retransmitted(self):
        await self.logon()
        self.fail_send = True
        draft = self.atc.prepare_request('ROUTE', 'ARTIP')
        self.assertTrue(self.atc.submit_request(draft))
        await self.drain()
        self.assertEqual(self.atc.messages[-1].status, 'UNCERTAIN')
        self.assertEqual(self.atc.state, 'UNCERTAIN')
        await self.poll()
        self.assertFalse(self.atc.request_ready)
        self.assertFalse(self.atc.submit_request(draft))
        self.assertFalse(self.atc.connect('SIMB', 'TEST42'))
        self.assertEqual(len(self.packets), 2)
        self.assertTrue(self.atc.confirm_peer_closed())
