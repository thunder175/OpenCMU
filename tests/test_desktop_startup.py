"""Startup policies and deployment invariants. No network endpoints."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from opencmu.interfaces.softcdu import live_options, parse_startup
from opencmu.interfaces.startup import CONFIG, LAB, LIVE, LIVE_CPDLC, PREVIEW, Launch, load_preferences, save_preferences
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
        self.assertEqual(self.parse('--live').live_atc, LIVE_CPDLC)
        for flag, name in (('--local-atc','Local ATC'), ('--manual-cpdlc', LIVE_CPDLC),
                           ('--live-sim-cpdlc', LIVE_CPDLC),
                           ('--live-cpdlc','Controlled peer'), ('--kusa-trial','KUSA probe'),
                           ('--response-validation','Response validation')):
            selection = self.parse('--live', flag)
            self.assertEqual((selection.mode, selection.live_atc), (LIVE, name))
        for args in (('--mock-atc', '--live'), ('--response-validation',), ('--live', '--offline')):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.parse(*args)

    def test_configured_live_sim_profile_maps_to_desktop_review(self):
        (self.root/'config.json').write_text(json.dumps({
            'experimental_atc': {'profile': 'live-sim'},
        }))
        self.assertEqual(self.parse('--live').live_atc, LIVE_CPDLC)
        self.assertEqual(self.parse('--live', '--local-atc').live_atc, 'Local ATC')
        with (patch('opencmu.interfaces.softcdu.messagebox.askokcancel', return_value=True),
              patch('opencmu.interfaces.softcdu.resolve_credential', return_value='FIXTURE')):
            options = live_options(None, self.root, self.parse('--live'))
        self.assertEqual(options, {'live': True, 'manual_cpdlc': True, 'credential': 'FIXTURE'})

    def test_saved_preferences_never_restore_live_permission(self):
        save_preferences(self.root, Launch(LIVE, 'Response Validation Mock', 'Pagani fixture', 'KUSA probe'))
        saved = (self.root/'desktop_preferences.json').read_text()
        self.assertNotIn('KUSA', saved)
        self.assertNotIn('Live Simulation', saved)
        self.assertEqual(load_preferences(self.root),
                         Launch(LAB, 'Response Validation Mock', 'Pagani fixture'))

    def test_live_start_requires_launch_consent_and_authorized_validation_config(self):
        with (patch('opencmu.interfaces.softcdu.messagebox.askokcancel', return_value=False),
              patch('opencmu.interfaces.softcdu.resolve_credential') as credential):
            self.assertIsNone(live_options(None, self.root, Launch(LIVE)))
            credential.assert_not_called()
        with patch('opencmu.interfaces.softcdu.messagebox.showerror') as show:
            self.assertIsNone(live_options(None, self.root, Launch(LIVE, live_atc='Response validation')))
            show.assert_called_once()
        (self.root/'config.json').write_text(json.dumps({
            'experimental_atc': {'profile': 'response-validation', 'peer_consent': True, 'peers': ['OCMUT1']}
        }))
        with (patch('opencmu.interfaces.softcdu.messagebox.askokcancel', return_value=True),
              patch('opencmu.interfaces.softcdu.resolve_credential', return_value='FAKE')):
            options = live_options(None, self.root, Launch(LIVE, live_atc='Response validation'))
        self.assertEqual(options['response_config']['peers'], ['OCMUT1'])


class PackagingTests(unittest.TestCase):
    def test_archive_allowlist_and_extracted_launch_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix='OpenCMU release with spaces ') as folder:
            root = Path(folder)
            with contextlib.redirect_stdout(io.StringIO()):
                archive_path = build_release.main(root)
            output = root/'Extracted Runtime'
            with ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                names = archive.namelist()
                self.assertEqual([name for name in names if name.endswith('.bat')], ['Start_OpenCMU.bat'])
                self.assertTrue(all(name in names for name in (
                    'softcdu.py', 'OpenCMU.lua', 'flightfactor_75_76_opencmu.py',
                    'docs/opencmu-page-atlas.html', 'docs/profiles/synthetic-cargo.json', 'requirements.txt')))
                self.assertFalse(any(name.endswith(('.pdf', '.mfproj', 'config.json', 'credentials.json',
                                                    'desktop_preferences.json', 'history.json')) for name in names))
                self.assertIn(b'pushd "%~dp0"', archive.read('Start_OpenCMU.bat'))
                archive.extractall(output)
            result = subprocess.run([sys.executable, str(output/'softcdu.py'), '--help'], cwd=root,
                                    check=True, text=True, capture_output=True, timeout=10)
            self.assertIn('--development-lab', result.stdout)
            self.assertIn('--response-validation', result.stdout)
