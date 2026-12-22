import asyncio
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

from opencmu.services.native_route import (
    Owner, Origin, Quality, Observation, RouteSnapshot, RouteHistory, WaypointEvent, Waypoint)
from tools import native_fmc_diagnostic as diag

FIXTURES = Path(__file__).parent / 'fixtures/native_route'


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.history = RouteHistory()
        self.owner = Owner('fixture 1', 'instance', 1, 'first')
        self.history.bind(self.owner)
        self.fix = Waypoint.parse('ALPHA')
        self.active = Observation(self.fix, 'fix', Origin.OBSERVED, 'fixture', 1, 1)
        self.snap = RouteSnapshot(self.owner, 'A', 'active', 1, self.active)
        self.event = WaypointEvent(self.owner, 'A', 0, 1, self.fix, 'passage', 'sequence sensor',
                                   Observation(0, 's UTC', Origin.OBSERVED, 'passage clock', 1, 1))
        self.history.publish(self.snap)

    def test_revision_owner_continuity_and_retention(self):
        for i in range(35):
            self.assertTrue(self.history.record(replace(self.event, sequence=i, occurrence=i), 1, 4))
        self.assertEqual([e.sequence for e in self.history.events], list(range(3, 35)))
        self.assertFalse(self.history.record(replace(self.event, sequence=100), 1, 4))
        self.assertFalse(self.history.record(self.event, 1, 4))
        self.assertFalse(self.history.record(replace(self.event, revision='B', sequence=35), 1, 4))
        self.assertFalse(self.history.record(replace(self.event, sequence=35), 5, 4))
        self.history.interrupt()
        self.assertIsNone(self.history.current(2, 4))
        self.assertFalse(self.history.publish(self.snap))
        self.history.bind(replace(self.owner, leg='second'))
        self.assertFalse(self.history.publish(self.snap))
        self.assertFalse(self.history.events)

    def test_modified_missing_stale_and_changed_active(self):
        for execution in ('modified', 'unknown'):
            snap = replace(self.snap, execution=execution)
            self.assertIsNone(snap.fresh_field('active', 1, 4))
        snap = replace(self.snap, active=replace(self.active, value=Waypoint.parse('BRAVO')), received=8)
        self.history.publish(snap)
        self.assertFalse(self.history.events)
        self.assertIsNone(snap.fresh_field('active', 8, 4))
        self.assertIsNone(snap.fresh_field('following', 8, 4))
        with self.assertRaises(ValueError):
            replace(snap, following=self.active, discontinuity=True)

    def test_validity_and_historical_quantities(self):
        for quality in (Quality.MISSING, Quality.INVALID, Quality.STALE):
            missing = replace(self.active, value=None, origin=Origin.UNAVAILABLE, quality=quality)
            self.assertIsNone(replace(self.snap, active=missing).fresh_field('active', 1, 4))
            with self.assertRaises(ValueError):
                replace(self.active, quality=quality)
        fuel = replace(self.event.crossing, unit='kg', value=1234, source='passage fuel')
        self.assertTrue(self.history.record(replace(self.event, fuel=fuel), 1, 4))
        with self.assertRaises(ValueError):
            replace(self.event, fuel=replace(fuel, value=-1))
        with self.assertRaises(ValueError):
            replace(self.event, cause='passage', crossing=None)

    def test_occurrence_and_recovery(self):
        self.assertTrue(self.history.record(self.event, 1, 4))
        self.assertFalse(self.history.record(replace(self.event, sequence=2), 1, 4))
        self.history.interrupt(at=8)
        self.history.bind(self.owner)
        next_snap = replace(self.snap, received=10)
        self.assertFalse(self.history.publish(next_snap))
        self.assertFalse(self.history.recover(next_snap))  # cached pre-gap field
        next_snap = replace(next_snap, active=replace(self.active, received=10, sampled=10))
        self.assertTrue(self.history.recover(next_snap))
        later = replace(self.event, sequence=3, occurrence=2)
        self.assertFalse(self.history.record(later, 10, 4))
        later = replace(later, crossing=replace(later.crossing, sampled=10, received=10))
        self.assertTrue(self.history.record(later, 10, 4))

    def test_prediction_and_history(self):
        eta = Observation(0, 's UTC', Origin.PREDICTED, 'fixture', 1, 1)
        self.assertEqual(replace(self.snap, active_eta=eta).fresh_field('active_eta', 1, 4), eta)
        with self.assertRaises(ValueError):
            replace(self.event, crossing=eta)
        ata = replace(eta, origin=Origin.OBSERVED)
        for seconds in (86399, 0):
            replace(self.event, crossing=replace(ata, value=seconds))
        for field in ('fuel', 'altitude'):
            with self.assertRaises(ValueError):
                replace(self.event, crossing=ata, **{field: replace(ata, sampled=0, unit='kg')})
        with self.assertRaises(ValueError):
            replace(self.event, cause='manual', crossing=ata)
        with self.assertRaises(ValueError):
            replace(self.snap, active_eta=replace(eta, value=86400))

    def test_new_snapshot_cannot_refresh_an_old_crossing(self):
        self.assertTrue(self.history.publish(replace(self.snap, received=10,
                                                    active=replace(self.active, sampled=10, received=10))))
        self.assertFalse(self.history.record(self.event, 10, 4))
        event = replace(self.event, crossing=replace(self.event.crossing, sampled=10, received=10))
        self.assertTrue(self.history.record(event, 10, 4))


class DiagnosticTests(unittest.IsolatedAsyncioTestCase):
    async def test_fixture_subscription_filter_and_size_limit(self):
        header, refs = diag.read_manifest(FIXTURES / 'manifest.json')
        self.assertEqual(header['aircraft_version'], 'fixture')
        frames = (FIXTURES / 'passage.jsonl').read_text().splitlines()
        socket = AsyncMock()
        socket.recv.side_effect = iter(frames + [frames[-1]] * 20)
        file = BytesIO()
        evidence = diag.Evidence(file, 350)
        selected = dict(zip(('1', '2'), refs))
        self.assertEqual(await diag.stream(socket, selected, evidence, 0, lambda: 1), 'size limit')
        rows = [json.loads(line) for line in file.getvalue().splitlines()]
        self.assertEqual([r['values'][diag.UTC] for r in rows[:2]], [86399, 0])
        self.assertLessEqual(file.tell(), 350)
        socket.send.assert_awaited_once()
        self.assertEqual(json.loads(socket.send.await_args.args[0])['type'], 'dataref_subscribe_values')

    async def test_silent_socket_deadline_and_missing_field(self):
        header, refs = diag.read_manifest(FIXTURES / 'manifest.json')
        socket = AsyncMock()
        async def silent():
            await asyncio.sleep(10)
        socket.recv.side_effect = silent
        with patch.object(diag.xplane, 'discover', return_value=[
            dict(id=1, name=diag.UTC, value_type='float')]), patch('websockets.asyncio.client.connect') as connect:
            connect.return_value.__aenter__.return_value = socket
            file = BytesIO()
            reason = await diag.capture(header, refs, diag.Evidence(file), .1)
            self.assertEqual(reason, 'time limit')
            self.assertIn(b'"missing"', file.getvalue())
            self.assertIn(b'"plugin_version": "fixture"', file.getvalue())
