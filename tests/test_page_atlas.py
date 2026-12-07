import tempfile
import unittest

from tools.build_page_atlas import ACARS_SCREENS, ATC_SCREENS, build_pages, html_atlas, no_exchange, text_rows
from opencmu.pages.config import SCREENS
from opencmu.core.session import Session
from opencmu.pages.catalog import MENUS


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
                    session.key(key)
                    self.assertEqual(session.cdu.screen, target)
                    session.key(6)
                    self.assertEqual(session.cdu.screen, parent)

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
