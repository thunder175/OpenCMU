"""Startup policies and deployment invariants. No network endpoints."""
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from opencmu.core.configuration import initialize_settings
from opencmu.core.session import Session
from opencmu.interfaces.softcdu import live_options, open_config_directory, parse_startup
from opencmu.interfaces.startup import CONFIG, LAB, LIVE, PREVIEW, Launch, load_preferences, save_preferences
from tools import build_release


class StartupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root/'config.json').write_text(json.dumps({
            'mode': 'live', 'experimental_atc': {'profile': 'manual'},
            'simbrief': {'username': 'PRIVATE-TEST'},
        }))

    def parse(self, *args):
        return parse_startup(['--settings-dir', str(self.root), *args])[1]

    def test_default_and_legacy_operating_choices(self):
        self.assertIsNone(self.parse())
        self.assertEqual(self.parse('--offline'), Launch(LAB, transport='Local ATC'))
        self.assertEqual(self.parse('--development-lab').transport, 'Protocol Lab')
        self.assertEqual(self.parse('--protocol-lab').transport, 'Protocol Lab')
        self.assertEqual(self.parse('--mock-atc').transport, 'Mock ATC')
        self.assertEqual(self.parse('--preview-integrated').mode, PREVIEW)
        self.assertEqual(self.parse('--configuration').mode, CONFIG)
        self.assertEqual(self.parse('--live'), Launch(LIVE))
        for args in (('--mock-atc', '--live'), ('--live', '--offline'), ('--live', '--kusa-trial')):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.parse(*args)

    def test_saved_preferences_never_restore_live_permission(self):
        save_preferences(self.root, Launch(LIVE, 'Response Validation Mock', 'Pagani fixture'))
        saved = (self.root/'desktop_preferences.json').read_text()
        self.assertNotIn('KUSA', saved)
        self.assertNotIn('Live Simulation', saved)
        self.assertEqual(load_preferences(self.root),
                         Launch(LAB, 'Response Validation Mock', 'Pagani fixture'))

    def test_live_start_requires_consent_before_credential_access(self):
        with (patch('opencmu.interfaces.softcdu.messagebox.askokcancel', return_value=False),
              patch('opencmu.interfaces.softcdu.resolve_credential') as credential):
            self.assertIsNone(live_options(None, self.root))
            credential.assert_not_called()
        with (patch('opencmu.interfaces.softcdu.messagebox.askokcancel', return_value=True),
              patch('opencmu.interfaces.softcdu.resolve_credential', return_value='FIXTURE')):
            self.assertEqual(live_options(None, self.root), {'live': True, 'credential': 'FIXTURE'})

    def test_credential_prompt_is_masked_and_discards_cancel(self):
        with (patch('opencmu.interfaces.softcdu.messagebox.askokcancel', return_value=True),
              patch('opencmu.interfaces.softcdu.resolve_credential', return_value=''),
              patch('opencmu.interfaces.softcdu.simpledialog.askstring', side_effect=['  FIXTURE ', None]) as prompt):
            self.assertEqual(live_options(None, self.root), {'live': True, 'credential': 'FIXTURE'})
            self.assertIsNone(live_options(None, self.root))
            self.assertEqual(prompt.call_args.kwargs['show'], '*')
        self.assertFalse((self.root/'credentials.json').exists())

    def test_defaults_preserve_existing_and_malformed_files(self):
        custom = self.root/'Custom profile with spaces'
        (custom/'logs').mkdir(parents=True)
        self.assertEqual(initialize_settings(custom), '')
        self.assertEqual(json.loads((custom/'config.json').read_text()), {'mode': 'demo'})
        original = (self.root/'config.json').read_bytes()
        self.assertEqual(initialize_settings(self.root), '')
        self.assertEqual((self.root/'config.json').read_bytes(), original)
        for invalid in (b'{broken', b'[]', b'{"mode":"unknown"}'):
            (custom/'config.json').write_bytes(invalid)
            self.assertEqual(initialize_settings(custom), 'CHECK CONFIG FILE')
            self.assertEqual((custom/'config.json').read_bytes(), invalid)
        with patch('opencmu.core.configuration.os.link', side_effect=PermissionError):
            readonly = self.root/'Readonly'
            self.assertEqual(initialize_settings(readonly), 'CONFIG FILE ACCESS ERROR')
            self.assertFalse(list(readonly.iterdir()))

    def test_defaults_do_not_overwrite_a_concurrent_creator(self):
        custom = self.root/'race'
        def competing_write(source, target):
            target.write_text('{"mode":"live"}')
            raise FileExistsError
        with patch('opencmu.core.configuration.os.link', side_effect=competing_write):
            self.assertEqual(initialize_settings(custom), '')
        self.assertEqual(json.loads((custom/'config.json').read_text()), {'mode': 'live'})

    def test_config_directory_uses_custom_absolute_path(self):
        folder = self.root/'Custom OpenCMU Profile'
        folder.mkdir()
        if os.name == 'nt':
            with patch('opencmu.interfaces.softcdu.os.startfile') as launch:
                open_config_directory(folder)
                launch.assert_called_once_with(str(folder.resolve()))
        else:
            with (patch('opencmu.interfaces.softcdu.sys.platform', 'linux'),
                  patch('opencmu.interfaces.softcdu.subprocess.Popen') as launch):
                open_config_directory(folder)
                self.assertEqual(launch.call_args.args[0], ['xdg-open', str(folder.resolve())])

    def test_simbrief_setup_saves_reviewed_identifier_without_copying_private_settings(self):
        session = Session(lambda: None, root=self.root)
        session.config()
        session.key(2)
        session.key(1)
        session.cdu.scratch = 'BADID'
        session.key(2)
        self.assertEqual(session.cdu.notice, 'INVALID ENTRY')
        session.cdu.scratch = '123456'
        session.key(2)
        session.key(11)
        self.assertEqual(json.loads((self.root/'config.json').read_text())['simbrief'],
                         {'username': 'PRIVATE-TEST'})
        session.key(11)
        saved = json.loads((self.root/'config.json').read_text())
        self.assertEqual(saved['simbrief'], {'pilot_id': '123456'})
        self.assertEqual(saved['experimental_atc'], {'profile': 'manual'})
        self.assertTrue(session.cdu.config.restart_required)
        restarted = Session(lambda: None, root=self.root)
        self.assertEqual(restarted.flight.simbrief.params, {'userid': '123456'})
        restarted.config()
        restarted.key(2)
        restarted.key(1)
        restarted.cdu.scratch = 'SIM/USER'
        restarted.key(1)
        restarted.key(11)
        restarted.key(11)
        self.assertEqual(json.loads((self.root/'config.json').read_text())['simbrief'],
                         {'username': 'SIM/USER'})


class PackagingTests(unittest.TestCase):
    def test_archive_allowlist_and_extracted_launch_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix='OpenCMU release with spaces ') as folder:
            root = Path(folder)
            with contextlib.redirect_stdout(io.StringIO()):
                archive_path = build_release.main(root)
            self.assertEqual(archive_path.with_suffix('.zip.sha256').read_text().split(),
                             [sha256(archive_path.read_bytes()).hexdigest(), archive_path.name])
            output = root/'Extracted Runtime'
            with ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                names = archive.namelist()
                self.assertEqual([name for name in names if name.endswith('.bat')], ['Start_OpenCMU.bat'])
                self.assertTrue(all(name in names for name in (
                    'softcdu.py', 'OpenCMU.lua', 'flightfactor_75_76_opencmu.py',
                    'docs/opencmu-page-atlas.html', 'docs/HOPPIE_ICD.md', 'docs/profiles/synthetic-cargo.json',
                    'docs/V093_ACCEPTANCE.md', 'docs/V094_ASSESSMENT.md', 'docs/747_PROFILE_COMPARISON.md', 'ROADMAP.md',
                    'docs/EVENT_QUICK_START.md', 'docs/V091B_ASSESSMENT.md', 'docs/V091C_ASSESSMENT.md',
                    'requirements.txt', 'LICENSE')))
                self.assertFalse(any(name.endswith(('.pdf', '.mfproj', 'config.json', 'credentials.json',
                                                    'desktop_preferences.json', 'history.json',
                                                    'telex_recipient_history.lock')) for name in names))
                self.assertIn(b'pushd "%~dp0"', archive.read('Start_OpenCMU.bat'))
                self.assertEqual(archive.read('docs/opencmu-page-atlas.html'),
                                 (root/'opencmu-page-atlas.html').read_bytes())
                archive.extractall(output)
            result = subprocess.run([sys.executable, str(output/'softcdu.py'), '--help'], cwd=root,
                                    check=True, text=True, capture_output=True, timeout=10)
            self.assertIn('--development-lab', result.stdout)
            self.assertIn('--live', result.stdout)
            new_profile, old_profile = root/'new profile', root/'existing profile'
            old_profile.mkdir()
            previous = b'{"mode":"live","simbrief":{"pilot_id":"123456"},"display":{"diagnostic_mode":true}}'
            (old_profile/'config.json').write_bytes(previous)
            command = ('from pathlib import Path; import sys; '
                       'from opencmu.core.configuration import initialize_settings; '
                       'assert not initialize_settings(Path(sys.argv[1]))')
            for profile in (new_profile, old_profile):
                subprocess.run([sys.executable, '-c', command, str(profile)], cwd=output,
                               check=True, capture_output=True, timeout=10)
            self.assertEqual(json.loads((new_profile/'config.json').read_text()), {'mode': 'demo'})
            self.assertEqual((old_profile/'config.json').read_bytes(), previous)


class DiagnosticPrivacyTests(unittest.TestCase):
    def test_summary_uses_only_allowlisted_fields(self):
        from types import SimpleNamespace
        from opencmu.interfaces.softcdu import Emulator
        from opencmu.services.telemetry.model import NullTelemetry

        stub = SimpleNamespace(live=True, link=SimpleNamespace(active='PRIVATECALL', _credential='SECRET'),
                               session=SimpleNamespace(telemetry=NullTelemetry(), flight_store=None))
        summary = Emulator.diagnostic_summary(stub)
        self.assertTrue(summary['connected'])
        self.assertEqual(summary['telemetry_state'], 'DISABLED')
        self.assertNotIn('SECRET', repr(summary))
        self.assertNotIn('PRIVATECALL', repr(summary))
