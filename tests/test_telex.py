"""Shared TELEX CDU and private history regressions with a mocked relay."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opencmu.core.session import Session
from opencmu.interfaces.development import DevelopmentLab
from opencmu.services.hoppie import Link, ProtocolError, TransmissionCancelled
from opencmu.services.telex import RecentRecipients
from tools.build_page_atlas import text_rows


class PageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root/'config.json').write_text('{"airline":{"preset":"pagani-air-cargo"}}')
        self.link = Link(lambda: None, root=self.root, recipient_root=self.root)
        self.link.active, self.link.mode = 'SELF42', 'live'
        self.session = Session(lambda: None, link=self.link, external_weather=False)
        self.cdu = self.session.cdu
        self.cdu.fields['flight'] = self.link.active
        self.session.select(2)

    def row(self, index):
        return text_rows(json.loads(self.session.render())['Data'])[index]

    def open(self, peer, kind='TELEX', text='Incoming message', direction='RX', **fields):
        self.link.record(direction, peer, kind, text, **fields)
        message = self.link.history[-1]
        self.cdu.open_message(message)
        return message

    def test_aircraft_and_company_reply_even_after_viewing(self):
        for address in ('PGI42', '  pgiops  '):
            with self.subTest(address=address):
                self.cdu.screen = 'INBOX'
                self.cdu.stack = []
                message = self.open(address)
                self.assertTrue(message['reviewed'])
                self.assertFalse(message['unread'])
                self.assertTrue(self.row(12).startswith('<RETURN'))
                self.assertTrue(self.row(12).endswith('REPLY>'))
                self.session.key(12)
                self.assertEqual(self.cdu.screen, 'TELEX')
                self.assertEqual(self.cdu.recipients['TELEX'], address.strip().upper())
                self.assertEqual(self.cdu.drafts['TELEX'], [''] * 5)
                self.assertFalse(self.link.recent_recipients.entries)
                self.assertTrue(self.link.actions.empty())
                self.session.key(6)
                self.assertIs(self.cdu.selected, message)

    def test_excluded_message_types_and_invalid_senders(self):
        self.link.loadsheet.identity = self.link.active, self.link.mode
        self.link.loadsheet.status = 'REQUESTED'
        for address, kind, body, direction in (
            ('SIMOPS', 'INFO', 'METAR EGLL', 'RX'), ('SERVER', 'INFO', 'TAF EGLL', 'RX'),
            ('EGLL', 'INFO', 'D-ATIS EGLL', 'RX'), ('SIMA', 'CPDLC', 'CLEARED', 'RX'),
            ('EGLL', 'TELEX', 'METAR EGLL 121400Z', 'RX'),
            ('EGLL', 'TELEX', 'TAF EGLL 121400Z', 'RX'), ('EGLL', 'TELEX', 'D-ATIS EGLL', 'RX'),
            ('SERVER', 'TELEX', 'RELAY STATUS', 'RX'), ('SYSTEM', 'TELEX', 'STATUS', 'RX'),
            ('DEMO', 'TELEX', 'LOCAL ECHO', 'RX'), ('', 'TELEX', 'MISSING SENDER', 'RX'),
            ('BAD CALL', 'TELEX', 'INVALID SENDER', 'RX'), ('SIMOPS', 'TELEX', 'OUTBOX', 'TX'),
            ('PACLD', 'TELEX', 'UNSTRUCTURED MAIL FROM ACTIVE LOAD CONTROL', 'RX'),
            ('OLDLOAD', 'TELEX', 'LOADSHEET FINAL PARSEABLE HEADER', 'RX'),
        ):
            with self.subTest(address=address, kind=kind):
                self.cdu.screen = 'INBOX'
                self.cdu.stack = []
                self.open(address, kind, body, direction)
                self.assertNotIn('REPLY>', self.row(12))
                self.session.key(12)
                self.assertEqual(self.cdu.screen, 'DETAIL')

    def test_loadsheet_marker_survives_restart_and_legacy_raw_is_inhibited(self):
        self.link.loadsheet.identity = self.link.active, self.link.mode
        self.link.loadsheet.status = 'REQUESTED'
        latest = self.open('PACLD', text='UNSTRUCTURED LOAD CONTROL DATA')
        self.assertTrue(latest['loadsheet'])
        reopened = Session(lambda: None, root=self.root)
        reopened.select(2)
        message = reopened.link.history[-1]
        reopened.cdu.open_message(message)
        self.assertFalse(reopened.cdu.reply_address())
        del message['loadsheet']
        self.assertFalse(reopened.cdu.reply_address())
        reopened.cdu.open_message({**message, 'peer': 'SIMOPS'})
        self.assertEqual(reopened.cdu.reply_address(), 'SIMOPS')

    def test_replace_confirmation_cancel_and_nested_return_preserve_review(self):
        original = self.open('PGI100', text=('LONG ORIGINAL TEXT\n' * 20))
        self.session.key(29)
        prior_page = self.cdu.detail
        self.cdu.recipients['TELEX'] = 'PRIVATE'
        self.cdu.drafts['TELEX'][0] = 'UNSENT DRAFT'
        self.session.key(12)
        self.assertEqual(self.cdu.screen, 'TELEX REPLACE')
        self.assertTrue(self.row(10).endswith('REPLACE>'))
        self.session.key(6)
        self.assertIs(self.cdu.selected, original)
        self.assertEqual(self.cdu.detail, prior_page)
        self.assertEqual(self.cdu.draft_data('TELEX'), ('PRIVATE', 'UNSENT DRAFT'))
        self.session.key(12)
        self.session.key(11)
        self.assertEqual(self.cdu.draft_data('TELEX'), ('PGI100', ''))
        self.assertEqual(self.cdu.screen, 'TELEX')
        self.link.receive([('DISPATCH', 'TELEX', 'NEW MAIL')])
        self.session.key(12)  # Check MSG*, then return twice.
        self.assertEqual(self.cdu.selected['peer'], 'DISPATCH')
        self.session.key(6)
        self.assertEqual(self.cdu.screen, 'TELEX')
        self.session.key(6)
        self.assertIs(self.cdu.selected, original)
        self.assertEqual(self.cdu.detail, prior_page)
        self.assertTrue(self.row(12).endswith('REPLY>'))

    def test_reply_and_replacement_cannot_start_while_worker_busy(self):
        self.open('PGI100')
        self.cdu.drafts['TELEX'][0] = 'UNSENT'
        self.session.key(12)
        self.assertEqual(self.link.submit('telex', 'PGI100', 'OTHER TRANSMISSION'), '')
        self.assertNotIn('REPLACE>', self.row(10))
        self.session.key(11)
        self.assertEqual(self.cdu.screen, 'TELEX REPLACE')
        self.assertEqual(self.cdu.drafts['TELEX'][0], 'UNSENT')
        self.session.key(6)
        self.assertNotIn('REPLY>', self.row(12))
        self.session.key(12)
        self.assertEqual(self.cdu.screen, 'DETAIL')

    def test_recent_cycling_manual_selection_and_incoming_message(self):
        self.cdu.go('TELEX')
        self.session.key(7)
        self.assertNotIn('NEXT>', self.row(2))
        self.link.recent_recipients.accepted('PGI100')
        for _ in range(2):
            self.session.key(7)
            self.assertEqual(self.cdu.recipients['TELEX'], 'PGI100')
            self.assertTrue(self.row(1).endswith('RECENT 1/1'))
        for recipient in ('PGI200', 'PGI300', 'SIMOPS', 'DISPATCH'):
            self.link.recent_recipients.accepted(recipient)
        self.cdu.scratch = 'OUTSIDE'
        self.session.key(1)
        self.assertTrue(self.row(1).endswith('RECENT -/5'))
        self.cdu.drafts['TELEX'][0] = 'KEEP MY DRAFT'
        self.session.key(11)
        self.assertIsNotNone(self.cdu.confirm)
        self.cdu.scratch = 'SCRATCHPAD'
        self.link.receive([('SIMOPS', 'TELEX', 'INBOUND WHILE EDITING')])
        for address in ('DISPATCH', 'SIMOPS', 'PGI300', 'PGI200', 'PGI100', 'DISPATCH'):
            self.session.key(7)
            self.assertEqual(self.cdu.draft_data('TELEX'), (address, 'KEEP MY DRAFT'))
            self.assertEqual(self.cdu.scratch, 'SCRATCHPAD')
            self.assertIsNone(self.cdu.confirm)
        self.assertEqual(self.link.history[-1]['body'], 'INBOUND WHILE EDITING')
        self.cdu.scratch = 'PGI200'
        self.session.key(1)
        self.assertTrue(self.row(1).endswith('RECENT 4/5'))
        self.session.key(7)
        self.assertEqual(self.cdu.recipients['TELEX'], 'PGI100')
        self.assertEqual(self.link.submit('poll'), '')
        self.assertNotIn('NEXT>', self.row(2))
        self.session.key(7)
        self.assertEqual(self.cdu.recipients['TELEX'], 'PGI100')


class HistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.link = Link(lambda: None, root=self.root, recipient_root=self.root)
        self.link.active, self.link.mode = 'SELF42', 'live'
        self.sent = []
        self.error = None

        async def request(kind, recipient, body):
            self.sent.append((kind, recipient, body))
            if self.error:
                raise self.error

        self.link.request = request
        self.worker = asyncio.create_task(self.link.run())
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)

    async def drain(self):
        async with asyncio.timeout(2):
            while self.link.busy:
                await asyncio.sleep(.002)

    async def test_reply_success_failure_uncertainty_and_cancellation(self):
        session = Session(lambda: None, link=self.link, external_weather=False)
        session.select(2)
        self.link.receive([('AIR101', 'TELEX', 'ORIGINAL')])
        original = self.link.history[-1]
        session.cdu.open_message(original)
        session.key(12)
        session.cdu.drafts['TELEX'][0] = 'FIRST REPLY'
        self.assertFalse(self.link.recent_recipients.entries)
        session.key(11)
        session.key(11)
        await self.drain()
        self.assertEqual(session.cdu.draft_data('TELEX'), ('AIR101', ''))
        self.assertEqual(self.link.recent_recipients.entries, ('AIR101',))
        self.assertEqual(self.sent, [('telex', 'AIR101', 'FIRST REPLY')])
        self.assertEqual(RecentRecipients(self.root).entries, ('AIR101',))
        session.key(6)
        self.assertIs(session.cdu.selected, original)
        self.link.receive([('COMPANY', 'TELEX', 'SECOND ORIGINAL')])
        session.cdu.open_message(self.link.history[-1])
        session.key(12)
        session.cdu.drafts['TELEX'][0] = 'SECOND REPLY'
        for error in (ProtocolError('SERVER REJECTED'), TimeoutError(), TransmissionCancelled()):
            self.error = error
            session.key(11)
            session.key(11)
            await self.drain()
            self.assertEqual(session.cdu.draft_data('TELEX'), ('COMPANY', 'SECOND REPLY'))
            self.assertEqual(RecentRecipients(self.root).entries, ('AIR101',))
        self.assertEqual(len(self.sent), 4)

    async def test_recent_success_after_profile_write_failure_is_still_relayed(self):
        session = Session(lambda: None, link=self.link, external_weather=False)
        session.select(2)
        session.cdu.go('TELEX')
        session.cdu.recipients['TELEX'] = 'AIR101'
        session.cdu.drafts['TELEX'][0] = 'TEST TEXT'
        with patch.object(RecentRecipients, 'save', side_effect=PermissionError):
            session.key(11)
            session.key(11)
            await self.drain()
        self.assertEqual(session.cdu.notice, 'TELEX RELAYED')
        self.assertEqual(session.cdu.draft_data('TELEX'), ('AIR101', ''))
        self.assertFalse(self.link.error)
        self.assertEqual(self.link.recent_recipients.entries, ('AIR101',))
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.link.recent_recipients.path.exists())
        self.link.recent_recipients.accepted('COMPANY')
        self.assertEqual(RecentRecipients(self.root).entries, ('COMPANY', 'AIR101'))

    async def test_bounded_order_normalization_and_malformed_profile(self):
        store = self.link.recent_recipients
        store.path.write_text('[invalid')
        self.assertEqual(RecentRecipients(self.root).entries, ())
        store.path.write_text(json.dumps(['A' * 1200]))
        self.assertEqual(RecentRecipients(self.root).entries, ())
        for address in ('ONE', 'two', 'THREE', 'FOUR', 'FIVE', 'SIX', ' four ', 'BAD CALL'):
            store.accepted(address)
        self.assertEqual(store.entries, ('FOUR', 'SIX', 'FIVE', 'THREE', 'TWO'))
        self.assertEqual(RecentRecipients(self.root).entries, store.entries)
        self.assertEqual(json.loads(store.path.read_text()), list(store.entries))
        with patch.object(RecentRecipients, 'read', side_effect=PermissionError):
            self.assertFalse(RecentRecipients(self.root).entries)

    async def test_lab_and_demo_sends_do_not_touch_real_history(self):
        self.link.recent_recipients.accepted('PRIVATE')
        with tempfile.TemporaryDirectory() as scratch:
            lab = DevelopmentLab('Response Validation Mock', Path(scratch), lambda: None)
            lab.link.active = 'SYNTH'
            async def fixture(*args):
                return []
            lab.link.request = fixture
            await lab.link.execute('telex', ('SIMOPS', 'MOCK SEND'))
            self.assertIsNone(lab.link.recent_recipients.path)
            self.assertEqual(lab.link.recent_recipients.entries, ('SIMOPS',))
        self.link.mode = 'demo'
        await self.link.execute('telex', ('DEMO', 'OFFLINE SEND'))
        self.assertEqual(RecentRecipients(self.root).entries, ('PRIVATE',))
