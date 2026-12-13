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
from opencmu.services.telemetry.model import FIELDS, NullTelemetry, State, TelemetryStore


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
        self.feed(ground_speed_kt=0, parking_brake=1)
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

    def test_disconnected_at_parking_arrival_does_not_invent_in(self):
        self.land()
        self.store.reset(State.DISCONNECTED)
        self.lifecycle.observe(self.store.snapshot())
        self.store.reset(State.CONNECTING, new_context=True)
        self.feed(1, ground_speed_kt=0, parking_brake=1, beacon_on=False, engine_running=(False, False))
        self.assertTrue(self.lifecycle.suspended)
        self.lifecycle.resume(self.store.snapshot())
        self.feed(10)
        self.assertEqual(self.lifecycle.phase, Phase.TAXI_IN)
        self.assertEqual(self.lifecycle.status, 'ON BLOCK NOT OBSERVED')
        self.lifecycle.manual('IN', '000003Z')
        self.assertEqual(self.lifecycle.record.events['IN'].method, 'MAN')

    def test_pause_during_rollout_preserves_observed_touchdown(self):
        self.fly()
        self.feed(2, on_ground=True, ground_speed_kt=85)
        self.feed(15, paused=True)
        self.start_utc -= 15
        self.feed(6, paused=False, ground_speed_kt=25)
        self.assertEqual(self.lifecycle.record.events['ON'].at, DAY - 10)

    def test_short_ground_gap_preserves_on_block_through_shutdown(self):
        self.land()
        self.feed(2, ground_speed_kt=0, parking_brake=1, engine_running=(True, False))
        self.now += 3
        self.feed(6, beacon_on=False, engine_running=(False, False))
        self.assertEqual(self.lifecycle.record.events['IN'].at, DAY - 4)

    def test_long_rollout_gap_surfaces_touchdown_for_manual_review(self):
        self.fly()
        self.feed(2, on_ground=True, ground_speed_kt=90)
        self.now += 12
        self.feed(8, ground_speed_kt=25)
        self.assertNotIn('ON', self.lifecycle.record.events)
        self.assertEqual(self.lifecycle.status, 'REVIEW ON TIME')
        self.assertEqual(self.lifecycle.arrival_for_review, ('ON', DAY - 10))
        self.lifecycle.manual('ON', '235950Z')
        self.assertEqual(self.lifecycle.record.events['ON'].at, DAY - 10)
        self.assertIsNone(self.lifecycle.arrival_for_review)

    def test_short_gap_on_touch_and_go_does_not_confirm_old_contact(self):
        self.fly()
        self.feed(2, on_ground=True, ground_speed_kt=90)
        self.now += 3
        self.feed(8, on_ground=False, ground_speed_kt=140)
        self.assertNotIn('ON', self.lifecycle.record.events)
        self.feed(6, on_ground=True, ground_speed_kt=25)
        self.assertGreater(self.lifecycle.record.events['ON'].at, DAY - 10)

    def test_arrival_context_change_requires_review_and_resume(self):
        self.land()
        self.feed(2, ground_speed_kt=0, parking_brake=1, engine_running=(True, False))
        self.store.reset(State.CONNECTING, new_context=True)
        self.lifecycle.observe(self.store.snapshot())
        self.feed(engine_running=(False, False), beacon_on=False)
        self.assertTrue(self.lifecycle.suspended)
        self.lifecycle.resume(self.store.snapshot())
        self.feed(10)
        self.assertEqual(self.lifecycle.status, 'REVIEW IN TIME')
        self.assertEqual(self.lifecycle.arrival_for_review, ('IN', DAY - 4))
        self.assertNotIn('IN', self.lifecycle.record.events)

    def test_acceleration_cannot_skip_wall_dwell(self):
        self.rate = 8
        self.feed()
        self.feed(3, ground_speed_kt=2, parking_brake=0, beacon_on=True)
        self.assertEqual(self.lifecycle.phase, Phase.PREFLIGHT)
        self.feed()
        event = self.lifecycle.record.events['OUT']
        self.assertEqual(event.confirmed - event.at, 24)

    def test_capture_without_out_and_manual_backfill(self):
        self.feed()
        self.feed(4, on_ground=False, ground_speed_kt=150)
        self.assertEqual(tuple(self.lifecycle.record.events), ('OFF',))
        self.feed(6, on_ground=True, ground_speed_kt=25)
        self.assertEqual(tuple(self.lifecycle.record.events), ('OFF', 'ON'))
        self.assertIsNone(self.lifecycle.record.elapsed('OUT', 'IN'))
        self.lifecycle.manual('OUT', '235940')
        self.assertEqual(tuple(self.lifecycle.record.events), ('OUT', 'OFF', 'ON'))

    def test_observed_taxi_and_shutdown_can_capture_in_without_on(self):
        self.fly()
        self.now += 5
        self.feed(8, on_ground=True, ground_speed_kt=20, parking_brake=0)
        self.assertNotIn('ON', self.lifecycle.record.events)
        self.feed(2, ground_speed_kt=0, parking_brake=1, engine_running=(True, False))
        self.assertNotIn('IN', self.lifecycle.record.events)
        self.feed(6, beacon_on=False, engine_running=(False, False))
        self.assertIn('IN', self.lifecycle.record.events)
        self.assertNotIn('ON', self.lifecycle.record.events)
        self.assertIsNone(self.lifecycle.record.elapsed('OFF', 'ON'))

    def test_reconnect_checks_identity_clocks_and_position(self):
        self.land()
        self.feed(1, uptime=100, flight_clock=88)
        self.store.reset(State.DISCONNECTED)
        self.lifecycle.observe(self.store.snapshot())
        self.store.reset(State.CONNECTING, new_context=True)
        self.lifecycle.observe(self.store.snapshot())
        self.feed(1, uptime=101, flight_clock=89)
        self.assertFalse(self.lifecycle.suspended)
        self.store.reset(State.DISCONNECTED)
        self.lifecycle.observe(self.store.snapshot())
        self.store.reset(State.CONNECTING, new_context=True)
        self.lifecycle.observe(self.store.snapshot())
        self.feed(1, uptime=1, flight_clock=1)
        self.assertTrue(self.lifecycle.suspended)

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
            flight.capture('OFF', Event(DAY + 10, None, 'CORR', 'CDU', 100), correction=True)
            flight.record.reports.update(OUT='PENDING', OFF='SENDING')
            flight.record.report_recipient = 'SIMOPS'
            flight.record_changed()
            self.assertTrue(await store.flush())
            self.assertEqual(store.write_count, 1)
            self.assertEqual(FlightStore(root).status, 'RECORD IN USE')
            await store.close()
            recovered = FlightStore(root)
            resumed = Detector()
            resumed.recover(recovered.record)
            self.assertTrue(resumed.suspended)
            self.assertEqual(resumed.record.reports, {'OUT': 'SUPPRESSED', 'OFF': 'UNCERTAIN'})
            self.assertEqual(resumed.record.report_recipient, 'SIMOPS')
            self.assertEqual(resumed.record.elapsed('OUT', 'OFF'), 30)
            self.assertEqual(resumed.record.events['OFF'].fuel_kg, 100)
            from opencmu.pages.oooi import FlightLog
            from opencmu.display.renderer import Frame
            from types import SimpleNamespace
            from tools.build_page_atlas import text_rows
            import json
            display = FlightLog(resumed, NullTelemetry(), recovered, None)
            frame = Frame()
            display.render(SimpleNamespace(page=0), frame)
            rows = text_rows(json.loads(frame.encode())['Data'])
            self.assertIn('FUEL LB', rows[3])
            self.assertTrue(rows[5].endswith('220'))
            self.assertEqual(resumed.record.events['OFF'].fuel_kg, 100)
            resumed.manual('OUT', '235930Z')
            self.assertEqual(resumed.record.events['OUT'].method, 'CORR')
            resumed.close_incomplete()
            resumed.start('SIM456', 'KPDX', 'KSEA')
            self.assertFalse(resumed.suspended)
            await recovered.close()

    async def test_archive_preserves_each_completed_leg_with_reused_identity(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from opencmu.services.flight_store import FlightStore, archived_flight

        with TemporaryDirectory() as root:
            store = FlightStore(root)
            flight = Detector(on_record=store.update, archive=store.archive)
            identifiers = []
            for _ in range(3):
                flight.start('SIM123', 'KSEA', 'KPDX')
                identifiers.append(flight.record.identifier)
                flight.manual('OFF', '235940Z')
                flight.manual('ON', '000010Z')
                flight.manual('IN', '000100Z')
                flight.finish()
            await store.close()
            self.assertEqual(len(list((Path(root) / 'flight_history').glob('*.json'))), 2)
            earlier = archived_flight(root, identifiers[0])
            self.assertTrue(earlier.complete)
            self.assertNotIn('OUT', earlier.events)
            self.assertEqual(earlier.elapsed('OFF', 'ON'), 30)
            self.assertEqual(FlightStore(root).record.identifier, identifiers[-1])

    async def test_closed_partial_leg_archives_and_is_readable(self):
        from tempfile import TemporaryDirectory
        from opencmu.interfaces.maintenance import historical_records, history_detail
        from opencmu.services.flight_store import FlightStore

        with TemporaryDirectory() as root:
            store = FlightStore(root)
            flight = Detector(on_record=store.update, archive=store.archive)
            flight.start('SIM123', 'KSEA', 'KPDX')
            identifier = flight.record.identifier
            flight.manual('OUT', '235940Z')
            flight.close_incomplete()
            flight.start('SIM123', 'KSEA', 'KPDX')
            await store.close()
            [record] = historical_records(root)
            self.assertEqual(record.identifier, identifier)
            self.assertEqual(record.archive_status, 'INCOMPLETE')
            self.assertEqual(record.elapsed('OUT', 'IN'), None)
            self.assertIn('ON   MISSING', history_detail(record))

    async def test_reads_version_one_then_writes_version_two(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from opencmu.services.flight_store import FlightStore

        with TemporaryDirectory() as root:
            path = Path(root) / 'current_flight.json'
            new = Detector()
            new.start('SIM123', 'KSEA', 'KPDX')
            from opencmu.services.flight_store import encode
            original = json.loads(encode(new.record))
            original['version'] = 1
            path.write_text(json.dumps(original))
            store = FlightStore(root)
            self.assertEqual(store.record.identifier, new.record.identifier)
            store.update(store.record)
            await store.close()
            self.assertEqual(json.loads(path.read_text())['version'], 2)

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


class ReportingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from opencmu.core.session import Session
        from opencmu.services.hoppie import Link

        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        path = Path(self.root.name)
        (path / 'config.json').write_text(json.dumps({
            'mode': 'live', 'airline': {'progress': {'recipient': 'SIMOPS', 'triggers': ['OFF', 'ON', 'IN']}},
        }))
        self.calls = []
        self.response = None

        def exchange(code, sender, kind, peer, packet):
            self.calls.append((sender, kind, peer, packet))
            if self.response:
                raise self.response
            return []

        self.link = Link(lambda: None, root=path, credential='OFFLINE', exchange=exchange)
        self.session = Session(lambda: None, link=self.link, record_root=path, external_weather=False)
        self.addAsyncCleanup(self.session.close)
        self.lifecycle, self.progress = self.session.lifecycle, self.session.progress
        self.lifecycle.start('SIM123', 'KSEA', 'KPDX')
        self.capture('OUT', 100)

    def capture(self, name, utc):
        self.lifecycle.capture(name, Event(utc, utc + 5, 'AUTO', 'FIXTURE'))

    async def dispatch(self, *, expected=None):
        self.progress.offer()
        if expected:
            with self.assertRaises(expected):
                await self.link.execute(*self.link.actions.get_nowait())
        else:
            await self.link.execute(*self.link.actions.get_nowait())
        self.link.busy = False

    async def test_authorization_is_separate_and_nondelayed_when_disabled(self):
        self.capture('OFF', 150)
        self.assertEqual(self.lifecycle.record.reports, {'OFF': 'SUPPRESSED'})
        self.progress.authorize('SIMOPS')
        self.link.active, self.link.status = 'SIM123', 'CONNECTED'
        self.progress.offer()
        self.assertTrue(self.link.actions.empty())
        self.assertEqual(self.calls, [])

    async def test_pending_reports_prevent_silent_rollover(self):
        self.progress.authorize('SIMOPS')
        self.capture('OFF', 150)
        self.capture('ON', 400)
        self.capture('IN', 500)
        self.lifecycle.finish()
        leg = self.lifecycle.record
        with self.assertRaisesRegex(ValueError, 'PROGRESS REPORTS PENDING'):
            self.lifecycle.start('NEXT42', 'KPDX', 'KSEA')
        self.assertIs(self.lifecycle.record, leg)
        self.assertEqual(leg.report_recipient, 'SIMOPS')
        self.link.active, self.link.status = 'NEXT42', 'CONNECTED'
        self.progress.offer()
        self.assertTrue(self.link.actions.empty())
        self.session.select(2)
        self.session.cdu.go('FLIGHT LOG')
        self.session.cdu.page = 3
        self.session.key(11)
        self.assertTrue(leg.reports_open)
        self.session.key(11)
        self.assertEqual(set(leg.reports.values()), {'CANCELLED'})
        self.lifecycle.start('NEXT42', 'KPDX', 'KSEA')
        self.assertIsNot(self.lifecycle.record, leg)
        self.assertEqual(self.calls, [])

    async def test_save_failure_visible_on_flight_log_summary(self):
        import json
        from unittest.mock import patch
        from tools.build_page_atlas import text_rows

        self.assertTrue(await self.session.flight_store.flush())
        self.session.select(2)
        self.session.cdu.go('FLIGHT LOG')
        with patch.object(self.session.flight_store, '_write', side_effect=OSError):
            self.capture('OFF', 200)
            self.assertFalse(await self.session.flight_store.flush())
        rows = text_rows(json.loads(self.session.render())['Data'])
        self.assertTrue(any('SAVE FAILED' in row for row in rows), rows)

    async def test_reconnect_preserves_once_only_cumulative_delivery(self):
        self.progress.authorize('SIMOPS')
        self.capture('OFF', 150)
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'PENDING')
        self.link.active, self.link.status = 'OTHER', 'LINK READY'
        self.progress.offer()
        self.assertTrue(self.link.actions.empty())
        self.link.active = 'SIM123'
        await self.dispatch()
        self.assertEqual(self.calls, [('SIM123', 'progress', 'SIMOPS', 'SIM123 KSEA-KPDX\nOUT 0001Z\nOFF 0002Z')])
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'RELAYED')
        self.assertEqual(self.link.history[-1]['kind'], 'PROGRESS')
        self.lifecycle.manual('OFF', '000235')
        self.link.clear_connection()
        self.link.active, self.link.status = 'SIM123', 'LINK READY'
        self.progress.offer()
        self.assertTrue(self.link.actions.empty())
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'RELAYED')

    async def test_mismatched_ofp_cancels_pending_and_inhibits_future_reports(self):
        from opencmu.services.flight_store import decode
        from opencmu.services.simbrief import normalize_ofp
        from tests.test_simbrief import OFP

        self.progress.authorize('SIMOPS')
        self.capture('OFF', 150)
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'PENDING')
        self.link.active, self.link.status = 'SIM123', 'LINK DEGRADED'
        cdu = self.session.cdu
        self.session.select(2)
        cdu.flight_pages.review = normalize_ofp(OFP)
        cdu.go('OFP REVIEW')
        self.session.key(11)
        self.session.key(11)
        self.assertEqual(cdu.fields['flight'], 'SIM123')
        self.assertEqual(self.lifecycle.record.ofp_flight, 'PAC42')
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'INHIBITED')
        self.capture('ON', 400)
        self.capture('IN', 500)
        self.link.status = 'CONNECTED'
        self.progress.offer()
        self.assertTrue(self.link.actions.empty())
        self.assertEqual(self.calls, [])
        await self.session.flight_store.flush()
        record = decode(self.session.flight_store.path.read_bytes())
        self.assertTrue(record.ofp_mismatch)
        self.assertEqual(set(record.reports.values()), {'INHIBITED'})

        self.lifecycle.finish()
        cdu.go('FLIGHT LOG')
        self.session.key(11)
        self.session.key(11)
        self.assertTrue(self.lifecycle.record.ofp_mismatch)
        self.assertEqual(self.lifecycle.record.ofp_flight, 'PAC42')

    async def test_rejection_and_uncertain_delivery_are_never_retried(self):
        from opencmu.services.hoppie import ProtocolError

        self.progress.authorize('SIMOPS')
        self.link.active, self.link.status = 'SIM123', 'CONNECTED'
        self.response = ProtocolError('SERVER REJECTED')
        self.capture('OFF', 150)
        await self.dispatch(expected=ProtocolError)
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'REJECTED')
        self.capture('ON', 400)
        self.assertTrue(self.link.actions.empty())
        self.response = TimeoutError()
        self.link.last_request = 0
        self.capture('IN', 500)
        await self.dispatch(expected=TimeoutError)
        self.assertEqual(self.lifecycle.record.reports['ON'], 'UNCERTAIN')
        self.link.last_request = 0
        await self.dispatch(expected=TimeoutError)
        self.assertEqual(self.lifecycle.record.reports['IN'], 'UNCERTAIN')
        self.progress.offer()
        self.assertTrue(self.link.actions.empty())
        self.assertEqual(len(self.calls), 3)

    async def test_correction_and_revocation_invalidate_pending_report(self):
        self.progress.authorize('SIMOPS')
        self.capture('OFF', 150)
        self.link.active, self.link.status = 'SIM123', 'CONNECTED'
        self.progress.offer()
        self.lifecycle.manual('OUT', '000120')
        await self.dispatch()
        self.assertEqual(self.lifecycle.record.reports['OFF'], 'SUPPRESSED')
        self.capture('ON', 500)
        self.capture('IN', 600)
        self.progress.authorize('')
        await self.dispatch()
        self.assertEqual(self.lifecycle.record.reports['IN'], 'SUPPRESSED')
        self.assertEqual(self.calls, [])

    async def test_worker_releases_pending_after_live_connection(self):
        import asyncio

        self.progress.authorize('SIMOPS')
        self.capture('OFF', 150)
        worker = asyncio.create_task(self.link.run())
        try:
            # Test the actual worker path while skipping the real-world pacing delay.
            self.link.status, self.link.active = 'LINK READY', 'SIM123'
            async with asyncio.timeout(1):
                while self.lifecycle.record.reports['OFF'] != 'RELAYED':
                    await asyncio.sleep(.001)
            self.assertEqual(len(self.calls), 1)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)


class SharedFlightLogTests(unittest.TestCase):
    def test_confirmation_config_and_shared_captain_first_officer_record(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from tests.test_hardware_reliability import mobiflight
        from tools.build_page_atlas import text_rows

        with TemporaryDirectory() as root:
            captain = mobiflight.DisplayState(captain=True, root=root, journal=False)
            officer = mobiflight.DisplayState(root=root, journal=False, lifecycle_owner=captain.session)
            a, b = captain.session, officer.session
            self.assertIs(a.lifecycle, b.lifecycle)
            for session in (a, b):
                session.select(2)
                session.cdu.go('FLIGHT LOG')
                session.cdu.fields.update(flight='SIM123', origin='KSEA', destination='KPDX')
            a.key(11)
            self.assertIsNone(a.lifecycle.record)
            a.key(11)
            b.key(29)
            b.cdu.scratch = '130000Z'
            b.key(1)
            self.assertNotIn('OUT', a.lifecycle.record.events)
            b.key(1)
            self.assertIn('OUT', a.lifecycle.record.events)
            rows = text_rows(json.loads(a.render())['Data'])
            self.assertTrue(any('130000Z' in row for row in rows))
            b.config()
            b.key(2)
            b.key(11)
            b.key(1)
            self.assertFalse(a.lifecycle.rules.out_brake)
            settings = json.loads((Path(root) / 'config.json').read_text())
            self.assertFalse(settings['oooi']['out_brake'])
