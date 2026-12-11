import json
import tempfile
import unittest

from tools.build_page_atlas import ACARS_SCREENS, ATC_SCREENS, build_pages, html_atlas, no_exchange, text_rows
from opencmu.pages.config import SCREENS
from opencmu.core.session import Session
from opencmu.pages.catalog import MENUS, UNAVAILABLE


class PageAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = build_pages()

    def test_catalog_coverage_and_determinism(self):
        names = {(p.system, p.screen) for p in self.pages}
        self.assertTrue(all(('ACARS', name) in names for name in ACARS_SCREENS))
        self.assertTrue(all(('CONFIG', name) in names for name in SCREENS))
        self.assertTrue(all(('ATC', name) in names for name in
                            (ATC_SCREENS - {'REQUEST ENTRY'}) | {'ALTITUDE', 'SPEED', 'ROUTE', 'VOICE'}))
        html = html_atlas(self.pages)
        self.assertEqual(html, html_atlas(build_pages()))
        self.assertNotIn('.pdf', html)

    def test_live_simulation_request_confirmations_are_searchable(self):
        expected = {
            'live simulation altitude': 'REQUEST FL350',
            'live simulation speed': 'REQUEST M.78',
            'live simulation route': 'REQUEST DIRECT TO ARTIP',
        }
        for state, request in expected.items():
            with self.subTest(state=state):
                page = next(p for p in self.pages if p.screen == 'VERIFY REQUEST' and p.state == state)
                rows = text_rows(page.cells)
                self.assertEqual(rows[2].strip(), request)
                self.assertTrue(rows[4].endswith('SIMA'))
                self.assertTrue(rows[6].endswith('PAC42'))
                self.assertTrue(rows[10].endswith('SEND>'))

    def test_kusa_atlas_distinguishes_hub_logon_from_service(self):
        for state, service in (
            ('live simulation KUSA hub logon', 'UNKNOWN'),
            ('live simulation KUSA unavailable', 'UNAVAILABLE'),
            ('live simulation KUSA available', 'AVAILABLE'),
        ):
            with self.subTest(state=state):
                page = next(p for p in self.pages if p.state == state)
                rows = text_rows(page.cells)
                self.assertTrue(rows[2].startswith('KUSA'))
                self.assertEqual(rows[6].strip(), '----')
                self.assertTrue(rows[8].startswith(service))
                self.assertNotIn('LIVE SIMULATION', '\n'.join(rows))
                self.assertTrue(rows[10].endswith('LOGON ACCEPTED'))
        config = next(p for p in self.pages if p.state == 'live simulation KUSA')
        self.assertIn('CPDLC ENABLED', '\n'.join(text_rows(config.cells)))

    def test_transfer_shows_current_and_next_authority_until_correlated_acceptance(self):
        states = {
            'transfer pending with source dialogue': ('SIMA', 'SIMB', 'TRANSFER PENDING'),
            'transfer awaiting next facility': ('', 'SIMB', 'TRANSFER PENDING'),
            'transfer complete': ('SIMB', '', 'TRANSFER COMPLETE'),
        }
        for state, (current, target, status) in states.items():
            with self.subTest(state=state):
                page = next(p for p in self.pages if p.screen == 'LOGON' and p.state == state)
                rows = text_rows(page.cells)
                self.assertEqual(rows[6].strip(), current)
                self.assertEqual(rows[8][20:].strip(), target)
                self.assertEqual(rows[11].strip(), status)

    def test_atc_log_shows_pegasus_summary_and_adjacent_review_key(self):
        page = next(p for p in self.pages if p.state == 'logon denial unread')
        rows = text_rows(page.cells)
        self.assertIn('RX', rows[1])
        self.assertTrue(rows[1].endswith('NEW'))
        self.assertTrue(rows[2].startswith('FLIGHT PLAN NOT HELD'))
        self.assertTrue(rows[2].endswith('>'))
        self.assertEqual(page.cells[24][2], 1)

    def test_telex_reply_and_recent_prompts_stay_with_their_lsks(self):
        expected = {
            'unsent draft protected': (10, 'REPLACE>'),
            'reply to company': (2, 'NEXT>'),
            'manual address outside recents': (1, 'RECENT -/5'),
            'most recent selected': (1, 'RECENT 1/5'),
        }
        states = {p.state: text_rows(p.cells) for p in self.pages if p.state in expected}
        for state, (row, suffix) in expected.items():
            self.assertTrue(states[state][row].endswith(suffix))
        original = next(p for p in self.pages if (p.system, p.screen, p.state) == ('ACARS', 'DETAIL', 'populated'))
        self.assertTrue(text_rows(original.cells)[12].startswith('<RETURN'))
        self.assertTrue(text_rows(original.cells)[12].endswith('REPLY>'))
        excluded = next(p for p in self.pages if p.state == 'loadsheet without reply')
        self.assertNotIn('REPLY>', text_rows(excluded.cells)[12])

    def test_acars_menu_select_and_return(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        session = Session(lambda: None, root=folder.name, exchange=no_exchange)
        session.select(2)
        for parent, choices in MENUS.items():
            if parent == 'ATC HOME':
                continue  # The dedicated ATC service owns this mode.
            for key, (label, target) in choices.items():
                with self.subTest(parent=parent, label=label):
                    session.cdu.screen = parent
                    session.cdu.stack = []
                    rows = text_rows(json.loads(session.render())['Data'])
                    row = 2 * (key if key <= 6 else key - 6)
                    session.key(key)
                    if target in UNAVAILABLE:
                        self.assertEqual(session.cdu.screen, parent)
                        self.assertEqual(session.cdu.notice, 'FUNCTION NOT AVAILABLE')
                        self.assertIn('INOP', rows[row - 1])
                        self.assertNotIn('<' + label if key <= 6 else label + '>', rows[row])
                        continue
                    self.assertEqual(session.cdu.screen, target)
                    session.key(6)
                    self.assertEqual(session.cdu.screen, parent)
        session.cdu.screen = 'ATS'
        session.key(7)
        self.assertEqual(session.cdu.screen, 'ATS')
        self.assertIn('CPDLC VIA MENU ATC', '\n'.join(text_rows(json.loads(session.render())['Data'])))
        session.menu()
        session.key(3)
        self.assertEqual(session.cdu.atc.screen, 'LOGON')

    def test_reference_priority_and_aoc_field_alignment(self):
        def frame(system, screen):
            return next(page for page in self.pages if (page.system, page.screen) == (system, screen))

        logon = frame('ATC', 'LOGON')
        self.assertEqual((logon.reference, logon.figure), ('Pegasus', '17-1 to 17-8'))
        for screen, figure in (('INBOX', '03'), ('DETAIL', '04'), ('ATIS', '39, 40')):
            page = frame('ACARS', screen)
            self.assertEqual((page.reference, page.figure), ('BlueBird v1.01', figure))
        header, first = text_rows(frame('ACARS', 'INBOX').cells)[1:3]
        self.assertEqual(header[10:13], 'UTC')
        self.assertEqual(first[10:15], '12:00')
        self.assertTrue(header.endswith('STATUS'))
        atis = text_rows(frame('ACARS', 'ATIS').cells)
        self.assertTrue(atis[1].endswith('WX SOURCE'))
        self.assertTrue(atis[2].endswith('AUTO>'))
        self.assertEqual(atis[3].strip(), 'D-ATIS TYPE')
        self.assertEqual(atis[4].strip(), '<DEP')
        self.assertEqual(atis[6].strip(), 'SINGLE REPORT')
        for product in ('metar', 'taf'):
            review = next(page for page in self.pages if page.state == product + ' bulletin')
            rows = text_rows(review.cells)
            self.assertIn(product.upper(), rows[1])
            self.assertNotIn('SERVER', '\n'.join(rows))


    def test_renderer_has_no_cropped_or_overwritten_layout_text(self):
        for page in self.pages:
            with self.subTest(screen=page.screen, state=page.state):
                self.assertEqual(page.audit, ())
                rows = text_rows(page.cells)
                self.assertEqual(len(rows), 14)
                self.assertTrue(all(len(row) == 24 for row in rows))
                self.assertTrue(rows[0].strip())
                if page.system == 'ATC' and page.screen == 'INDEX':
                    self.assertEqual(rows[0].strip(), 'ATC INDEX')
                    self.assertTrue(rows[4].startswith('<REQUEST'))
                    self.assertTrue(rows[8].startswith('<LOG'))
                    self.assertTrue(rows[10].startswith('<LOGON/STATUS'))
