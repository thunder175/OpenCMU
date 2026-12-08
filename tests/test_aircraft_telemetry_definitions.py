"""Verified fixture overrides, strict normalization and per-ACF selection."""
import asyncio
from contextlib import asynccontextmanager
import unittest
from unittest.mock import patch

from opencmu.aircraft.xplane import XPlaneTelemetry
from opencmu.aircraft.xplane_definitions import definitions
from opencmu.aircraft.xplane_mapping import NATIVE, normalize
from opencmu.services.telemetry.model import FIELDS, Quality, State, TelemetryStore
from tests.test_xplane_telemetry import Socket, encoded, records, until

AIRCRAFT = 'Aircraft/Synthetic/Vendor_A/B763.acf'
OTHER = 'Aircraft/Synthetic/Vendor_B/B763.acf'
N1 = {'dataref': 'fixture/vendor/n1', 'type': 'float_array', 'native_unit': 'ratio',
      'unit': 'percent', 'first_index': 1, 'limitations': 'Synthetic test values'}
FUEL = {'dataref': 'fixture/vendor/fuel', 'type': 'float', 'native_unit': 'lb', 'unit': 'kg'}


class DefinitionValidation(unittest.TestCase):
    def test_invalid_entries_leave_valid_fields_and_native_mapping_available(self):
        chosen, bad = definitions([
            {'acf_path': AIRCRAFT, 'fields': {'engine_n1_pct': N1,
                                             'engine_n2_pct': N1 | {'unit': 'kg'},
                                             'fuel_kg': FUEL,
                                             'aircraft_id': FUEL,
                                             'paused': FUEL,
                                             'on_ground': FUEL}},
            {'acf_path': '../Other.acf', 'fields': {'fuel_kg': FUEL}},
        ])
        self.assertTrue(bad)
        self.assertEqual(set(chosen[AIRCRAFT.casefold()]), {'engine_n1_pct', 'fuel_kg'})
        self.assertEqual(chosen[AIRCRAFT.casefold()]['engine_n1_pct'].first_index, 1)
        self.assertEqual(definitions('invalid'), ({}, True))
        for replacement in ({'first_index': -1}, {'first_index': True}, {'type': 'float'},
                            {'native_unit': 'g'}, {'dataref': 'no-path'}):
            parsed, bad = definitions([{'acf_path': AIRCRAFT, 'fields': {'engine_n1_pct': N1 | replacement}}])
            self.assertTrue(bad)
            self.assertFalse(parsed[AIRCRAFT.casefold()])

    def test_engine_arrays_require_count_and_apply_configured_index(self):
        chosen, bad = definitions([{'acf_path': AIRCRAFT, 'fields': {'engine_n1_pct': N1}}])
        self.assertFalse(bad)
        selected = NATIVE | chosen[AIRCRAFT.casefold()]
        store = TelemetryStore('SIM', 'FIXTURE', 'FIXTURE', clock=lambda: 0)
        for raw, expectation in (([0, .72, .77, .8, 0], (72, 77, 80)),
                                 ([0, .73], None), ([0, True, .7, .8], None),
                                 ([0, float('nan'), .7, .8], None)):
            values = normalize({'engine_n1_pct': raw, 'engine_count': 3}, selected)
            store.publish(values, set(FIELDS) - {'engine_n2_pct'}, 0)
            snap = store.snapshot()
            self.assertEqual(snap.value('engine_n1_pct'), expectation)
            self.assertEqual(snap.readings['engine_n2_pct'].quality, Quality.UNSUPPORTED)


class DefinitionTransport(unittest.IsolatedAsyncioTestCase):
    async def test_mapping_refresh_distinguishes_same_icao_airframes(self):
        chosen, _ = definitions([{'acf_path': AIRCRAFT, 'fields': {'engine_n1_pct': N1, 'fuel_kg': FUEL,
                             'agl_ft': {'dataref': 'fixture/vendor/height', 'type': 'float',
                                        'unit': 'ft', 'native_unit': 'ft'}}}])
        sockets = asyncio.Queue()
        catalogs = []
        base = records('aircraft_id', 'icao_type', 'engine_count', 'fuel_kg', 'uptime')

        def discover(*names):
            catalogs.append(names)
            return base + [
                {'id': 10, 'name': N1['dataref'], 'value_type': 'float_array'},
                {'id': 11, 'name': FUEL['dataref'], 'value_type': 'float'},
            ]

        active = 0
        now = 0.0

        @asynccontextmanager
        async def connect(*args, **kwargs):
            nonlocal active
            self.assertEqual(active, 0)
            active += 1
            socket = Socket()
            sockets.put_nowait(socket)
            try:
                yield socket
            finally:
                active -= 1

        provider = XPlaneTelemetry(lambda: None, lambda *args, **kw: None, connect=connect,
                                   discover_refs=discover, aircraft_definitions=chosen, clock=lambda: now)
        with patch('opencmu.aircraft.xplane.REBASE_DELAY', .01):
            task = asyncio.create_task(provider.run())
            try:
                native = await asyncio.wait_for(sockets.get(), 1)
                sent = await asyncio.wait_for(native.outgoing.get(), 1)
                self.assertEqual({item['id'] for item in sent['params']['datarefs']}, {1, 2, 3, 4, 5})
                native.frame({'1': encoded(AIRCRAFT), '2': encoded('B763'), '3': 2, '4': 1000, '5': 10})
                custom = await asyncio.wait_for(sockets.get(), 1)
                sent = await asyncio.wait_for(custom.outgoing.get(), 1)
                self.assertEqual({item['id'] for item in sent['params']['datarefs']}, {1, 2, 3, 5, 10, 11})
                self.assertNotIn('fixture/vendor/height', catalogs[1][0])
                self.assertIsNone(provider.snapshot().value('fuel_kg'))
                # A partial frame cannot authorize previous aircraft-specific values.
                custom.frame({'3': 2, '5': 11, '10': [0, .5, .6], '11': 1000})
                await until(lambda: provider.snapshot().state == State.CONNECTED)
                self.assertIsNone(provider.snapshot().value('engine_n1_pct'))
                self.assertEqual(provider.snapshot().mapping, 'NATIVE DATAREFS')
                now += 1
                custom.frame({'1': encoded(AIRCRAFT), '2': encoded('B763'), '3': 2, '5': 12,
                              '10': [0, .7, .8], '11': 1000})
                await until(lambda: provider.snapshot().value('engine_n1_pct') is not None)
                snapshot = provider.snapshot()
                self.assertEqual(snapshot.value('engine_n1_pct'), (70, 80))
                self.assertAlmostEqual(snapshot.value('fuel_kg'), 453.59237)
                self.assertEqual(snapshot.mapping, 'AIRCRAFT OVERRIDE')
                custom.frame({'1': encoded(OTHER)})
                native = await asyncio.wait_for(sockets.get(), 1)
                sent = await asyncio.wait_for(native.outgoing.get(), 1)
                self.assertEqual({item['id'] for item in sent['params']['datarefs']}, {1, 2, 3, 4, 5})
                native.frame({'1': encoded(OTHER), '2': encoded('B763'), '3': 2, '4': 1700, '5': 13})
                await until(lambda: provider.snapshot().value('fuel_kg') == 1700)
                self.assertEqual(provider.snapshot().readings['engine_n1_pct'].quality, Quality.UNSUPPORTED)
                self.assertGreater(provider.snapshot().generation, snapshot.generation)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
