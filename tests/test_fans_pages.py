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
