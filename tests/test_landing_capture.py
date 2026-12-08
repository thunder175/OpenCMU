"""Synthetic approach windows and native sub-second observation coverage."""
import asyncio
import unittest

from opencmu.aircraft.xplane import ContextChange, XPlaneTelemetry, configure_telemetry
from opencmu.aircraft.xplane_mapping import LANDING, mapping, normalize
from opencmu.services.telemetry.landing import FIELDS, MAX_SAMPLES, LandingCapture
from opencmu.services.telemetry.model import Quality
from tests.test_xplane_telemetry import Socket, until


def approach():
    return {'on_ground': 0, 'paused': 0, 'replay': 0, 'agl_ft': 40,
            'raw_vertical_speed_fpm': -3, 'normal_g': 1, 'utc_seconds': 300,
            'fuel_kg': 1500, 'simulation_rate': 2}


class LandingTests(unittest.TestCase):
    def setup_capture(self):
        capture = LandingCapture()
        capture.setup(set(FIELDS) - {'latitude_deg'},
                      {field: spec.scale for field, spec in LANDING.items()}, 4)
        return capture

    def test_capture_setting_is_opt_in_and_requires_enabled_telemetry(self):
        wake = event = lambda *args, **kwargs: None
        for setting in ({'enabled': False, 'landing_capture': True}, {'landing_capture': True}):
            provider = configure_telemetry({'telemetry': setting}, wake, event)
            self.assertNotIsInstance(provider, XPlaneTelemetry)
        for value in (False, 'true', 1, True):
            provider = configure_telemetry({'telemetry': {'enabled': True, 'landing_capture': value}},
                                           wake, event)
            self.assertEqual(provider.capture is not None, value is True)
            self.assertEqual('agl_ft' in provider.specs, value is True)

    def test_native_velocity_conversion_remains_separate_from_indicated_vsi(self):
        converted = normalize({'raw_vertical_speed_fpm': -3, 'vertical_speed_fpm': -120})
        self.assertAlmostEqual(converted['raw_vertical_speed_fpm'], -590.55118, places=4)
        self.assertEqual(converted['vertical_speed_fpm'], -120)

    def test_sparse_frames_preserve_available_contact_and_bounce_observations(self):
        capture = self.setup_capture()
        raw = approach()
        capture.observe(raw, raw, 10.0)
        for now, changes in [(10.037, {'normal_g': 1.12}), (10.241, {'on_ground': 1, 'normal_g': 1.86}),
                             (10.377, {'on_ground': 0, 'raw_vertical_speed_fpm': .6}),
                             (10.661, {'on_ground': 1, 'normal_g': 1.43})]:
            raw.update(changes)
            capture.observe(raw, changes, now)
        window = capture.window(10.661)
        self.assertEqual(window.generation, 4)
        self.assertEqual(window.first_contact_at, 10.241)
        self.assertEqual([obs.received_at for obs in window.observations], [10, 10.037, 10.241, 10.377, 10.661])
        contact = window.observations[2]
        self.assertTrue(contact.updated('on_ground'))
        self.assertTrue(contact.reading('on_ground').value)
        self.assertEqual(contact.reading('normal_g').value, 1.86)
        self.assertEqual(contact.reading('simulation_rate').value, 2)
        self.assertEqual(contact.reading('utc_seconds').value, 300)
        self.assertFalse(contact.updated('utc_seconds'))
        self.assertFalse(contact.updated('raw_vertical_speed_fpm'))
        self.assertAlmostEqual(contact.reading('raw_vertical_speed_fpm').value, -590.55118, places=4)
        self.assertEqual(contact.reading('latitude_deg').quality, Quality.UNSUPPORTED)
        self.assertEqual(contact.reading('longitude_deg').quality, Quality.MISSING)
        self.assertIsNone(capture.window(11.242))
        capture.observe(raw, {'on_ground': 1}, 11.242)
        self.assertIsNone(capture.samples)

    def test_missing_measurements_do_not_block_observable_contact(self):
        capture = LandingCapture()
        capture.setup({'on_ground', 'agl_ft', 'normal_g'}, {}, 1)
        raw = {'on_ground': 0, 'agl_ft': 200, 'replay': 0, 'paused': 0}
        capture.observe(raw, raw, 0)
        raw.update(on_ground=1, normal_g=float('nan'))
        capture.observe(raw, raw, .1)
        sample = capture.window(.1).observations[-1]
        self.assertEqual(sample.reading('normal_g').quality, Quality.INVALID)
        self.assertEqual(sample.reading('raw_vertical_speed_fpm').quality, Quality.UNSUPPORTED)
        self.assertIs(sample.reading('on_ground').value, True)

    def test_capacity_reserves_contact_and_limits_time_and_pause_replay(self):
        capture = self.setup_capture()
        raw = approach()
        for step in range(500):
            now = step / 100
            capture.observe(raw, {'raw_vertical_speed_fpm': -3}, now)
        self.assertEqual(capture.status(4.99), ('ARMED', MAX_SAMPLES))
        raw['on_ground'] = 1
        for _ in range(100):
            capture.observe(raw, {'on_ground': 1}, 5.0)
        window = capture.window(5.0)
        self.assertEqual(len(window.observations), MAX_SAMPLES)
        self.assertEqual(sum(item.received_at < 5 for item in window.observations), 39)
        self.assertIsNone(capture.window(9))
        for field in ('paused', 'replay'):
            raw = approach()
            capture.clear()
            capture.observe(raw, raw, 20)
            raw[field] = 1
            capture.observe(raw, {field: 1}, 20.1)
            self.assertIsNone(capture.samples)
            raw[field] = 0
            raw['agl_ft'] = 1000
            capture.observe(raw, {field: 0}, 20.2)
            self.assertIsNone(capture.samples)
        raw = approach()
        capture.observe(raw, raw, 30)
        capture.observe(raw, {'utc_seconds': 300}, 35.1)
        self.assertEqual(len(capture.window(35.1).observations), 1)


class LandingTransport(unittest.IsolatedAsyncioTestCase):
    async def test_capture_observes_between_publications_without_extra_subscription(self):
        from opencmu.aircraft.xplane_mapping import NATIVE

        now = 10.0
        wake = []
        events = []
        spec = NATIVE | LANDING
        names = ('on_ground', 'paused', 'replay', 'agl_ft', 'raw_vertical_speed_fpm',
                 'normal_g', 'utc_seconds', 'uptime')
        rows = [{'id': index, 'name': spec[name].name, 'value_type': spec[name].wire_type}
                for index, name in enumerate(names, 1)]
        provider = XPlaneTelemetry(lambda: wake.append(now), lambda *args, **kw: events.append(args),
                                   landing=True, clock=lambda: now)
        disabled = XPlaneTelemetry(lambda: None, lambda *args: None)
        self.assertIsNone(disabled.capture)
        self.assertNotIn('raw_vertical_speed_fpm', mapping(rows, disabled.specs).values())
        socket = Socket()
        task = asyncio.create_task(provider._receive(socket, mapping(rows, provider.specs)))
        try:
            request = await socket.outgoing.get()
            self.assertEqual(request['type'], 'dataref_subscribe_values')
            self.assertEqual(len(request['params']['datarefs']), len(names))
            socket.frame({'1': 0, '2': 0, '3': 0, '4': 30, '5': -3, '6': 1, '7': 200, '8': 12})
            await until(lambda: provider.landing_status()[1] == 1)
            now = 10.25
            socket.frame({'1': 1, '6': 1.92})
            await until(lambda: provider.landing_status()[1] == 2)
            self.assertEqual(wake, [10])
            self.assertEqual(events, [('telemetry', 'connected')])
            self.assertEqual(provider.snapshot().value('normal_g'), 1)
            self.assertEqual(provider.landing_window().observations[-1].reading('normal_g').value, 1.92)
            socket.frame({'3': 1})
            with self.assertRaises(ContextChange):
                await asyncio.wait_for(task, 1)
            self.assertIsNone(provider.landing_window())
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
