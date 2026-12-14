"""Exercise the local CDU boundary without a network, database or simulator."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from opencmu.core.session import Session
from opencmu.profiles.registry import PROFILES
from opencmu.services.virtual_atc import VirtualATC
from opencmu.services.cpdlc_lab import ProtocolLabATC
from opencmu.services.mock_atc import MockNetworkATC
from opencmu.services.live_atc import LiveATC
from opencmu.services.telemetry.fixtures import FixtureTelemetry
from tools.build_page_atlas import text_rows


class LocalOceanic(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exchange = Mock(side_effect=AssertionError('external exchange'))
        self.addCleanup(self.exchange.assert_not_called)

    def start(self, profile=None):
        self.now = 100
        self.telemetry = FixtureTelemetry(clock=lambda: self.now)
        self.telemetry.choose('Cruise')
        self.svc = VirtualATC(self.root / 'history', structured_requests=True)
        self.svc.periodic.clock = lambda: self.now
        self.app = Session(lambda: None, root=self.root, presentation=profile, atc_service=self.svc,
                           telemetry=self.telemetry, exchange=self.exchange)
        self.c = self.app.cdu
        self.app.select(1)
        self.assertTrue(self.svc.connect('DEMO', 'TEST1'))
        self.c.atc.go('INDEX')
        self.assertIn('POS RPT>', self.frame())

    def frame(self):
        return '\n'.join(text_rows(json.loads(self.app.render())['Data']))

    def press(self, code, text=''):
        self.c.scratch = text
        self.app.key(code)
        return self.frame()

    def fill(self, speed=None):
        self.press(7)
        for code, text in ((1, 'ALPHA'), (7, '2359'), (2, '340'), (3, 'BRAVO'), (9, '0012'), (4, 'CHARL')):
            self.press(code, text)
        if speed:
            self.press(8, speed)
        self.assertIn('VERIFY>', self.frame())

    def test_profiles_and_history(self):
        for profile in PROFILES.values():
            self.start(profile)
            entry = self.press(7)
            current = profile.identifier == 'boeing-747-400'
            self.assertIn('CUR ALT' if current else 'LAST ALT', entry)
            self.assertEqual('FL350' in entry, current)
            self.assertIn('INVALID ENTRY', self.press(9, '2460'))
            self.assertIn('FL330*', self.press(2, '330'))
            self.assertNotIn('FL330', self.press(2, 'DELETE'))
            self.press(6)
            self.fill()
            before = len(self.svc.messages)
            self.assertIn('RECORD>', self.press(12))
            self.assertIn('VERIFY>', self.press(6))
            self.assertEqual(len(self.svc.messages), before)
            self.app.key(12)
            self.app.key(11)  # review not rendered
            self.assertEqual(len(self.svc.messages), before)
            self.assertIn('RECORD>', self.frame())
            self.press(11)
            self.assertEqual(len(self.svc.messages), before+1)
            message = self.svc.messages[-1]
            self.assertIn(('CURRENT' if current else 'LAST') + ' ALT FL340 MAN', message.body)
            self.assertEqual(message.status, 'INFO')
            restored = VirtualATC(self.root/'history', structured_requests=True)
            self.assertEqual(restored.archive[-1].body, message.body)
            self.assertFalse(restored.pending)
            self.assertFalse(restored.active)

    def test_expiry_and_disconnect(self):
        self.start()
        self.fill()
        self.press(12)
        self.now += 89
        self.assertIn('RECORD>', self.frame())
        self.now += 1
        self.assertNotIn('RECORD>', self.press(11))
        self.assertEqual(len(self.svc.messages), 1)
        self.press(6)
        self.press(12)
        self.svc.disconnect()
        self.svc.connect('DEMO', 'TEST1')
        self.assertIn('CONTEXT CHANGED', self.press(11))
        self.assertEqual(len(self.svc.messages), 1)

    def test_contract_runs_off_page_and_never_persists(self):
        self.start()
        path = self.root/'history'
        before = path.read_bytes()
        self.assertIn('ADS LAB>', self.press(5))
        self.assertIn('OFFER>', self.press(29))
        self.assertIn('ACCEPT>', self.press(7))
        self.assertIn('ACTIVE', self.press(11))
        self.press(28)
        self.now += 10
        self.app.update_oceanic()
        self.assertEqual(self.svc.periodic.count, 1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(VirtualATC(path, structured_requests=True).periodic.state, 'OFF')
        self.assertIn('ACTIVE', self.press(10))
        self.assertIn('OFF', self.press(5))
        self.press(7)
        self.press(11)
        self.telemetry.choose('Aircraft reload')
        self.app.update_oceanic()
        self.assertEqual(self.svc.periodic.state, 'OFF')
        self.assertIn('CONTEXT CHANGED', self.frame())
        self.assertEqual(path.read_bytes(), before)

    def test_transport_and_revocation(self):
        self.start()
        self.c.link.mode = "live"  # synthetic exchange stays blocked
        for service in (MockNetworkATC(structured_requests=True), ProtocolLabATC(structured_requests=True),
                        LiveATC(self.c.link), LiveATC(self.c.link, validation_peers=['OCMUT1'])):
            self.c.atc.service = service
            self.assertNotIn('POS RPT>', self.frame())
            self.press(7)
            self.assertEqual(self.c.atc.screen, 'INDEX')
            self.assertFalse(service.capabilities.local_oceanic)
        self.c.atc.service = self.svc
        self.press(2)
        self.press(3)
        self.press(1, 'L20')
        self.svc.capabilities = replace(self.svc.capabilities, expanded_requests=False)
        self.assertIn('OFFSET INOP', self.press(12))
        self.assertIn('ATC REQUEST', self.press(6))

    def test_same_context_pause_requires_explicit_resume(self):
        self.start()
        self.press(5)
        self.press(10)
        self.press(7)
        self.press(11)
        lab = self.svc.periodic
        self.telemetry.values['paused'] = True
        self.now += 10
        self.app.update_oceanic()
        self.assertIn('SUSPENDED', self.frame())
        self.telemetry.values['paused'] = False
        self.now += 50
        self.app.update_oceanic()
        self.assertEqual(lab.count, 0)
        self.assertIn('RESUME>', self.frame())
        self.press(11)
        self.assertEqual(lab.deadline, self.now + 10)
        self.svc.disconnect()
        self.now += 10
        self.app.update_oceanic()
        self.assertEqual(lab.state, 'OFF')
        self.assertIsNone(lab.last)

    def test_revocation_discards_position_review(self):
        self.start()
        self.fill()
        self.press(12)
        original = self.svc.capabilities
        self.svc.capabilities = replace(original, local_oceanic=False)
        self.assertIn('CONTEXT CHANGED', self.frame())
        self.svc.capabilities = original
        self.press(11)
        self.assertEqual(len(self.svc.messages), 1)

    def activate(self):
        self.c.atc.go('INDEX')
        self.press(5)
        self.press(10)
        self.press(7)
        self.assertIn('ACTIVE', self.press(11))
        self.press(6)
        self.press(6)

    def test_completed_and_incomplete_legs_end_reviews_and_contracts(self):
        from opencmu.services.oooi import Event
        for normal in (True, False):
            with self.subTest(normal=normal):
                self.start()
                lifecycle = self.app.lifecycle
                lifecycle.start('TEST1', 'KSEA', 'KPDX')
                self.activate()
                serial = self.svc.periodic.serial
                self.fill()
                self.assertIn('RECORD>', self.press(12))
                review = self.c.atc.oceanic.review
                if normal:
                    for i, name in enumerate(('OUT', 'OFF', 'ON', 'IN')):
                        lifecycle.capture(name, Event(100+i, None, 'MAN', 'CDU'))
                    self.assertEqual(self.svc.periodic.state, 'OFF')
                    lifecycle.finish()
                else:
                    lifecycle.close_incomplete()
                self.assertTrue(lifecycle.record.complete)
                self.assertEqual(self.svc.periodic.state, 'OFF')
                self.assertIsNone(self.svc.periodic.deadline)
                self.assertIsNone(self.svc._position_review)
                self.assertIn('CONTEXT CHANGED', self.press(11))
                self.c.atc.go('INDEX')
                self.assertNotIn('POS RPT>', self.press(7))
                self.assertNotIn('ADS LAB>', self.press(5))
                self.press(10)
                self.assertEqual(self.c.atc.screen, 'LOGON')
                self.now += 20
                self.app.update_oceanic()
                self.assertIsNone(self.svc.periodic.last)
                lifecycle.start('TEST1', 'KPDX', 'KSEA')
                self.assertEqual(self.svc.periodic.state, 'OFF')
                self.activate()
                self.assertGreater(self.svc.periodic.serial, serial)
                self.assertNotEqual(review.context, self.svc.periodic.owner)
                self.assertEqual(len(self.svc.messages), 1)

    def test_standalone_to_leg_and_restored_closed_record(self):
        self.start()
        self.activate()
        self.app.lifecycle.start('TEST1', 'KSEA', 'KPDX')
        self.assertEqual(self.svc.periodic.state, 'OFF')
        self.activate()
        self.app.lifecycle.close_incomplete()
        restored = VirtualATC(structured_requests=True)
        restored.connect('DEMO', 'TEST1')
        app = Session(lambda: None, root=self.root, lifecycle_owner=self.app,
                      atc_service=restored, exchange=self.exchange)
        self.assertFalse(restored.oceanic_ready)
        self.assertEqual(restored.periodic.state, 'OFF')
        app.lifecycle.start('TEST1', 'KPDX', 'KSEA')
        self.assertTrue(restored.oceanic_ready)
        self.assertEqual(restored.periodic.state, 'OFF')

    def test_frozen_values_survive_realistic_review_delay(self):
        self.start()
        self.fill()
        first = self.press(12)
        self.assertIn('290 KT', first)
        self.telemetry.values['indicated_airspeed_kt'] = 310
        self.now += 45
        self.app.update_oceanic()
        self.assertIn('290 KT', self.frame())
        self.assertNotIn('310 KT', self.frame())
        self.press(11)
        body = self.svc.messages[-1].body
        self.assertIn('290 KT CALC', body)
        self.assertIn('ATA 2359Z MAN', body)

    def test_interrupted_review_needs_new_verification_even_after_recovery(self):
        self.start()
        self.fill()
        self.press(12)
        self.telemetry.values['wind_speed_kt'] = -1
        self.now += 1
        self.app.update_oceanic()
        self.telemetry.values['wind_speed_kt'] = 25
        self.now += 1
        self.app.update_oceanic()
        self.assertNotIn('RECORD>', self.press(11))
        self.assertEqual(len(self.svc.messages), 1)
        self.press(6)
        self.assertIn('RECORD>', self.press(12))
        self.telemetry.values['paused'] = True
        self.now += 1
        self.assertNotIn('RECORD>', self.frame())
        self.telemetry.values['paused'] = False
        self.now += 1
        self.assertNotIn('RECORD>', self.frame())

    def test_manual_only_needs_no_stream_but_review_still_expires(self):
        self.start()
        self.telemetry.choose('Disconnected')
        self.fill(speed='.78')
        self.assertIn('RECORD>', self.press(12))
        self.now += 90
        self.assertNotIn('RECORD>', self.press(11))
        self.assertIn('2359Z*', self.press(6))
        self.press(12)
        self.now += 55
        self.press(11)
        self.assertIn('M.78 MAN', self.svc.messages[-1].body)

    def test_geographic_review_and_unavailable_fuel(self):
        from opencmu.services.position import WaypointKind
        for profile in PROFILES.values():
            self.start(profile)
            self.telemetry.values['fuel_kg'] = 98765
            self.now += 1
            self.fill()
            self.assertIn('INVALID ENTRY', self.press(3, '9001N010W'))
            self.assertIn('BRAVO*', self.frame())
            for key, text in ((1, '4730N110W'), (3, 'N8959.9W17959.9'), (4, '46N120W')):
                self.press(key, text)
            for frame in (self.frame(), self.press(12)):
                self.assertIn('8959.9N17959.9W*', frame)
                self.assertIn('LAST FUEL INOP', frame)
                self.assertNotIn('98765', frame)
            entries = dict(self.c.atc.oceanic.review.entries)
            self.assertEqual(entries['to'].waypoint_kind, WaypointKind.GEOGRAPHIC)
            self.assertNotIn('fuel', entries)
            self.press(11)
            self.assertIn('TO 8959.9N17959.9W MAN', self.svc.messages[-1].body)
            self.assertNotIn('FUEL', self.svc.messages[-1].body)
