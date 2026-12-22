"""Synthetic contracts only. None of these dataref names describe an aircraft."""
import asyncio
import base64
from dataclasses import replace
import json
import unittest
from unittest.mock import AsyncMock

from opencmu.aircraft.native_fmc import (
    ADAPTERS, Binding, NativeRoutes, VerifiedContract, VERIFIED_INSTALLATIONS)
from opencmu.aircraft.xplane import XPlaneTelemetry
from opencmu.aircraft.xplane_mapping import NativeField
from opencmu.services.position import Position, Source, compose
from opencmu.services.telemetry.fixtures import FixtureTelemetry
from opencmu.services.telemetry.model import State


def encoded(text):
    return base64.b64encode((text + '\0').encode()).decode()


def contract(aircraft='FF757', *, events=True, geometric=False):
    roles = {
        'build': ('data', 'text'), 'revision': ('data', 'text'), 'execution': ('data', 'text'),
        'active': ('data', 'fix'), 'previous': ('data', 'fix'), 'following': ('data', 'fix'),
        'destination': ('data', 'text'), 'active_eta': ('float', 's UTC'),
        'destination_eta': ('float', 's UTC'), 'occurrence': ('int', 'index'),
        'previous_occurrence': ('int', 'index'), 'discontinuity': ('int', 'bool')}
    if events:
        roles.update(event_sequence=('int', 'index'), cause=('data', 'text'), crossing=('float', 's UTC'),
                     altitude=('float', 'ft MSL' if geometric else 'ft pressure'), fuel=('float', 'kg'))
    return VerifiedContract(
        aircraft, 'fixture/' + aircraft + '.acf', 'fixture build',
        tuple(Binding(role, NativeField('fixture/' + role, wire), unit, 'synthetic field evidence')
              for role, (wire, unit) in roles.items()), 4, 'synthetic atomic packet',
        'synthetic independent passage and latch evidence' if events else '',
        'totalizer' if events else '')


def packet(**overrides):
    values = dict(build='fixture build', revision='EXEC1', execution='active', active='BRAVO',
                  previous='ALPHA', following='CHARL', destination='KJFK', active_eta=720,
                  destination_eta=3600, occurrence=2, previous_occurrence=1, discontinuity=0,
                  event_sequence=0, cause='passage', crossing=86399, altitude=34000, fuel=12345)
    values.update(overrides)
    return {'fixture/' + key: encoded(value) if isinstance(value, str) else value
            for key, value in values.items()}


class AdapterTests(unittest.TestCase):
    def start(self, aircraft='FF757', **kwargs):
        self.contract = contract(aircraft, **kwargs)
        self.routes = NativeRoutes((self.contract,))
        self.routes.bind_leg('leg1')
        self.now = 100
        self.telemetry = FixtureTelemetry(clock=lambda: self.now)
        self.telemetry.choose('Cruise')
        self.assertTrue(self.ingest(packet()))

    def ingest(self, data, now=None, generation=1):
        if now is not None:
            self.now = now
        return self.routes.ingest(data, self.contract.aircraft_path, generation, self.now)

    def position(self):
        return Position(self.telemetry.snapshot(), self.now, self.routes)

    def passage(self, now=101, **kwargs):
        return self.ingest(packet(event_sequence=1, **kwargs), now)

    def test_production_capabilities_remain_gated(self):
        self.assertEqual(VERIFIED_INSTALLATIONS, ())
        routes = NativeRoutes()
        routes.bind_leg('leg')
        for aircraft in ADAPTERS:
            self.assertFalse(routes.ingest(packet(), 'fixture/' + aircraft + '.acf', 1, 100))
        self.assertFalse(routes.specs)
        self.assertIsNone(routes.view(100))

    def test_each_adapter_projects_predictions_but_never_invents_history(self):
        for aircraft in ADAPTERS:
            with self.subTest(aircraft=aircraft):
                self.start(aircraft)
                self.assertIsInstance(self.routes.adapter, ADAPTERS[aircraft])
                defaults = self.position().defaults(False)
                self.assertEqual(defaults['to'].value, 'BRAVO')
                self.assertEqual(defaults['last'].value, 'ALPHA')
                self.assertEqual(defaults['next'].value, 'CHARL')
                self.assertEqual(defaults['eta'].value, '0012Z')
                self.assertEqual(defaults['eta'].source, Source.PREDICTED)
                self.assertTrue(defaults['eta'].predicted)
                self.assertEqual(defaults['to'].provenance[0].source, 'fixture/active')
                self.assertNotIn('ata', defaults)
                self.assertNotIn('alt', defaults)
                self.assertFalse(self.routes.history.events)

    def test_passage_retains_historical_quantities_and_midnight(self):
        self.start()
        self.assertTrue(self.passage())
        event = self.routes.history.events[0]
        self.assertEqual(event.crossing.value, 86399)
        self.assertEqual(event.altitude.value, 34000)
        self.assertEqual(event.fuel.value, 12345)
        self.assertEqual(event.fuel.unit, 'kg')
        values = self.position().defaults(False)
        self.assertEqual(values['ata'].value, '2359Z')
        self.assertEqual(values['alt'].value, 'FL340')
        self.assertNotEqual(values['alt'].value, self.position().defaults(True)['alt'].value)
        self.assertTrue(self.ingest(packet(event_sequence=2, previous='BRAVO', active='CHARL',
                                         previous_occurrence=2, occurrence=3, crossing=0), 102))
        self.assertEqual(self.position().defaults(False)['ata'].value, '0000Z')
        self.assertEqual(self.routes.history.events[0], event)

    def test_direct_to_manual_and_discontinuity_are_not_passage(self):
        for cause in ('direct-to', 'manual', 'discontinuity'):
            self.start()
            self.assertTrue(self.passage(cause=cause))
            event = self.routes.history.events[0]
            self.assertEqual(event.cause, cause)
            self.assertIsNone(event.crossing)
            self.assertIsNone(event.altitude)
            self.assertIsNone(event.fuel)
            self.assertNotIn('ata', self.position().defaults(False))

    def test_changed_waypoint_and_unchanged_sequence_do_not_imply_passage(self):
        self.start()
        self.assertTrue(self.ingest(packet(active='DELTA'), 101))
        self.assertFalse(self.routes.history.events)

    def test_sparse_data_cannot_refresh_or_create_coherence(self):
        self.start()
        before = self.routes.history.snapshot
        self.assertFalse(self.ingest({'sim/time/zulu_time_sec': 5}, 101))
        self.assertIs(self.routes.history.snapshot, before)
        self.now = 104
        self.assertIsNone(self.routes.view(self.now))
        self.assertFalse(self.ingest({'fixture/active': encoded('DELTA')}, 105))
        self.assertIsNone(self.routes.view(105))
        self.assertTrue(self.ingest(packet(event_sequence=2), 106))
        self.assertFalse(self.routes.history.events)  # recovery only, never a retroactive event

    def test_mod_exec_gaps_resets_and_skipped_sequence_rebase(self):
        self.start()
        self.assertFalse(self.ingest(packet(execution='modified'), 101))
        self.assertIsNone(self.routes.view(101))
        self.assertTrue(self.ingest(packet(revision='EXEC2', event_sequence=10), 102))
        self.assertFalse(self.routes.history.events)
        self.assertFalse(self.ingest(packet(revision='EXEC2', event_sequence=12), 103))
        self.assertIsNone(self.routes.view(103))
        self.assertTrue(self.ingest(packet(revision='EXEC2', event_sequence=12), 104))
        self.assertTrue(self.ingest(packet(revision='EXEC2', event_sequence=13,
                                         previous_occurrence=2), 105))
        self.assertEqual(len(self.routes.history.events), 1)
        self.assertTrue(self.ingest(packet(revision='EXEC2', event_sequence=14), 110))
        self.assertEqual(len(self.routes.history.events), 1)  # gap baseline

    def test_event_occurrences_retention_and_repeated_identifiers(self):
        self.start()
        for index in range(1, 36):
            self.assertTrue(self.ingest(packet(event_sequence=index, previous_occurrence=index), 100 + index))
        events = self.routes.history.events
        self.assertEqual(len(events), 32)
        self.assertEqual(events[0].occurrence, 4)
        self.assertFalse(self.ingest(packet(event_sequence=36, previous_occurrence=1), 136))

    def test_build_aircraft_leg_generation_and_shutdown_isolation(self):
        self.start()
        self.passage()
        self.assertFalse(self.ingest(packet(build='other build'), 102))
        self.assertIsNone(self.routes.view(102))
        self.assertFalse(self.routes.history.events)
        self.routes.bind_leg('leg2')
        self.assertFalse(self.routes.history.events)
        self.assertTrue(self.ingest(packet(event_sequence=3), 103))
        self.assertEqual(self.routes.history.owner.leg, 'leg2')
        self.assertFalse(self.routes.history.events)
        self.assertTrue(self.ingest(packet(event_sequence=4), 104, generation=2))
        self.assertFalse(self.routes.history.events)
        self.routes.reset()
        self.assertFalse(self.routes.history.events)
        self.assertIsNone(self.routes.view(104))
        self.routes.bind_leg(None)
        self.assertFalse(self.ingest(packet(), 105))

    def test_invalid_values_and_unverified_contracts_fail_closed(self):
        for change in (dict(active='-----'), dict(active_eta=86400), dict(fuel=-1),
                       dict(crossing=float('nan')), dict(event_sequence=True), dict(execution='MOD'),
                       dict(discontinuity=1), dict(build='other')):
            self.start()
            self.assertFalse(self.ingest(packet(**change), 101))
            self.assertIsNone(self.routes.view(101))
        for changes in (dict(build='unknown'), dict(coherence_evidence=''), dict(passage_evidence=''),
                        dict(fuel_definition='current'), dict(max_age=0)):
            with self.assertRaises(ValueError):
                replace(contract(), **changes)

    def test_geometric_altitude_never_becomes_a_flight_level(self):
        self.start(geometric=True)
        self.assertTrue(self.passage())
        self.assertNotIn('alt', self.position().defaults(False))
        self.assertEqual(self.routes.history.events[0].altitude.unit, 'ft MSL')

    def test_frozen_review_manual_precedence_and_freshness(self):
        self.start()
        self.passage()
        pos = self.position()
        report = compose(pos, pos.context, False, {'next': 'DELTA'})
        self.assertTrue(report.complete)
        self.assertTrue(report.valid(pos, pos.context))
        self.assertEqual(dict(report.entries)['next'].source, Source.MANUAL)
        self.assertEqual(dict(report.entries)['next'].value, 'DELTA')
        self.now = 105
        self.assertFalse(report.valid(self.position(), pos.context))
        self.routes.interrupt(105)
        self.assertTrue(self.ingest(packet(), 106))
        self.assertFalse(report.valid(self.position(), pos.context))

    def test_review_invalidates_on_route_occurrence_revision_and_leg_changes(self):
        for change in (dict(occurrence=3), dict(previous_occurrence=3), dict(revision='EXEC2'),
                       dict(active='DELTA')):
            self.start()
            self.passage()
            pos = self.position()
            report = compose(pos, pos.context, False, {})
            self.assertTrue(self.ingest(packet(event_sequence=1, **change), 102))
            self.assertFalse(report.valid(self.position(), pos.context))

    def test_manual_waypoint_replacement_drops_associated_native_values(self):
        self.start()
        self.passage()
        pos = self.position()
        report = compose(pos, pos.context, False, {'last': 'DELTA', 'to': 'ECHO'})
        entries = dict(report.entries)
        self.assertNotIn('ata', entries)
        self.assertNotIn('alt', entries)
        self.assertNotIn('eta', entries)
        report = compose(pos, pos.context, False, {'last': 'DELTA', 'ata': '1200', 'alt': '330'})
        self.assertEqual(dict(report.entries)['ata'].source, Source.MANUAL)

    def test_missing_historical_fields_keep_manual_entry_available(self):
        self.start(events=False)
        data = {key: value for key, value in packet(event_sequence=1).items() if key in self.contract.specs}
        self.assertTrue(self.ingest(data, 101))
        self.assertFalse(self.routes.history.events)
        pos = self.position()
        report = compose(pos, pos.context, False, {'ata': '2359', 'alt': '340'})
        self.assertTrue(report.complete)
        self.assertEqual(dict(report.entries)['ata'].source, Source.MANUAL)


class AcquisitionTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_subscription_feeds_adapter_and_pause_gates_it(self):
        now = [100]
        wake = lambda: None
        provider = XPlaneTelemetry(wake, lambda *a, **k: None, clock=lambda: now[0],
                                  route_contracts=(contract(),))
        provider.routes.bind_leg('leg')
        selected = {'1': 'aircraft_id', '2': 'paused', '3': 'replay', '4': 'utc_seconds'}
        selected.update({str(i): name for i, name in enumerate(contract().specs, 10)})
        wire = {'1': encoded(contract().aircraft_path), '2': 0, '3': 0, '4': 0}
        wire.update({ident: packet()[role] for ident, role in selected.items() if role in contract().specs})
        frames = [wire, wire | {next(i for i, n in selected.items() if n == 'fixture/event_sequence'): 1},
                  {'2': 1}]
        index = 0
        async def receive():
            nonlocal index
            if index == len(frames):
                self.assertEqual(len(provider.routes.history.events), 1)
                self.assertIsNone(provider.routes.view(now[0]))
                raise asyncio.CancelledError
            now[0] = 100 + index
            result = json.dumps({'type': 'dataref_update_values', 'data': frames[index]})
            index += 1
            return result
        socket = AsyncMock()
        socket.recv.side_effect = receive
        with self.assertRaises(asyncio.CancelledError):
            await provider._receive(socket, selected)
        socket.send.assert_awaited_once()
        self.assertEqual(json.loads(socket.send.await_args.args[0])['type'], 'dataref_subscribe_values')

    async def test_status_change_clears_history_on_reload_and_shares_no_other_service(self):
        provider = XPlaneTelemetry(lambda: None, lambda *a, **k: None, clock=lambda: 100,
                                  route_contracts=(contract(),))
        provider.routes.bind_leg('leg')
        provider.routes.ingest(packet(), contract().aircraft_path, 1, 100)
        provider.routes.ingest(packet(event_sequence=1), contract().aircraft_path, 1, 101)
        self.assertTrue(provider.routes.history.events)
        provider._status(State.CHANGED, rebase=True)
        self.assertFalse(provider.routes.history.events)
        self.assertIsNone(provider.routes.view(101))


if __name__ == '__main__':
    unittest.main()
