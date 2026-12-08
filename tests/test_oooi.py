import unittest

from opencmu.services.oooi import DAY, Event, Lifecycle, Phase, utc_text


class FlightRecordTests(unittest.TestCase):
    def test_order_and_consecutive_legs(self):
        lifecycle = Lifecycle()
        self.assertEqual(lifecycle.phase, Phase.IDLE)
        lifecycle.start('SIM123', 'KSEA', 'KPDX')
        identifier = lifecycle.record.identifier
        with self.assertRaisesRegex(ValueError, 'FINISH'):
            lifecycle.start('SIM456', 'KPDX', 'KSEA')
        event = Event(100, 103, 'AUTO', 'NATIVE')
        with self.assertRaisesRegex(ValueError, 'ORDER'):
            lifecycle.capture('OFF', event)
        for name in ('OUT', 'OFF', 'ON', 'IN'):
            lifecycle.capture(name, event)
        self.assertEqual(lifecycle.phase, Phase.AT_GATE)
        lifecycle.finish()
        self.assertEqual(lifecycle.phase, Phase.COMPLETE)
        lifecycle.start('SIM456', 'KPDX', 'KSEA')
        self.assertEqual(lifecycle.phase, Phase.PREFLIGHT)
        self.assertNotEqual(lifecycle.record.identifier, identifier)

    def test_rollover_duration_and_correction_order(self):
        lifecycle = Lifecycle()
        lifecycle.start('SIM123', 'KSEA', 'KPDX')
        lifecycle.capture('OUT', Event(DAY - 10, DAY - 7, 'AUTO', 'NATIVE', 18000))
        lifecycle.capture('OFF', Event(DAY + 20, DAY + 23, 'AUTO', 'NATIVE', 17900))
        self.assertEqual(lifecycle.record.elapsed('OUT', 'OFF'), 30)
        self.assertEqual(lifecycle.record.fuel_used('OUT', 'OFF'), 100)
        self.assertEqual(utc_text(lifecycle.record.events['OFF'].at, precise=True), '000020Z')
        with self.assertRaisesRegex(ValueError, 'SEQUENCE'):
            lifecycle.capture('OUT', Event(DAY + 21, None, 'CORR', 'CDU'), correction=True)


from opencmu.aircraft.xplane_mapping import NATIVE, mapping, normalize
from opencmu.services.oooi import Detector, Rules
from opencmu.services.telemetry.model import FIELDS, State, TelemetryStore


class DetectionTests(unittest.TestCase):
    def setUp(self):
        self.lifecycle = Detector()
        self.lifecycle.start('SIM123', 'KSEA', 'KPDX')
        self.now = 0
        self.start_utc = DAY - 20
        self.rate = 1
        self.store = TelemetryStore('SIM', 'NATIVE', 'NATIVE', clock=lambda: self.now)
        self.values = dict(aircraft_id='Synthetic/B763.acf', paused=False, replay=False,
                           on_ground=True, ground_speed_kt=0, parking_brake=1,
                           beacon_on=False, engine_count=2, engine_running=(False, False),
                           fuel_kg=20000, latitude_deg=47, longitude_deg=-122)

    def feed(self, samples=1, **updates):
        self.values.update(updates)
        for _ in range(samples):
            self.now += 1
            utc = (self.start_utc + self.now * self.rate) % DAY
            self.store.publish(dict(self.values, utc_seconds=utc), FIELDS, self.now)
            self.lifecycle.observe(self.store.snapshot())

    def depart(self):
        self.feed()
        self.feed(4, ground_speed_kt=2, parking_brake=0, beacon_on=True)

    def fly(self):
        self.depart()
        self.feed(4, on_ground=False, ground_speed_kt=150, engine_running=(True, True))

    def land(self):
        self.fly()
        self.feed(6, on_ground=True, ground_speed_kt=25)

    def test_gate_to_gate_rollover_and_initial_stamps(self):
        self.land()
        self.feed(6, ground_speed_kt=0, parking_brake=1, beacon_on=False,
                  engine_running=(True, False), fuel_kg=16000)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_IN)
        self.feed(6, engine_running=(False, False), fuel_kg=15900)
        events = self.lifecycle.record.events
        self.assertEqual([events[name].at for name in ('OUT', 'OFF', 'ON', 'IN')],
                         [DAY - 18, DAY - 14, DAY - 10, DAY - 4])
        self.assertEqual(events['IN'].confirmed, DAY + 7)
        self.assertEqual(events['IN'].fuel_kg, 16000)
        self.assertEqual(events['OUT'].position, (47, -122))
        self.assertEqual(self.lifecycle.phase, Phase.AT_GATE)

    def test_initial_movement_rejected_takeoff_and_transient_air(self):
        self.feed(5, ground_speed_kt=20, parking_brake=0, beacon_on=True)
        self.assertEqual(self.lifecycle.phase, Phase.PREFLIGHT)
        self.depart_with_baseline()
        self.feed(15, ground_speed_kt=140)
        self.feed(2, on_ground=False)
        self.feed(4, on_ground=True, ground_speed_kt=5)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_OUT)

    def depart_with_baseline(self):
        self.feed(ground_speed_kt=0)
        self.feed(4, ground_speed_kt=2, parking_brake=0, beacon_on=True)

    def test_bounce_and_touch_and_go(self):
        self.fly()
        self.feed(2, on_ground=True, ground_speed_kt=100)
        self.feed(1, on_ground=False)
        self.feed(4, on_ground=True, ground_speed_kt=25)
        self.assertEqual(self.lifecycle.record.events['ON'].at, DAY - 10)
        self.feed(5, on_ground=False, ground_speed_kt=140)
        self.assertNotIn('ON', self.lifecycle.record.events)
        self.feed(6, on_ground=True, ground_speed_kt=26)
        self.assertGreater(self.lifecycle.record.events['ON'].at, DAY - 10)

    def test_touch_and_go_at_speed_stays_provisional(self):
        self.fly()
        self.feed(12, on_ground=True, ground_speed_kt=100)
        self.feed(5, on_ground=False)
        self.assertEqual(self.lifecycle.phase, Phase.AIRBORNE)
        self.assertNotIn('ON', self.lifecycle.record.events)

    def test_four_engine_and_rolling_shutdown_and_apu(self):
        self.land()
        self.feed(20, engine_count=4, engine_running=(False, False, False, False),
                  beacon_on=False, parking_brake=1, ground_speed_kt=2)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_IN)
        self.feed(10, ground_speed_kt=0, engine_running=(False, False, False, True))
        self.feed(10, engine_running=(False, False))
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_IN)
        self.feed(6, engine_running=(False, False, False, False), apu_running=True)
        self.assertEqual(self.lifecycle.phase, Phase.AT_GATE)
        self.assertEqual(self.lifecycle.record.events['IN'].at, DAY + 16)

    def test_config_out_and_in_independent_shutdown_mandatory(self):
        self.lifecycle.rules = Rules(False, False, False, False)
        self.feed(parking_brake=None, beacon_on=None)
        self.feed(4, ground_speed_kt=2)
        self.feed(4, on_ground=False)
        self.feed(6, on_ground=True)
        self.feed(25, ground_speed_kt=0, engine_running=None)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_IN)
        self.feed(6, engine_running=(False, False))
        self.assertEqual(self.lifecycle.phase, Phase.AT_GATE)

    def test_interrupted_liftoff_requires_another_ground_edge(self):
        self.depart()
        self.feed(2, on_ground=False)
        self.feed(10, paused=True)
        self.feed(8, paused=False)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_OUT)
        self.feed(2, on_ground=True)
        self.feed(1, on_ground=False)
        self.now += 5
        self.feed(6)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_OUT)
        self.feed(on_ground=True)
        self.feed(4, on_ground=False)
        self.assertEqual(self.lifecycle.phase, Phase.AIRBORNE)

    def test_replay_context_and_resume_does_not_invent_landing(self):
        self.fly()
        self.feed(7, replay=True, on_ground=True)
        self.store.reset(State.CHANGED, new_context=True)
        self.feed(8, replay=False)
        self.assertTrue(self.lifecycle.suspended)
        self.lifecycle.resume(self.store.snapshot())
        self.feed(10)
        self.assertEqual(self.lifecycle.phase, Phase.AIRBORNE)
        self.feed(on_ground=False)
        self.feed(6, on_ground=True, ground_speed_kt=25)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_IN)

    def test_acceleration_cannot_skip_wall_dwell(self):
        self.rate = 8
        self.feed()
        self.feed(3, ground_speed_kt=2, parking_brake=0, beacon_on=True)
        self.assertEqual(self.lifecycle.phase, Phase.PREFLIGHT)
        self.feed()
        event = self.lifecycle.record.events['OUT']
        self.assertEqual(event.confirmed - event.at, 24)

    def test_airborne_initialization(self):
        self.feed(10, on_ground=False, ground_speed_kt=170)
        self.feed(10, on_ground=True, ground_speed_kt=60)
        self.assertEqual(self.lifecycle.phase, Phase.PREFLIGHT)

    def test_native_priority_discovery_and_array_padding(self):
        spec = NATIVE['engine_running']
        primary = dict(name=spec.name, value_type='int_array', id=1)
        fallback = dict(name=spec.fallback, value_type='int_array', id=2)
        self.assertEqual(spec.name, 'sim/flightmodel/engine/ENGN_running')
        self.assertEqual(mapping([fallback, primary]), {'1': 'engine_running'})
        self.assertEqual(mapping([fallback]), {'2': 'engine_running'})
        self.assertEqual(normalize(dict(engine_count=2, engine_running=[0, 1, -9, -9]))['engine_running'],
                         (False, True))
        self.assertIsNone(normalize(dict(beacon_on=6))['beacon_on'])


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_atomic_record_and_exclusive_recovery(self):
        from tempfile import TemporaryDirectory

        from opencmu.services.flight_store import FlightStore

        with TemporaryDirectory() as root:
            store = FlightStore(root)
            flight = Detector(on_record=store.update)
            flight.start('SIM123', 'KSEA', 'KPDX')
            flight.manual('OUT', '235940Z')
            flight.manual('OFF', '000010Z')
            flight.record.reports['OFF'] = 'SENDING'
            flight.record_changed()
            self.assertTrue(await store.flush())
            self.assertEqual(store.write_count, 1)
            self.assertEqual(FlightStore(root).status, 'RECORD IN USE')
            await store.close()
            recovered = FlightStore(root)
            resumed = Detector()
            resumed.recover(recovered.record)
            self.assertTrue(resumed.suspended)
            self.assertEqual(resumed.record.reports['OFF'], 'UNCERTAIN')
            self.assertEqual(resumed.record.elapsed('OUT', 'OFF'), 30)
            resumed.manual('OUT', '235930Z')
            self.assertEqual(resumed.record.events['OUT'].method, 'CORR')
            resumed.close_incomplete()
            resumed.start('SIM456', 'KPDX', 'KSEA')
            self.assertFalse(resumed.suspended)
            await recovered.close()

    async def test_recovery_rejects_another_aircraft(self):
        flight = Detector()
        flight.start('SIM123', 'KSEA', 'KPDX')
        flight.record.aircraft = 'Aircraft/Original.acf'
        flight.recover(flight.record)
        store = TelemetryStore('SIM', 'NATIVE', 'NATIVE', clock=lambda: 1)
        store.publish(dict(aircraft_id='Aircraft/Other.acf', paused=False, replay=False,
                           on_ground=True, ground_speed_kt=0, utc_seconds=0), FIELDS, 1)
        with self.assertRaisesRegex(ValueError, 'AIRCRAFT MISMATCH'):
            flight.resume(store.snapshot())

    async def test_landing_observations_refine_contact_without_extra_subscription(self):
        from opencmu.services.telemetry.landing import FIELD_INDEX, Observation, Window
        from opencmu.services.telemetry.model import Quality, Reading

        flight = Detector()
        flight.start('SIM123', 'KSEA', 'KPDX')
        flight.manual('OUT', '115000')
        flight.manual('OFF', '115500')
        flight.context = ('NATIVE', 1)
        flight.last = 5

        def observation(at, **values):
            readings = [Reading(Quality.MISSING)] * len(FIELD_INDEX)
            for name, value in values.items():
                readings[FIELD_INDEX[name]] = Reading(Quality.VALID, value)
            return Observation(at, tuple(readings), sum(1 << FIELD_INDEX[key] for key in values))

        window = Window(1, 4.5, (observation(4.2, raw_vertical_speed_fpm=-335),
                                  observation(4.5, on_ground=True, utc_seconds=43199, normal_g=1.2),
                                  observation(4.8, normal_g=1.3)))
        event = Event(43200, None, 'AUTO', 'NATIVE')
        self.assertEqual(flight.touchdown(event, None), event)
        landed = flight.touchdown(event, lambda: window)
        self.assertEqual(landed.at, 43199)
        self.assertEqual(landed.landing, {'descent_fpm': -335, 'observed_peak_g': 1.3})
