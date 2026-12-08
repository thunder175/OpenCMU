"""Native mapping and transport tests with synthetic X-Plane frames only."""
import asyncio
import base64
from contextlib import asynccontextmanager
import json
import unittest
from unittest.mock import patch

from opencmu.aircraft.xplane import AcquisitionError, DISCOVERY_FALLBACK_LIMIT, XPlaneTelemetry, context_change, discover
from opencmu.aircraft.xplane_mapping import NATIVE, mapping, normalize
from opencmu.services.telemetry.model import Quality, State


def encoded(text):
    return base64.b64encode((text + '\x00').encode()).decode()


def records(*names):
    return [{'id': index, 'name': NATIVE[name].name, 'value_type': NATIVE[name].wire_type}
            for index, name in enumerate(names, 1)]


class Socket:
    def __init__(self):
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()

    async def send(self, value):
        await self.outgoing.put(json.loads(value))

    async def recv(self):
        value = await self.incoming.get()
        if isinstance(value, Exception):
            raise value
        return json.dumps(value)

    def frame(self, values):
        self.incoming.put_nowait({'type': 'dataref_update_values', 'data': values})


async def until(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(.002)


class NativeMappings(unittest.TestCase):
    def test_documented_types_conversions_and_legacy_weather_fallback(self):
        refs = records('aircraft_id', 'wind_speed_kt', 'engine_count', 'fuel_kg')
        refs[1]['name'] = NATIVE['wind_speed_kt'].fallback
        refs[3]['value_type'] = 'data'
        self.assertEqual(mapping(refs), {'1': 'aircraft_id', '2': 'wind_speed_kt', '3': 'engine_count'})
        normal = normalize(dict(aircraft_id=encoded('Aircraft/Sample/B763.acf'),
                                icao_type=encoded('b763'), altitude_msl_ft=3048, pressure_altitude_ft=9876,
                                wind_speed_kt=10, ground_speed_kt=100, oat_c=-22.5, paused=0,
                                engine_count=2, engine_running=[1, 0, 0], engine_fuel_flow_kgph=[1, .5, 0]))
        self.assertEqual(normal['aircraft_id'], 'Aircraft/Sample/B763.acf')
        self.assertEqual(normal['icao_type'], 'B763')
        self.assertAlmostEqual(normal['altitude_msl_ft'], 10000)
        self.assertEqual(normal['pressure_altitude_ft'], 9876)
        self.assertAlmostEqual(normal['wind_speed_kt'], 19.4384, places=4)
        self.assertAlmostEqual(normal['ground_speed_kt'], 194.3844, places=4)
        self.assertEqual(normal['oat_c'], -22.5)
        self.assertIs(normal['paused'], False)
        self.assertEqual(normal['engine_running'], (True, False))
        self.assertEqual(normal['engine_fuel_flow_kgph'], (3600, 1800))

    def test_invalid_strings_flags_and_arrays(self):
        for value in ('invalid@', encoded('C:/private/file.acf'), encoded('../other.acf')):
            self.assertIsNone(normalize({'aircraft_id': value})['aircraft_id'])
        fields = normalize(dict(engine_count=2, engine_running=[1], engine_fuel_flow_kgph=[.5, -2],
                                on_ground=True, paused=4, fuel_kg=float('nan')))
        self.assertIsNone(fields['engine_running'])
        self.assertEqual(fields['engine_fuel_flow_kgph'], (1800, None))
        self.assertIsNone(fields['on_ground'])
        self.assertIsNone(fields['paused'])
        self.assertIsNone(fields['fuel_kg'])

    def test_discovery_is_a_single_filtered_get(self):
        with patch('opencmu.aircraft.xplane.HTTPConnection') as connection:
            client = connection.return_value
            client.getresponse.return_value.status = 200
            client.getresponse.return_value.read.return_value = b'{"data":[]}'
            self.assertEqual(discover(), [])
            method, path = client.request.call_args.args
            self.assertEqual(method, 'GET')
            self.assertTrue(path.startswith('/api/v1/datarefs?'))
            self.assertIn('filter%5Bname%5D=sim%2F', path)
            self.assertEqual(client.request.call_count, 1)
            client.close.assert_called_once_with()

    def test_discovery_preserves_partial_results_and_bounds_404_fallback(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        wanted = NATIVE['fuel_kg'].name
        unknown = 'sim/unknown/dataref'
        listed = [{'name': wanted}, {'name': 'sim/unused'}]
        for status in (200, 404):
            with self.subTest(status=status), patch('opencmu.aircraft.xplane.HTTPConnection') as factory:
                client = factory.return_value
                payload = listed[:1] if status == 200 else listed
                response = SimpleNamespace(status=200, read=Mock(return_value=json.dumps({'data': payload}).encode()))
                client.getresponse.side_effect = ([response] if status == 200 else
                                                  [SimpleNamespace(status=404), response])
                self.assertEqual(discover((wanted, unknown)), listed[:1])
                self.assertEqual(client.request.call_count, 1 if status == 200 else 2)
                if status == 404:
                    self.assertNotIn('filter', client.request.call_args.args[1])
                    response.read.assert_called_once_with(DISCOVERY_FALLBACK_LIMIT + 1)

    def test_discovery_only_calls_empty_full_catalog_no_flight(self):
        from types import SimpleNamespace

        for status, payload, reason in ((200, b'{"data":[]}', 'NO FLIGHT LOADED'),
                                        (404, b'', 'DISCOVERY FAILED'),
                                        (200, b' ' * (DISCOVERY_FALLBACK_LIMIT + 1), 'DISCOVERY FAILED')):
            with self.subTest(reason=reason), patch('opencmu.aircraft.xplane.HTTPConnection') as factory:
                client = factory.return_value
                client.getresponse.side_effect = [SimpleNamespace(status=404),
                                                 SimpleNamespace(status=status, read=lambda _: payload)]
                with self.assertRaises(AcquisitionError) as raised:
                    discover()
                self.assertEqual(raised.exception.reason, reason)
                self.assertEqual(client.request.call_count, 2)

    def test_discontinuities_and_valid_dateline_midnight_and_rate_changes(self):
        initial = dict(latitude_deg=50, longitude_deg=179.999, altitude_msl_ft=10000, utc_seconds=86399,
                       flight_clock=2500, replay=0, simulation_rate=1)
        self.assertEqual(context_change(initial, dict(longitude_deg=-179.999, utc_seconds=1), .2), '')
        self.assertEqual(context_change(initial, dict(simulation_rate=4, utc_seconds=2), 1), '')
        for update, reason in (({'latitude_deg': 25}, 'AIRCRAFT REPOSITIONED'),
                               ({'altitude_msl_ft': 14000}, 'AIRCRAFT REPOSITIONED'),
                               ({'replay': 1}, 'REPLAY TRANSITION'),
                               ({'flight_clock': 1}, 'SIMULATOR RESET'),
                               ({'utc_seconds': 12300}, 'SIMULATOR TIME CHANGE')):
            self.assertEqual(context_change(initial, update, .2), reason)


class NativeTransport(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sockets = asyncio.Queue()
        self.events = []
        self.requests = []
        self.now = 10
        self.fields = ('aircraft_id', 'icao_type', 'fuel_kg', 'paused', 'replay', 'uptime', 'flight_clock')

        @asynccontextmanager
        async def connect(url, **options):
            self.requests.append((url, options))
            socket = Socket()
            await self.sockets.put(socket)
            yield socket

        def event(system, name, **fields):
            self.events.append((system, name, fields))

        self.provider = XPlaneTelemetry(lambda: None, event, clock=lambda: self.now,
                                        discover_refs=lambda: records(*self.fields), connect=connect)
        self.retry = patch('opencmu.aircraft.xplane.RETRY_SECONDS', .01)
        self.rebase = patch('opencmu.aircraft.xplane.REBASE_DELAY', .01)
        self.retry.start()
        self.rebase.start()
        self.addCleanup(self.retry.stop)
        self.addCleanup(self.rebase.stop)
        self.task = asyncio.create_task(self.provider.run())
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def subscription(self):
        socket = await asyncio.wait_for(self.sockets.get(), 1)
        request = await asyncio.wait_for(socket.outgoing.get(), 1)
        self.assertEqual(request['type'], 'dataref_subscribe_values')
        self.assertEqual(len(request['params']['datarefs']), len(self.fields))
        self.assertTrue(self.requests[-1][0].startswith('ws://127.0.0.1:'))
        self.assertIsNone(self.requests[-1][1]['proxy'])
        return socket

    async def test_sparse_unchanged_values_and_disconnect_invalidate_context(self):
        socket = await self.subscription()
        socket.frame({'1': encoded('Aircraft/B763.acf'), '2': encoded('B763'), '3': 45000, '6': 12})
        await until(lambda: self.provider.snapshot().state == State.CONNECTED)
        initial = self.provider.snapshot()
        for tick in range(1, 9):
            self.now += 1
            socket.frame({'6': 12 + tick})
            await until(lambda: self.provider.snapshot().sampled_at == self.now)
        self.assertEqual(self.provider.snapshot().value('fuel_kg'), 45000)
        self.assertEqual(self.provider.snapshot().generation, initial.generation)
        self.assertEqual([name for _, name, _ in self.events], ['connected'])
        socket.incoming.put_nowait(OSError('MOCK CONNECTION LOST'))
        replacement = await self.subscription()
        self.assertIsNone(self.provider.snapshot().value('fuel_kg'))
        replacement.frame({'1': encoded('Aircraft/B752.acf'), '2': encoded('B752'), '6': 1})
        await until(lambda: self.provider.snapshot().state == State.CONNECTED)
        current = self.provider.snapshot()
        self.assertEqual(current.value('icao_type'), 'B752')
        self.assertEqual(current.readings['fuel_kg'].quality, Quality.MISSING)
        self.assertEqual(current.readings['oat_c'].quality, Quality.UNSUPPORTED)
        self.assertGreater(current.generation, initial.generation)
        self.assertIn('recovered', [name for _, name, _ in self.events])

    async def test_pause_replay_and_reload_get_a_new_cache(self):
        socket = await self.subscription()
        socket.frame({'1': encoded('Aircraft/B763.acf'), '3': 45000, '4': 0, '5': 0, '6': 12, '7': 200})
        await until(lambda: self.provider.snapshot().state == State.CONNECTED)
        self.now += 1
        socket.frame({'4': 1, '6': 13})
        await until(lambda: self.provider.snapshot().state == State.PAUSED)
        self.now += 1
        socket.frame({'4': 0, '6': 14})
        await until(lambda: self.provider.snapshot().state == State.CONNECTED)
        socket.frame({'5': 1})
        socket = await self.subscription()
        self.assertIsNone(self.provider.snapshot().value('fuel_kg'))
        socket.frame({'1': encoded('Aircraft/B763.acf'), '3': 44000, '5': 1, '6': 15, '7': 200})
        await until(lambda: self.provider.snapshot().state == State.REPLAY)
        socket.frame({'5': 0})
        socket = await self.subscription()
        socket.frame({'1': encoded('Aircraft/B763.acf'), '3': 43000, '5': 0, '7': 200})
        await until(lambda: self.provider.snapshot().state == State.CONNECTED)
        socket.frame({'7': 1})
        await self.subscription()
        self.assertIsNone(self.provider.snapshot().value('fuel_kg'))
        self.assertIn('SIMULATOR RESET', [fields.get('outcome') for _, _, fields in self.events])

    async def test_stale_snapshot_has_no_plausible_value(self):
        socket = await self.subscription()
        socket.frame({'3': 40000, '6': 15})
        await until(lambda: self.provider.snapshot().state == State.CONNECTED)
        self.now += 5
        current = self.provider.snapshot()
        self.assertEqual(current.state, State.STALE)
        self.assertEqual(current.readings['fuel_kg'].quality, Quality.STALE)
        self.assertIsNone(current.value('fuel_kg'))
