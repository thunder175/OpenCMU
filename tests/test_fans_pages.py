"""End-to-end synthetic Boeing requests, without a network worker."""
import json
import tempfile
import unittest

from opencmu.core.session import Session
from opencmu.profiles.registry import PROFILES
from opencmu.services.virtual_atc import VirtualATC
from tools.build_page_atlas import no_exchange, text_rows


class FansPages(unittest.TestCase):
    def fixture(self, profile):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        service = VirtualATC(structured_requests=True)
        service.connect('DEMO', 'SIM42')
        service.mark_read(service.messages[0])
        self.app = Session(lambda: None, root=folder.name, exchange=no_exchange,
                           atc_service=service, presentation=profile)
        self.app.select(1)
        self.atc = self.app.cdu.atc
        self.service = service

    def rows(self):
        return text_rows(json.loads(self.app.render())['Data'])

    def test_request_variants(self):
        for profile in PROFILES.values():
            for keys, value, field, expected in (
                ((1, 2, 10), '350', 1, 'REQUEST CLIMB TO FL350\nDUE TO WEATHER'),
                ((1, 3), 'FL220', 1, 'REQUEST DESCENT TO FL220'),
                ((1, 7), '410', 1, 'REQUEST CRUISE CLIMB TO FL410'),
                ((4,), '90', 7, 'REQUEST HEADING 090'),
                ((3,), 'L20', 1, 'REQUEST OFFSET 20NM LEFT OF ROUTE'),
                ((3, 10), 'R5', 1, 'REQUEST WEATHER DEVIATION UP TO 5NM RIGHT OF ROUTE'),
            ):
                with self.subTest(profile=profile.identifier, expected=expected):
                    self.fixture(profile)
                    for key in (2, *keys):
                        self.app.key(key)
                    self.app.cdu.scratch = value
                    self.app.key(field)
                    self.assertIn('VERIFY>', self.rows()[12])
                    self.app.key(12)
                    self.app.key(11)
                    self.assertEqual(len(self.service.messages), 1)
                    self.assertIn('SEND>', self.rows()[10])
                    self.app.key(11)
                    self.assertEqual(self.service.messages[-1].body, expected)
                    self.assertTrue(self.app.cdu.link.actions.empty())

    def test_entry_navigation_and_cancellation(self):
        for profile in PROFILES.values():
            self.fixture(profile)
            for key in (2, 1, 28):
                self.app.key(key)
            self.assertEqual(self.atc.screen, 'ROUTE REQUEST')
            self.app.cdu.scratch = '361'
            self.app.key(7)
            self.assertEqual(self.app.cdu.notice, 'INVALID ENTRY')
            self.app.cdu.scratch = '120'
            self.app.key(7)
            self.app.key(29)
            self.assertEqual(self.atc.screen, 'ROUTE REQUEST')
            self.app.key(6)
            self.assertIn('VERIFY>', self.rows()[2])
            self.app.key(7)
            draft = self.atc.request_draft
            self.app.key(6)
            self.assertFalse(self.service.submit_request(draft))
            self.app.key(1)
            self.app.key(29)
            self.assertEqual(self.atc.screen, 'SPEED REQUEST')

    def test_expectation_is_informational(self):
        from opencmu.services.structured_atc import RequestReply
        for profile in PROFILES.values():
            for key, value, suffix in ((1, '380', 'CRUISE CLIMB TO FL380'), (4, '.80', 'M.80'),
                                       (8, '', 'HIGHER ALTITUDE'), (9, '', 'LOWER ALTITUDE'),
                                       (10, '', 'BACK ON ROUTE')):
                self.fixture(profile)
                self.app.key(8)
                self.app.cdu.scratch = value
                self.app.key(key)
                self.app.key(12)
                self.assertIn('SEND>', self.rows()[10])
                self.app.key(11)
                query = self.service.messages[-1]
                self.assertEqual(query.body, 'WHEN CAN WE EXPECT ' + suffix)
                self.assertIn('LOG', self.rows()[0])
                self.app.key(7)
                self.assertIn('SIM ESTIMATE', self.rows()[10])
                self.app.key(5)
                result = self.service.messages[-1]
                self.assertEqual((query.status, result.status, result.request_ref), ('CLOSED', 'INFO', query.ident))
                self.assertFalse(self.service.receive_request_reply(RequestReply(query.session, query.ident, True)))
                self.assertFalse(self.service.pending)

    def test_independent_report_obligations(self):
        for profile in PROFILES.values():
            self.fixture(profile)
            for key in (3, 4, 3, 5, 10):
                self.app.key(key)
            self.assertIn('CONFIRM ALTITUDE', self.rows()[2])
            self.assertIn('CONFIRM SPEED', self.rows()[4])
            altitude, speed = self.service.reports
            self.assertFalse(self.service.inject_report('DM32'))
            self.assertIsNone(self.service.prepare_fixture('DM32', '310', report_ref=speed.ident))
            self.app.key(2)
            self.app.cdu.scratch = '.81'
            self.app.key(1)
            self.app.key(12)
            self.assertIn('VERIFY REPORT', self.rows()[0])
            self.app.key(6)
            self.assertEqual(len(self.service.reports), 2)
            self.rows()
            self.app.key(1)
            self.app.cdu.scratch = 'FL310'
            self.app.key(1)
            self.app.key(12)
            self.assertIn('PRESENT ALTITUDE FL310', self.rows()[2])
            self.app.key(11)
            report = self.service.messages[-1]
            self.assertEqual((report.request_ref, report.status), (altitude.ident, 'SENT'))
            self.assertEqual(self.service.reports, [speed])
            stale = self.service.prepare_fixture('DM34', '250', report_ref=speed.ident)
            self.service.disconnect()
            self.service.connect('DEMO', 'SIM43')
            self.assertFalse(self.service.submit_request(stale))
            self.assertFalse(self.service.reports)
            self.assertFalse(self.service.report_kind(speed))

    def test_restart_does_not_rearm_reports(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            history = Path(folder) / 'fixture.json'
            svc = VirtualATC(history, structured_requests=True)
            svc.connect('DEMO', 'TEST')
            self.assertTrue(svc.inject_report('DM32'))
            restored = VirtualATC(history, structured_requests=True)
            self.assertFalse(restored.storage_error)
            self.assertEqual(restored.archive[-1].status, 'CLOSED')
            restored.connect('DEMO', 'TEST')
            self.assertEqual(restored.reports, [])

    def test_link_loss_on_request_menu_keeps_offset_inert(self):
        self.fixture(next(iter(PROFILES.values())))
        self.app.key(2)
        self.service.disconnect()
        self.app.key(3)
        self.assertIn('OFFSET INOP', self.rows()[4])
        self.app.key(12)
        self.assertIsNone(self.atc.request_draft)

    def test_failed_or_changed_session_cannot_reuse_query(self):
        self.fixture(next(iter(PROFILES.values())))
        self.app.key(8)
        self.app.key(8)
        self.app.key(12)
        self.rows()
        self.service.disconnect()
        self.service.connect('DEMO', 'SIM43')
        self.assertNotIn('SEND>', self.rows()[10])
        self.app.key(11)
        self.assertEqual(self.atc.screen, 'INDEX')
        self.assertEqual(len(self.service.messages), 1)

    def test_offset_forms_reject_invalid_transfers(self):
        for profile in PROFILES.values():
            for weather in (False, True):
                self.fixture(profile)
                self.app.key(2)
                self.app.key(3)
                if weather:
                    self.app.key(10)
                for value in ('L0', 'R100', '10', 'R1.5', 'LEFT'):
                    self.app.cdu.scratch = value
                    self.app.key(1)
                    self.assertEqual(self.app.cdu.notice, 'INVALID ENTRY')
                    self.assertNotIn('VERIFY>', self.rows()[12])
                    self.app.key(12)
                    self.assertIsNone(self.atc.request_draft)
                for value in ('L1', 'R99'):
                    self.app.cdu.scratch = value
                    self.app.key(1)
                    self.assertEqual(self.atc.request_entry, value + 'NM')
                    self.assertIn('VERIFY>', self.rows()[12])

    def test_only_displayed_entry_and_confirmation_keys_act(self):
        for profile in PROFILES.values():
            for key, value in ((1, 'FL350'), (2, '250'), (3, 'R5'), (4, 'ARTIP')):
                with self.subTest(profile=profile.identifier, key=key):
                    self.fixture(profile)
                    self.app.key(2)
                    self.app.key(key)
                    screen = self.atc.screen
                    self.app.key(12)
                    self.assertEqual(self.atc.screen, screen)
                    self.app.cdu.scratch = value
                    self.app.key(1)
                    rows = self.rows()
                    self.assertNotIn('VERIFY', rows[10])
                    self.assertIn('VERIFY>', rows[12])
                    for blank in (5, 8, 9, 11):
                        self.app.key(blank)
                        self.assertEqual(self.atc.screen, screen)
                        self.assertIsNone(self.atc.request_draft)
                    self.app.key(12)
                    self.assertEqual(self.atc.screen, 'VERIFY REQUEST')
                    self.app.key(11)
                    self.assertEqual(len(self.service.messages), 1)
                    self.assertIn('SEND>', self.rows()[10])
                    self.app.key(12)
                    self.assertEqual(len(self.service.messages), 1)
                    self.app.key(6)
                    self.assertIsNone(self.atc.request_draft)
                    self.assertEqual(self.atc.screen, 'REQUEST')

    def test_voice_retains_5r_only(self):
        from opencmu.profiles.boeing import PEGASUS
        self.fixture(PEGASUS)
        self.app.key(2)
        self.app.key(7)
        self.assertIn('VERIFY>', self.rows()[10])
        self.app.key(12)
        self.assertEqual(self.atc.screen, 'VOICE REQUEST')
        self.app.key(11)
        self.assertEqual(self.atc.screen, 'VERIFY REQUEST')

    def test_read_report_stays_visible_without_unread_indication(self):
        for profile in PROFILES.values():
            self.fixture(profile)
            self.app.key(3)
            self.app.key(4)
            self.assertIn('1 REPORT DUE', self.rows()[7])
            self.app.key(10)
            self.rows()
            self.app.key(2)
            self.assertEqual(self.atc.screen, 'REPORT')
            self.app.key(1)
            self.assertFalse(self.service.unread)
            self.app.key(12)
            self.assertEqual(self.atc.screen, 'REPORT ENTRY')
            self.app.key(6)
            self.app.key(6)
            rows = self.rows()
            self.assertIn('1 REPORT DUE', rows[7])
            self.assertNotIn('NEW MSG', ''.join(rows))
            self.app.key(10)
            self.assertIn('CONFIRM ALTITUDE', self.rows()[2])
            self.app.key(1)
            self.app.cdu.scratch = '310'
            self.app.key(1)
            self.app.key(11)
            self.assertEqual(self.atc.screen, 'REPORT ENTRY')
            self.app.key(12)
            self.rows()
            self.app.key(11)
            self.app.key(6)
            self.assertEqual(self.atc.screen, 'INDEX')
            self.assertNotIn('REPORT DUE', self.rows()[7])

    def test_expect_blank_keys_erase_and_cancel(self):
        for profile in PROFILES.values():
            self.fixture(profile)
            self.app.key(8)
            for key in (2, 3, 7, 11, 12, 28, 29):
                self.app.key(key)
                self.assertEqual(self.atc.screen, 'EXPECT')
                self.assertFalse(self.atc.element_id)
            self.app.key(8)
            self.app.key(5)
            self.assertNotIn('VERIFY>', self.rows()[12])
            self.app.key(10)
            self.app.key(11)
            self.assertEqual(self.atc.screen, 'EXPECT')
            self.app.key(12)
            self.app.key(6)
            self.assertEqual(self.atc.screen, 'EXPECT')
            self.assertFalse(self.atc.element_id)
            self.assertEqual(len(self.service.messages), 1)

    def test_changed_session_during_entry_discards_selection(self):
        for profile in PROFILES.values():
            self.fixture(profile)
            for key in (2, 1, 2, 10):
                self.app.key(key)
            self.app.cdu.scratch = '350'
            self.app.key(1)
            self.service.disconnect()
            self.service.connect('DEMO', 'OTHER')
            self.assertNotIn('VERIFY>', self.rows()[12])
            self.app.key(12)
            self.assertFalse(self.atc.request_entry)
            self.assertFalse(self.atc.reason)
            self.assertIsNone(self.atc.request_draft)
