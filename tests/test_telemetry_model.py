"""Simulator-independent telemetry contract and deterministic offline scenarios."""
import unittest

from opencmu.services.telemetry.fixtures import FixtureTelemetry, SCENARIOS
from opencmu.services.telemetry.model import FIELDS, NullTelemetry, Quality, State, TelemetryStore


class TelemetryModelTests(unittest.TestCase):
    def test_null_provider_exposes_unavailability_without_zero_substitution(self):
        snapshot = NullTelemetry().snapshot()
        self.assertEqual(snapshot.state, State.DISABLED)
        self.assertEqual(snapshot.unavailable_count, len(FIELDS))
        self.assertIsNone(snapshot.value('on_ground'))
        self.assertIsNone(snapshot.value('fuel_kg'))

    def test_partial_snapshot_and_independent_monotonic_freshness(self):
        now = 10
        store = TelemetryStore('SIM', 'FIXTURE', 'FIXTURE', clock=lambda: now)
        store.publish(dict(latitude_deg=0, longitude_deg=181, parked=True, fuel_kg=0, oat_c=float('inf'),
                           on_ground=False, pause=False, utc_seconds=100, wind_from_true_deg=360,
                           engine_count=2, engine_running=(True,), true_airspeed_kt=True),
                      set(FIELDS) - {'mach'}, sampled_at=now)
        snap = store.snapshot()
        self.assertEqual(snap.value('latitude_deg'), 0)
        self.assertEqual(snap.value('fuel_kg'), 0)
        self.assertIs(snap.value('on_ground'), False)
        self.assertEqual(snap.value('wind_from_true_deg'), 0)
        self.assertEqual(snap.readings['mach'].quality, Quality.UNSUPPORTED)
        self.assertEqual(snap.readings['ground_speed_kt'].quality, Quality.MISSING)
        for key in ('longitude_deg', 'oat_c', 'engine_running', 'true_airspeed_kt'):
            self.assertEqual(snap.readings[key].quality, Quality.INVALID)
        with self.assertRaises(TypeError):
            snap.readings['fuel_kg'] = None
        now = 14
        snap = store.snapshot()
        self.assertEqual(snap.state, State.STALE)
        self.assertIsNone(snap.value('utc_seconds'))
        self.assertEqual(snap.readings['fuel_kg'].quality, Quality.STALE)
        self.assertEqual(snap.readings['mach'].quality, Quality.UNSUPPORTED)
        store.reset(State.CHANGED, new_context=True)
        self.assertEqual(store.snapshot().generation, 1)
        self.assertIsNone(store.snapshot().value('on_ground'))

    def test_fixture_scenarios_publish_deterministic_independent_contexts(self):
        now = [200.0]
        fixture = FixtureTelemetry(clock=lambda: now[0])
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                fixture.choose(scenario)
                snap = fixture.snapshot()
                self.assertEqual(snap.provider, 'OFFLINE FIXTURE')
                self.assertEqual(set(snap.readings), set(FIELDS))
        for scenario, expected in (('Stale', State.STALE), ('Disconnected', State.DISCONNECTED),
                                   ('Paused', State.PAUSED), ('Replay', State.REPLAY)):
            fixture.choose(scenario)
            self.assertEqual(fixture.snapshot().state, expected)
        fixture.choose('Cruise')
        first = fixture.snapshot()
        now[0] += 10
        second = fixture.snapshot()
        self.assertEqual(first.generation, second.generation)
        self.assertEqual(first.value('fuel_kg'), second.value('fuel_kg'))
        self.assertEqual(second.state, State.CONNECTED)
        fixture.choose('Aircraft type changed')
        self.assertEqual(fixture.snapshot().value('icao_type'), 'B752')
        self.assertGreater(fixture.snapshot().generation, second.generation)
