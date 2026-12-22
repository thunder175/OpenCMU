"""Native route defaults in both existing local POS RPT presentations."""
import unittest

from tests.test_native_fmc_adapters import contract, packet
from tests import test_oceanic_cdu as oceanic_test
from opencmu.aircraft.native_fmc import NativeRoutes
from opencmu.profiles.registry import PROFILES


class NativeCDUTests(unittest.TestCase):
    def test_both_profiles_review_manual_override_and_leg_end(self):
        for profile in PROFILES.values():
            with self.subTest(profile=profile.identifier):
                harness = oceanic_test.LocalOceanic()
                harness.setUp()
                self.addCleanup(harness.doCleanups)
                harness.start(profile)
                routes = harness.telemetry.routes = NativeRoutes((contract(),))
                harness.app.lifecycle.start('TEST1', 'KJFK', 'EGLL')
                leg = harness.app.lifecycle.record.identifier
                self.assertEqual(routes.leg, leg)
                self.assertTrue(routes.ingest(packet(), contract().aircraft_path, 1, 100))
                harness.now = 101
                self.assertTrue(routes.ingest(packet(event_sequence=1), contract().aircraft_path, 1, 101))
                frame = harness.press(7)
                self.assertIn('ALPHA', frame)
                self.assertIn('2359Z', frame)
                self.assertIn('0012Z', frame)
                self.assertIn('FL350' if profile.identifier == 'boeing-747-400' else 'FL340', frame)
                self.assertIn('VERIFY>', frame)
                self.assertIn('DELTA*', harness.press(4, 'DELTA'))
                self.assertIn('RECORD>', harness.press(12))
                harness.app.update_oceanic()
                self.assertIsNotNone(harness.svc._position_review)
                harness.app.render()
                self.assertIn('LOCAL POSITION RECORDED', harness.press(11))
                harness.app.lifecycle.close_incomplete()
                self.assertIsNone(routes.leg)
                self.assertFalse(routes.history.events)
                self.assertIsNone(routes.view(101))


if __name__ == '__main__':
    unittest.main()
