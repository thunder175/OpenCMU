"""Drive facility handoffs through the real serialized worker with an offline exchange."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from opencmu.core.session import Session
from opencmu.services.cpdlc_codec import Packet, decode
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from opencmu.services.simbrief import normalize_ofp
from tests.test_pagani_loadsheet import RAW
from tests.test_simbrief import OFP


class HandoffTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.frames = []
        self.polls = 0
        self.batch = []
        self.fail_poll = False
        self.fail_packet = None
        root = Path(folder.name)
        (root / 'config.json').write_text(json.dumps({'airline': {'preset': 'pagani-air-cargo'}}))
        self.link = Link(lambda: None, root=root, exchange=self.exchange, credential='FIXTURE')
        self.link.mode = 'live'
        self.link.active, self.link.status = 'TEST42', 'LINK READY'
        self.atc = LiveATC.from_config(self.link, {'profile': 'live-sim'})
        self.session = Session(lambda: None, link=self.link, atc_service=self.atc, external_weather=False)
        self.session.cdu.fields['flight'] = 'TEST42'
        self.worker = asyncio.create_task(self.link.run())
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)

    def exchange(self, code, flight, kind, peer, body):
        self.link.last_request = 0  # Disable elapsed pacing only in this fixture.
        self.assertEqual((code, flight), ('FIXTURE', 'TEST42'))
        if kind == 'poll':
            self.polls += 1
            if self.fail_poll:
                raise TimeoutError()
            return list(self.batch)
        if kind == 'cpdlc':
            packet = decode(body)
            self.frames.append((peer, packet))
            if (peer, packet.body) == self.fail_packet:
                raise TimeoutError()
        return []

    async def until(self, predicate):
        async with asyncio.timeout(1):
            while not predicate():
                await asyncio.sleep(.002)

    async def settled(self):
        await self.until(lambda: not self.link.busy)

    async def poll(self, *entries):
        self.batch = [(peer, 'cpdlc', wire) for peer, wire in entries]
        self.assertEqual(self.link.submit('poll'), '')
        await self.settled()

    async def logon(self, station='SIMA'):
        self.assertTrue(self.atc.connect(station, self.link.active))
        await self.settled()
        await self.poll((station, '/data2/10/1/NE/LOGON ACCEPTED'))

    async def transfer_relayed(self):
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER @SIMB@'))
        self.assertEqual(self.atc.handoff.phase, 'AWAITING REPLY')
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.assertEqual(self.atc.current_authority, '')
        self.assertEqual(self.atc.next_authority, 'SIMB')

    def text(self):
        return ''.join(cell[0] if cell else ' ' for cell in json.loads(self.session.render())['Data'])

    async def test_alphanumeric_station_entry_and_authorized_transfer(self):
        from opencmu.services.cpdlc_handoff import handoff_destination

        for station in ('ENO6', 'EDGN', 'EDYB', 'LONC', 'KUSA'):
            self.assertTrue(self.atc.valid_station(station))
        for station in ('DEMO', 'ENO', 'ENO66', 'EN-6', 'ENＯ6', 'ENı6'):
            self.assertFalse(self.atc.valid_station(station))
            self.assertIsNone(handoff_destination('HANDOVER ' + station))
        for command in ('HANDOVER ENO6', 'HANDOVER @ENO6', 'HANDOVER @ENO6@'):
            self.assertEqual(handoff_destination(command), 'ENO6')
        await self.logon('EDGN')
        await self.poll(('EDYB', '/data2/11//NE/HANDOVER ENO6'))
        self.assertFalse(self.atc.handoff_pending)
        await self.poll(('EDGN', '/data2/12//NE/HANDOVER @ENO6@'))
        self.assertEqual(self.atc.next_authority, 'ENO6')
        await self.poll(('ENO6', '/data2/20/3/NE/LOGON ACCEPTED'))
        self.assertEqual(self.atc.current_authority, 'ENO6')

    async def test_manual_alphanumeric_logon_acceptance(self):
        await self.logon('ENO6')
        self.assertEqual(self.atc.current_authority, 'ENO6')

    async def test_history_reopens_read_only_with_session_correlations(self):
        from opencmu.services.cpdlc_history import LiveHistory

        path = self.link.root / 'history-fixture.json'
        self.atc.history = LiveHistory(path)
        await self.logon('ENO6')
        await self.atc.flush_history()
        restored = LiveATC(self.link, history_path=path)
        self.assertFalse(restored.active)
        self.assertFalse(restored.unread)
        tx, rx = restored.archive
        self.assertIs(restored.related_message(tx), rx)
        self.assertIs(restored.related_message(rx), tx)
        self.assertEqual(restored.wire_history[rx.ident], (10, 1, 'NE', 'LOGON ACCEPTED'))
        self.assertEqual(restored.session_stations[rx.session], 'ENO6')
        self.assertFalse(restored.response_choices(rx))
        self.assertFalse(restored.receive(self.link.active, 'ENO6', '/data2/11//NE/HANDOVER EDGN'))

    def test_multipage_offline_draft_requires_review_and_cannot_send_live(self):
        from opencmu.core.cdu import CDU
        from opencmu.services.structured_atc import DraftElement, RequestDraft
        from opencmu.services.virtual_atc import VirtualATC
        from tests.test_core import Fake

        demo = VirtualATC(structured_requests=True)
        demo.connect('DEMO', 'SIM123')
        cdu = CDU(Fake(), atc_service=demo)
        cdu.select(1)
        elements = (DraftElement('ALTITUDE', 'FL410'),) * 7
        draft = RequestDraft(demo.session_id, elements)
        self.assertIsNone(RequestDraft(demo.session_id, elements, live=True).body)
        demo._request_draft = cdu.atc.request_draft = draft
        cdu.atc.request_session = demo.session_id
        cdu.atc.go('VERIFY REQUEST')
        cdu.key(29)
        cdu.render()
        cdu.key(11)
        self.assertEqual(cdu.notice, 'REVIEW ALL PAGES')
        cdu.key(28)
        cdu.render()
        cdu.key(29)
        cdu.render()
        cdu.key(11)
        self.assertEqual(demo.messages[-1].body.count('FL410'), 7)

    def test_normalized_live_altitude_and_mach_values(self):
        from opencmu.services.structured_atc import live_request_body, normalize_request

        for value in ('410', 'FL410', '41000'):
            self.assertEqual(live_request_body('ALTITUDE', value), 'REQUEST FL410')
        self.assertEqual(normalize_request('ALTITUDE', '41000'), '41000 FT')
        self.assertIsNone(live_request_body('ALTITUDE', '41050'))
        for value in ('.80', 'M.80'):
            self.assertEqual(live_request_body('SPEED', value), 'REQUEST M.80')

    async def test_unsolicited_advisory_remains_inert_and_keeps_sender(self):
        await self.logon('EDGN')
        await self.poll(('BELUX', '/data2/21//NE/ADVISORY EXERCISE'))
        self.assertEqual(self.atc.current_authority, 'EDGN')
        self.assertFalse(self.atc.handoff_pending)
        self.assertEqual(self.link.dispatcher.held[-1]['peer'], 'BELUX')
        self.assertFalse(self.atc.pending)

    async def test_automatic_transfer_without_atc_page_and_correlated_acceptance(self):
        await self.logon()
        self.session.select(2)
        epoch = self.link.connection_epoch
        source_session = self.atc.session_id
        await self.transfer_relayed()
        self.assertEqual(self.frames, [
            ('SIMA', Packet(1, None, 'Y', 'REQUEST LOGON')),
            ('SIMA', Packet(2, None, 'N', 'LOGOFF')),
            ('SIMB', Packet(3, None, 'Y', 'REQUEST LOGON')),
        ])
        self.assertEqual(self.session.cdu.mode, 2)
        self.assertIs(self.link.connection_epoch, epoch)
        await self.poll(('SIMC', '/data2/20/3/NE/LOGON ACCEPTED'),
                        ('SIMB', '/data2/20/2/NE/LOGON ACCEPTED'),
                        ('SIMB', '/data2/21//NE/LOGON ACCEPTED'),
                        ('SIMA', '/data2/12//R/DELAYED OLD UPLINK'))
        self.assertEqual(self.atc.next_authority, 'SIMB')
        self.assertEqual(len(self.link.dispatcher.held), 4)
        await self.poll(('SIMB', '/data2/20/3/NE/LOGON ACCEPTED'),
                        ('SIMB', '/data2/21//WU/NEW FACILITY UPLINK'))
        self.assertEqual((self.atc.current_authority, self.atc.next_authority), ('SIMB', ''))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER COMPLETE')
        self.assertEqual(self.atc.session_id, source_session + 1)
        self.assertTrue(any(msg.body.startswith('HANDOVER') and msg.unread for msg in self.atc.archive))
        self.assertEqual(self.atc.pending[0].session, self.atc.session_id)
        self.assertIs(self.link.connection_epoch, epoch)

    async def test_transfer_preserves_accepted_loadsheet_and_adopted_ofp(self):
        self.session.select(2)
        cdu = self.session.cdu
        cdu.go('OFP REVIEW')
        self.session.flight.review = normalize_ofp({**OFP, 'atc': {'callsign': 'TEST42'}})
        self.session.key(11)
        adopted = self.session.flight.adopted
        self.assertEqual(adopted.get('destination'), 'KORD')

        self.assertEqual(self.link.loadsheet.submit(self.link), '')
        await self.settled()
        loadsheet = RAW.replace('PAC42', 'TEST42')
        self.link.receive([('PACLD', 'telex', loadsheet)])
        cdu.go('LOADSHEET')
        self.session.key(8)
        self.text()
        for _ in range(cdu.pac_pages.pages(cdu) - 1):
            self.session.key(29)
            self.text()
        self.session.key(11)
        self.assertIn('ACCEPT>', self.text())
        self.session.key(11)
        accepted = self.link.loadsheet.accepted
        self.assertEqual(accepted.source.raw, loadsheet)

        await self.logon()
        await self.transfer_relayed()
        await self.poll(('SIMB', '/data2/20/3/NE/LOGON ACCEPTED'))
        self.assertIs(self.session.flight.adopted, adopted)
        self.assertIs(self.link.loadsheet.accepted, accepted)
        self.assertTrue(any(record['body'] == loadsheet for record in self.link.visible('TEST42')))

    async def test_source_dialogue_after_notification_in_same_poll_is_honored(self):
        await self.logon()
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER @SIMB'),
                        ('SIMA', '/data2/12//WU/CONTACT SIMB 123.450'),
                        ('SIMA', '/data2/11//NE/HANDOVER @SIMB'),
                        ('SIMA', '/data2/13//NE/HANDOVER SIMB'))
        self.assertEqual(len(self.frames), 1)
        self.assertEqual(self.atc.duplicates, 1)
        self.assertFalse(self.atc.request_ready)
        self.assertEqual(self.atc.current_authority, 'SIMA')
        self.assertEqual(self.atc.next_authority, 'SIMB')
        self.session.select(1)
        self.session.cdu.atc.go('LOGON')
        self.assertIn('TRANSFER PENDING', self.text())
        message = self.atc.pending[0]
        self.atc.mark_read(message)
        self.assertTrue(self.atc.respond(message, 'STANDBY'))
        await self.settled()
        self.assertEqual(len(self.frames), 2)
        self.assertTrue(self.atc.respond(message, 'WILCO'))
        await self.settled()
        self.assertEqual(self.frames[2:], [
            ('SIMA', Packet(3, 12, 'N', 'WILCO')),
            ('SIMA', Packet(4, None, 'N', 'LOGOFF')),
            ('SIMB', Packet(5, None, 'Y', 'REQUEST LOGON')),
        ])
        self.assertIn(message, self.atc.archive)
        self.assertFalse(self.atc.respond(message, 'WILCO'))

    async def test_waits_for_correlated_answer_to_outstanding_pilot_request(self):
        await self.logon()
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ALTITUDE', 'FL350')))
        await self.settled()
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER SIMB'),
                        ('SIMA', '/data2/12/2/NE/STANDBY'))
        self.assertEqual(len(self.frames), 2)
        await self.poll(('SIMA', '/data2/13/2/NE/UNABLE'))
        self.assertEqual(self.frames[-2:], [
            ('SIMA', Packet(3, None, 'N', 'LOGOFF')),
            ('SIMB', Packet(4, None, 'Y', 'REQUEST LOGON')),
        ])

    async def test_manual_flight_plan_denial_is_readable_and_annunciated(self):
        self.atc.next_min = 3
        self.assertTrue(self.atc.connect('SIMA', self.link.active))
        await self.settled()
        denial = ('SIMA', '/data2/8/3/NE/FLIGHT PLAN NOT HELD')
        await self.poll(denial, denial)
        self.assertEqual(self.atc.state, 'LOGON REJECTED')
        self.assertTrue(self.atc.can_start)
        self.assertTrue(self.session.msg)
        self.assertEqual(self.atc.duplicates, 1)
        self.assertFalse(self.link.dispatcher.held)
        self.session.select(1)
        self.assertIn('NEW MSG LOG>', self.text())
        self.session.key(12)
        self.assertIn('ATC LOG', self.text())
        self.session.key(7)
        self.assertIn('FLIGHT PLAN NOT HELD', self.text())
        self.assertFalse(self.session.msg)
        self.assertEqual(len(self.frames), 1)
        self.assertTrue(self.atc.connect('SIMB', self.link.active))
        await self.settled()
        self.assertEqual(self.frames[-1], ('SIMB', Packet(4, None, 'Y', 'REQUEST LOGON')))

    async def test_handoff_flight_plan_denial_logs_original_and_allows_manual_recovery(self):
        await self.logon()
        await self.transfer_relayed()
        await self.poll(('SIMB', '/data2/8/3/NE/FLIGHT PLAN NOT HELD'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER REJECTED')
        self.assertEqual(self.atc.unread[0].body, 'FLIGHT PLAN NOT HELD')
        self.assertTrue(self.session.msg)
        self.assertTrue(self.atc.can_start)
        self.assertEqual(len(self.frames), 3)
        self.assertTrue(self.atc.connect('SIMC', self.link.active))
        await self.settled()
        self.assertEqual(self.frames[-1], ('SIMC', Packet(4, None, 'Y', 'REQUEST LOGON')))

    async def test_unknown_correlated_target_reply_is_reviewable_until_definitive_outcome(self):
        await self.logon()
        await self.transfer_relayed()
        await self.poll(('SIMB', '/data2/8/3/NE/CONTACT CONTROLLER TO CHECK LOGON'),
                        ('SIMB', '/data2/9/3/WU/UNSUPPORTED ATTRIBUTE'))
        self.assertEqual(self.atc.messages[-1].body, 'CONTACT CONTROLLER TO CHECK LOGON')
        self.assertEqual(len(self.link.dispatcher.held), 1)
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.assertEqual(self.atc.next_authority, 'SIMB')
        await self.poll(('SIMB', '/data2/10/3/NE/LOGON FAILED'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER REJECTED')

    async def test_manual_unknown_correlated_reply_does_not_extend_timeout_or_retry(self):
        with patch('opencmu.services.live_atc.MANUAL_LOGON_TIMEOUT', .20):
            self.assertTrue(self.atc.connect('SIMA', self.link.active))
            await self.settled()
            deadline = self.atc.worker_deadline
            await self.poll(('SIMA', '/data2/8/1/N/FLIGHT PLAN CHECK PENDING'))
            self.assertEqual(self.atc.messages[-1].body, 'FLIGHT PLAN CHECK PENDING')
            self.assertTrue(self.session.msg)
            self.assertEqual(self.atc.state, 'LOGON RELAYED')
            self.assertEqual(self.atc.worker_deadline, deadline)
            polls = self.polls
            await self.until(lambda: self.atc.state == 'RECOVERY REQUIRED')
        self.assertEqual(self.polls, polls)
        self.assertEqual(self.atc.error, 'LOGON TIMEOUT - ASK ATC')
        await self.poll(('SIMA', '/data2/9/1/NE/LOGON ACCEPTED'))
        self.assertEqual(len(self.frames), 1)
        self.assertFalse(self.atc.can_start)
        self.assertTrue(self.atc.confirm_peer_closed())
        self.assertTrue(self.atc.can_start)

    async def test_rejected_target_allows_new_confirmed_manual_logon(self):
        await self.logon()
        await self.transfer_relayed()
        await self.poll(('SIMB', '/data2/21/3/NE/LOGON REJECTED'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER REJECTED')
        self.assertTrue(self.atc.can_start)
        self.assertEqual(self.atc.current_authority, '')
        await self.poll(('SIMB', '/data2/22/3/NE/LOGON ACCEPTED'))
        self.assertEqual(len(self.frames), 3)
        self.assertTrue(self.atc.connect('SIMC', self.link.active))
        await self.settled()
        self.assertEqual(self.frames[-1], ('SIMC', Packet(4, None, 'Y', 'REQUEST LOGON')))

    async def test_target_timeout_runs_without_extra_poll_and_blocks_late_acceptance(self):
        await self.logon()
        with patch('opencmu.services.live_atc.HANDOFF_TIMEOUT', .12):
            await self.transfer_relayed()
            polls = self.polls
            await self.until(lambda: self.atc.handoff.outcome == 'TRANSFER TIMEOUT')
        self.assertEqual(self.polls, polls)
        self.assertTrue(self.atc.can_confirm_closure)
        await self.poll(('SIMB', '/data2/21/3/NE/LOGON ACCEPTED'))
        self.assertEqual(self.atc.current_authority, '')
        self.assertEqual(len(self.frames), 3)
        self.assertTrue(self.atc.confirm_peer_closed())

    async def test_source_wait_timeout_keeps_old_dialogue(self):
        await self.logon()
        with patch('opencmu.services.live_atc.HANDOFF_TIMEOUT', .10):
            await self.poll(('SIMA', '/data2/11//WU/CONTACT 123.450'),
                            ('SIMA', '/data2/12//NE/HANDOVER SIMB'))
            await self.until(lambda: self.atc.handoff.outcome == 'TRANSFER TIMEOUT')
        self.assertEqual(len(self.frames), 1)
        self.assertEqual(self.atc.current_authority, 'SIMA')
        self.assertEqual(len(self.atc.pending), 1)

    async def test_explicit_cdu_cancel_before_logoff_and_duplicate_cannot_rearm(self):
        await self.logon()
        await self.poll(('SIMA', '/data2/11//WU/CONTACT 123.450'),
                        ('SIMA', '/data2/12//NE/HANDOVER SIMB'))
        self.session.select(1)
        pages = self.session.cdu.atc
        pages.go('LOGON')
        self.session.key(7)
        self.assertEqual(pages.screen, 'CANCEL TRANSFER')
        self.session.key(11)
        self.assertTrue(self.atc.handoff_pending)
        self.assertIn('CONFIRM>', self.text())
        self.session.key(11)
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER CANCELLED')
        self.assertEqual(self.atc.current_authority, 'SIMA')
        await self.poll(('SIMA', '/data2/13//NE/HANDOVER @SIMB@'))
        self.assertFalse(self.atc.handoff_pending)
        self.assertEqual(len(self.frames), 1)

    async def test_cancel_after_target_logon_needs_reconciliation(self):
        await self.logon()
        await self.transfer_relayed()
        self.assertTrue(self.atc.cancel_handoff())
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER CANCELLED')
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        await self.poll(('SIMB', '/data2/21/3/NE/LOGON ACCEPTED'))
        self.assertFalse(self.atc.can_start)
        self.assertTrue(self.atc.confirm_peer_closed())
        self.assertTrue(self.atc.can_start)

    async def test_service_withdrawal_in_same_poll_prevents_both_sends(self):
        await self.logon()
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER SIMB'),
                        ('SIMA', '/data2/12//NE/CPDLC NOT IN USE'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER UNAVAILABLE')
        self.assertEqual(self.atc.service_availability, 'UNAVAILABLE')
        self.assertEqual(len(self.frames), 1)

    async def test_two_distinct_destinations_in_same_poll_require_recovery(self):
        await self.logon()
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER SIMB'),
                        ('SIMA', '/data2/12//NE/HANDOVER SIMC'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER CONFLICT')
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertEqual(len(self.frames), 1)

    async def test_interrupted_poll_retires_transfer_on_same_acars_link(self):
        await self.logon()
        await self.transfer_relayed()
        self.fail_poll = True
        await self.poll()
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER INTERRUPTED')
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertEqual(self.link.active, 'TEST42')
        self.fail_poll = False
        await self.poll(('SIMB', '/data2/20/3/NE/LOGON ACCEPTED'))
        self.assertEqual(self.atc.current_authority, '')
        self.assertEqual(len(self.frames), 3)

    async def test_uncertain_old_logoff_never_sends_target_logon(self):
        await self.logon()
        self.fail_packet = ('SIMA', 'LOGOFF')
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER SIMB'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER UNCERTAIN')
        self.assertTrue(self.atc.uncertain)
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER SIMB'))
        self.assertEqual(len(self.frames), 2)

    async def test_uncertain_target_logon_never_retries_or_promotes(self):
        await self.logon()
        self.fail_packet = ('SIMB', 'REQUEST LOGON')
        await self.poll(('SIMA', '/data2/11//NE/HANDOVER SIMB'))
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER UNCERTAIN')
        self.assertTrue(self.atc.uncertain)
        await self.poll(('SIMB', '/data2/20/3/NE/LOGON ACCEPTED'))
        self.assertEqual(self.atc.current_authority, '')
        self.assertEqual(len(self.frames), 3)

    async def test_no_automation_from_ambiguous_or_inapplicable_messages(self):
        await self.logon()
        await self.poll(('SIMC', '/data2/11//NE/HANDOVER SIMB'),
                        ('SIMA', '/data2/11//NE/HANDOVER TO SIMB'),
                        ('SIMA', '/data2/12//NE/NEXT DATA AUTHORITY SIMB'),
                        ('SIMA', '/data2/13//NE/HANDOVER SIMB@_@CONTACT SIMB'),
                        ('SIMA', '/data2/14//WU/HANDOVER SIMB'),
                        ('SIMA', '/data2/15/42/NE/HANDOVER SIMB'),
                        ('SIMA', '/data2/16//NE/MONITOR SIMB ON 123.450'))
        self.assertIsNone(self.atc.handoff)
        self.assertEqual(self.atc.current_authority, 'SIMA')
        self.assertEqual(len(self.frames), 1)

    async def test_kusa_controller_updates_never_relogon_and_external_handoff_is_distinct(self):
        await self.logon('KUSA')
        await self.poll(('KUSA', '/data2/11//NE/ATC COMMS ESTABLISHED.'),
                        ('KUSA', '/data2/12//NE/MONITOR KZNY ON 123.450'),
                        ('KUSA', '/data2/13//NE/HANDOVER @KUSA@'),
                        ('KUSA', '/data2/14//NE/ATC COMMS TERMINATED.'),
                        ('KUSA', '/data2/15//NE/ATC COMMS ESTABLISHED.'))
        self.assertEqual(len(self.frames), 1)
        self.assertEqual(self.atc.current_authority, 'KUSA')
        await self.poll(('KUSA', '/data2/16//NE/HANDOVER @SIMB@'))
        self.assertEqual(self.frames[-2:], [
            ('KUSA', Packet(2, None, 'N', 'LOGOFF')),
            ('SIMB', Packet(3, None, 'Y', 'REQUEST LOGON')),
        ])
