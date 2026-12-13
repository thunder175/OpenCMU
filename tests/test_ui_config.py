"""Shared CDU configuration and data-only airline portability."""
from pathlib import Path
import json
import tempfile
import unittest

from opencmu.core.session import Session
from opencmu.pages.config import INDEX, TITLES
from opencmu.pages.diagnostics import DETAILS
from opencmu.services.airline_portable import decode_profile
from tools.airline_profile import transfer
from tools.build_page_atlas import no_exchange, text_rows


class ConfigTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = self.root/'config.json'
        self.credentials = self.root/'credentials.json'
        self.credentials.write_text('{"hoppie_code":"DO-NOT-SHOW"}')
        self.session = self.compose()
        self.c = self.session.cdu

    def compose(self):
        session = Session(lambda: None, root=self.root, exchange=no_exchange)
        session.menu()
        session.key(10)
        return session

    def keys(self, *keys):
        for key in keys:
            self.session.key(key)

    def text(self):
        return '\n'.join(text_rows(json.loads(self.session.render())['Data']))

    def review(self):
        pages = [self.text()]
        while self.c.page < len(self.c.config.review_pages())-1:
            self.keys(29)
            pages.append(self.text())
        return '\n'.join(pages)

    def test_menu_round_trips_and_read_only_fields(self):
        for key, (label, target) in INDEX.items():
            with self.subTest(target=target):
                self.keys(key)
                self.assertEqual(self.c.screen, target)
                self.assertEqual(self.text().splitlines()[0].strip(), TITLES.get(target, 'ACARS LINK STATUS'))
                self.assertNotIn('DO-NOT-SHOW', self.text())
                self.keys(6)
                self.assertEqual(self.c.screen, 'SYSTEM CONFIG')
        self.keys(3, 1)
        self.assertIn('SELECTED PROFILE', self.text())
        self.assertIn('757/767 PEGASUS', self.text())
        self.assertFalse(self.config.exists())

    def test_diagnostics_defaults_off_and_persists_without_exposing_settings(self):
        original = {'mode': 'demo', 'display': {'private': 'DO-NOT-SHOW'},
                    'simbrief': {'username': 'DO-NOT-SHOW'}}
        self.config.write_text(json.dumps(original))
        self.keys(5, 11)
        self.assertEqual(self.c.screen, 'CONFIG DIAGNOSTICS')
        self.assertIn('<OFF', self.text())
        self.assertIn('ATIS RESULTS>', self.text())
        self.assertNotIn('DETAILS>', self.text())
        self.session.link.active = 'FIXTURE'  # A display preference can change during a session.
        self.keys(1)
        self.assertIn('<ON', self.text())
        saved = json.loads(self.config.read_text())
        self.assertEqual(saved, {**original, 'display': {**original['display'], 'diagnostic_mode': True}})
        self.keys(11)
        self.assertEqual(self.c.screen, DETAILS)
        self.assertIn('OFFLINE FIXTURE', self.text())
        self.session.link.poll_failures = 4
        self.session.link.next_poll = 99
        self.assertIn('360-600 SEC', self.text())
        self.session.link.error = 'UNRECOGNIZED DO-NOT-SHOW'
        self.keys(29)
        self.assertIn('CURRENT LINK ERROR', self.text())
        self.assertIn('LINK ERROR', self.text())
        self.assertNotIn('DO-NOT-SHOW', self.text())
        self.keys(29)
        self.assertIn('SOFTWARE CDU', self.text())
        self.assertNotIn('DO-NOT-SHOW', self.text())
        reopened = self.compose()
        self.session, self.c = reopened, reopened.cdu
        self.keys(5)
        self.assertIn('<ON', self.text())
        self.keys(1)
        self.assertIn('<OFF', self.text())
        self.assertFalse(self.compose().cdu.config.diagnostic_mode)

    def test_diagnostic_preference_leaves_invalid_config_intact(self):
        invalid = b'{"display": "invalid"}'
        self.config.write_bytes(invalid)
        self.keys(5, 1)
        self.assertIn('CHECK DISPLAY CONFIG', self.text())
        self.assertIn('<OFF', self.text())
        self.assertEqual(self.config.read_bytes(), invalid)

    def test_stage_save_restart_and_optional_parser(self):
        self.keys(10, 2, 11)
        self.assertIn('VERIFY AIRLINE SAVE', self.text())
        self.assertFalse(self.config.exists())
        self.keys(11)
        self.assertIn('REVIEW ALL PAGES', self.text())
        review = self.review()
        for value in ('PGI', 'PACLD', 'REQ LS', 'pagani', 'LOADSHEET', 'dispatch'):
            self.assertIn(value, review)
        self.keys(11)
        self.assertIn('RESTART REQUIRED', self.text())
        self.assertIsNone(self.session.link.loadsheet)
        pagani = self.compose()
        self.assertTrue(pagani.link.loadsheet.structured)
        self.assertEqual(pagani.link.loadsheet.profile.load_control, 'PACLD')
        self.assertEqual(pagani.cdu.fields['flight'], '')
        self.session, self.c = pagani, pagani.cdu
        self.keys(7, 4, 11)
        self.review()
        self.keys(11)
        self.assertTrue(pagani.link.loadsheet.structured)
        raw = self.compose()
        self.assertFalse(raw.link.loadsheet.structured)

    def test_custom_scratchpad_validation_and_cancel(self):
        self.keys(7, 1)
        self.c.scratch = 'A/B'
        self.keys(3)
        self.assertEqual(self.c.notice, 'CHECK LOAD CONTROL')
        self.assertEqual(self.c.scratch, 'A/B')
        self.c.scratch = 'TEST123'
        self.keys(3)
        self.assertEqual(self.c.config.staged['load_control'], 'TEST123')
        self.keys(6, 11, 12)
        self.assertEqual(self.c.screen, 'SYSTEM CONFIG')
        self.assertFalse(self.config.exists())
        self.keys(4, 1)
        self.assertIn('NO ADDRESS', self.text())

    def test_legacy_migration_templates_and_active_link_save_guard(self):
        self.config.write_text(json.dumps({
            'mode': 'demo', 'unrecognized': {'keep': True},
            'airline': {'preset': 'pagani-air-cargo', 'dispatch': 'testdisp', 'future_airline_key': 123},
        }))
        self.session = self.compose()
        self.c = self.session.cdu
        self.assertEqual(self.c.recipients['DISPATCH'], 'TESTDISP')
        self.keys(7, 1)
        self.c.scratch = 'TST'
        self.keys(2, 6, 3, 1)
        self.c.scratch = 'SIM TEST'
        self.keys(1, 6, 6, 11)
        self.assertIn('SIM TEST', self.review())
        self.session.link.active = 'OTHER123'
        self.keys(11)
        self.assertIn('END SESSION FIRST', self.text())
        self.session.link.active = ''
        self.keys(11)
        saved = json.loads(self.config.read_text())
        self.assertEqual(saved['unrecognized'], {'keep': True})
        self.assertEqual(saved['airline']['future_airline_key'], 123)
        self.assertEqual(saved['airline']['icao_prefix'], 'TST')
        self.assertEqual(saved['airline']['templates'], {'telex': 'SIM TEST'})
        self.assertEqual(self.credentials.read_text(), '{"hoppie_code":"DO-NOT-SHOW"}')
        restarted = self.compose()
        restarted.select(2)
        restarted.cdu.go('TELEX')
        self.assertEqual(restarted.cdu.fields['flight'], '')
        restarted.key(2)
        self.assertEqual(restarted.cdu.drafts['TELEX'][0], 'SIM TEST')
        self.assertTrue(restarted.link.actions.empty())

    def test_legacy_unaddressed_dispatch_keeps_manual_entry(self):
        self.config.write_text('{"airline":{"preset":"pagani-air-cargo"}}')
        session = self.compose()
        session.select(2)
        session.cdu.go('COMMS')
        session.key(7)
        self.assertEqual(session.cdu.screen, 'DISPATCH')
        self.assertEqual(session.cdu.recipients['DISPATCH'], '')
        self.assertTrue(session.link.actions.empty())

    def test_pagani_defaults_match_cdu_import_and_legacy(self):
        self.keys(10, 2, 11)
        self.review()
        self.keys(11)
        via_cdu = self.compose().cdu.airline
        self.config.write_text('{"airline":{"preset":"pagani-air-cargo"}}')
        via_legacy = self.compose().cdu.airline
        self.config.unlink()
        profile = self.root/'preset.json'
        profile.write_text('{"schema":"opencmu-airline-profile","version":1,"airline":{"preset":"pagani-air-cargo"}}')
        transfer('import', self.root, profile)
        via_import = self.compose().cdu.airline
        self.assertEqual(via_cdu, via_legacy)
        self.assertEqual(via_cdu, via_import)
        self.assertEqual(via_cdu.icao_prefix, 'PGI')
        self.assertEqual(via_cdu.services, ('loadsheet', 'dispatch'))
        self.assertEqual(via_cdu.dispatch, '')
        overrides = {'preset': 'pagani-air-cargo', 'icao_prefix': 'PAC', 'load_control': 'MYLOAD',
                     'loadsheet_format': '', 'services': ['loadsheet'], 'dispatch': 'SIMDISP'}
        self.config.write_text(json.dumps({'airline': overrides}))
        self.assertEqual(self.compose().cdu.airline.icao_prefix, 'PAC')
        doc = json.loads(profile.read_text())
        profile.write_text(json.dumps({**doc, 'airline': overrides}))
        transfer('import', self.root, profile)
        imported = self.compose()
        self.assertEqual(imported.cdu.airline.icao_prefix, 'PAC')
        self.assertEqual(imported.link.loadsheet.profile.load_control, 'MYLOAD')
        self.assertFalse(imported.link.loadsheet.structured)
        self.assertNotIn('DISPATCH', imported.cdu.drafts)

    def test_malformed_config_and_concurrent_edit_do_not_overwrite(self):
        original = b'{ malformed'
        self.config.write_bytes(original)
        self.keys(7, 1, 11)
        self.assertIn('CHECK CONFIG FILE', self.text())
        self.assertEqual(self.config.read_bytes(), original)
        self.config.write_text('{}')
        self.keys(12, 10, 2, 11)
        self.review()
        self.config.write_text('{"other":true}')
        self.keys(11)
        self.assertIn('REOPEN CONFIG TO UPDATE', self.text())
        self.assertEqual(self.config.read_text(), '{"other":true}')


class PortabilityTests(unittest.TestCase):
    def test_export_only_airline_fields_and_import_preserves_private_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'config.json'
            saved = {'simbrief': {'username': 'PRIVATE-NAME'}, 'experimental_atc': {'profile': 'manual'},
                     'airline': {'preset': 'custom', 'name': 'Synthetic', 'private': 'SECRET'}}
            source.write_text(json.dumps(saved))
            path = root/'portable.json'
            transfer('export', root, path)
            self.assertNotIn('PRIVATE-NAME', path.read_text())
            self.assertNotIn('SECRET', path.read_text())
            self.assertNotIn('experimental_atc', path.read_text())
            transfer('import', root, path)
            self.assertEqual(json.loads(source.read_text())['experimental_atc'], saved['experimental_atc'])

    def test_reject_unsupported_schema_and_values(self):
        valid = {'schema': 'opencmu-airline-profile', 'version': 1, 'airline': {'preset': 'custom'}}
        for bad in ({'dispatch': 'A/?'}, {'icao_prefix': 'BAD1'}, {'loadsheet_format': 'external-script'},
                    {'templates': {'telex': 'BAD\tCONTROL'}}, {'templates': {'exec': 'BAD'}},
                    {'services': ['unsupported']}, {'experimental_atc': {'profile': 'response-validation'}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decode_profile({**valid, 'airline': bad})
        with self.assertRaises(ValueError):
            decode_profile({**valid, 'version': True})
