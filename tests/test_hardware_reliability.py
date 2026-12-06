"""Offline bridge, display writer and MENU lease integration regressions."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import sys
import tempfile
from threading import Event, Lock
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from opencmu.aircraft.flightfactor_menu import synthetic_menu

stub = ModuleType('opencmu.aircraft.flightfactor')
stub.ff = SimpleNamespace(BASE_WEBSOCKET_URI='mock-xplane')
with patch.dict(sys.modules, {'opencmu.aircraft.flightfactor': stub}):
    from opencmu.interfaces import hardware_status, lua_bridge, menu_lease, mobiflight


@asynccontextmanager
async def connected(socket):
    yield socket


@asynccontextmanager
async def running(*coroutines):
    tasks = [asyncio.create_task(coro) for coro in coroutines]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class MockSocket:
    def __init__(self):
        self.inbound = asyncio.Queue()
        self.sent = asyncio.Queue()
        self.closed = asyncio.Event()

    async def send(self, message):
        self.sent.put_nowait(message)

    async def recv(self):
        return await self.inbound.get()

    async def wait_closed(self):
        await self.closed.wait()


def publish_menu_ack(state, token):
    state.menu_ack = (token, asyncio.get_running_loop().time())
    state.menu_changed.set()


class BridgeHealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_menu_ack_flows_during_contending_probe_and_heartbeat_writes(self):
        b = lua_bridge
        socket = MockSocket()
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.display_ready = True
        ids = {ref: i for i, ref in enumerate([*b.REFS, b.PROBE_REF, b.ECHO_REF, b.MENU_READY_REF], 1)}
        loop = asyncio.get_running_loop()
        rest_lock = Lock()
        values = {'probe': 0, 'heartbeat': 0, 'lease': 0}
        probe_pending = asyncio.Event()
        hold_next_probe = Event()
        release_probe = Event()
        positive_ack = asyncio.Event()

        def write(name, value):
            held_probe = name == 'probe' and hold_next_probe.is_set() and not release_probe.is_set()
            if held_probe:
                loop.call_soon_threadsafe(probe_pending.set)
            with rest_lock:
                time.sleep(.06)
                loop.call_soon_threadsafe(values.__setitem__, name, value)
            if held_probe:
                # Response completion can lag server application and Lua's tick.
                release_probe.wait(.8)
                loop.call_soon_threadsafe(probe_pending.clear)

        async def frames():
            verified = 0
            snapshot = dict.fromkeys(b.REFS, 0)
            previous = {}
            while True:
                await asyncio.sleep(.035)
                lease = values['lease']
                live = values['heartbeat'] > 0 and values['probe'] > 0
                if live and lease < 0:
                    verified = -lease
                ack = lease if live and (lease < 0 or lease == verified) else 0
                data = {**snapshot, b.ECHO_REF: values['probe'], b.MENU_READY_REF: ack}
                snapshot = {}
                changes = {str(ids[ref]): value for ref, value in data.items() if previous.get(ref) != value}
                previous.update(data)
                if changes:
                    socket.inbound.put_nowait(json.dumps({
                        'type': 'dataref_update_values', 'data': changes,
                    }))
                if ack > 0:
                    positive_ack.set()

        async def display_and_observe():
            while state.overlay_ticket is None:
                await asyncio.sleep(.005)
            ticket = state.overlay_ticket
            hold_next_probe.set()
            await probe_pending.wait()
            self.assertLess(values['lease'], 0)
            state.overlay_sent = ticket
            state.menu_changed.set()
            await positive_ack.wait()
            while state.menu_ack[0] <= 0:
                await asyncio.sleep(.005)
            self.assertTrue(probe_pending.is_set())

        with (tempfile.TemporaryDirectory() as folder,
              patch.object(b, 'ff', stub.ff),
              patch.object(b, 'find_refs', return_value=('mock', ids)),
              patch.object(b, 'write_probe', side_effect=lambda _, __, value: write('probe', value)),
              patch.object(b.websockets, 'connect', return_value=connected(socket)),
              patch.object(b, 'PROBE_INTERVAL', .075),
              patch.object(hardware_status, 'discover_status', return_value='mock'),
              patch.object(hardware_status, 'write_status', side_effect=lambda _, value: write('heartbeat', value)),
              patch.object(menu_lease, 'discover', return_value=('mock', {})),
              patch.object(menu_lease, 'write_lease', side_effect=lambda _, __, value: write('lease', value))):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            async with running(b.watch_mode(state), hardware_status.watch_hardware_status(state),
                               menu_lease.watch_menu_lease(state), frames()):
                try:
                    await asyncio.wait_for(display_and_observe(), 3)
                finally:
                    release_probe.set()
                self.assertTrue(state.bridge_ready)
                self.assertGreater(values['heartbeat'], 0)
                self.assertGreater(state.menu_ack[0], 0)

    async def test_idle_subscription_verified_then_stalled_socket_fails_closed(self):
        b = lua_bridge
        socket = MockSocket()
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.display_ready = True
        ids = {ref: i for i, ref in enumerate([*b.REFS, b.PROBE_REF, b.ECHO_REF, b.MENU_READY_REF], 1)}
        loop = asyncio.get_running_loop()
        writes = asyncio.Queue()

        def update(values):
            socket.inbound.put_nowait(json.dumps({
                'type': 'dataref_update_values',
                'data': {str(ids[ref]): value for ref, value in values.items()},
            }))

        def write_probe(base, ref_id, token):
            self.assertEqual(ref_id, ids[b.PROBE_REF])
            loop.call_soon_threadsafe(writes.put_nowait, token)

        with (patch.object(b, 'ff', stub.ff),
              patch.object(b, 'find_refs', return_value=('mock', ids)),
              patch.object(b, 'write_probe', side_effect=write_probe),
              patch.object(b.websockets, 'connect', return_value=connected(socket)),
              patch.object(b, 'PROBE_INTERVAL', .02),
              patch.object(b, 'PROBE_TIMEOUT', .15)):
            async with running(b.watch_mode(state)):
                subscribe = json.loads(await asyncio.wait_for(socket.sent.get(), 1))
                self.assertIn({'id': ids[b.ECHO_REF]}, subscribe['params']['datarefs'])
                self.assertIn({'id': ids[b.MENU_READY_REF]}, subscribe['params']['datarefs'])
                first = await asyncio.wait_for(writes.get(), 1)
                update(dict.fromkeys(b.REFS, 0) | {b.ECHO_REF: -first})
                second = await asyncio.wait_for(writes.get(), 1)
                self.assertFalse(state.bridge_ready)
                update({b.ECHO_REF: second})
                await asyncio.wait_for(state.menu_changed.wait(), 1)
                self.assertTrue(state.bridge_ready)
                third = await asyncio.wait_for(writes.get(), 1)
                update({b.ECHO_REF: third, b.MENU_READY_REF: -42})
                # No key, mode, cursor or slot changes are needed for health.
                fourth = await asyncio.wait_for(writes.get(), 1)
                self.assertTrue(state.bridge_ready)
                self.assertEqual(state.menu_ack[0], -42)
                self.assertGreater(hardware_status.status_value(state, 7), 0)
                state.overlay_sent = state.overlay_ticket = object()
                state.app.select(2)
                state.menu_changed.clear()
                update({b.ECHO_REF: second})  # a stale echo cannot renew health
                await asyncio.wait_for(state.menu_changed.wait(), 1)
                self.assertNotEqual(fourth, second)
                self.assertFalse(socket.closed.is_set())
                self.assertFalse(state.bridge_ready)
                self.assertEqual(state.menu_ack, (0, 0.0))
                self.assertIsNone(state.overlay_ticket)
                self.assertIsNone(state.overlay_sent)
                self.assertEqual(state.app.mode, 0)
                self.assertEqual(hardware_status.status_value(state, 7), 0)


class DisplayLeaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_patch_uses_subscription_ack_without_a_rest_get(self):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        loop = asyncio.get_running_loop()
        token = -42

        def write(base, ids, requested):
            self.assertEqual(requested, token)
            time.sleep(.8)  # A further slow REST GET previously exhausted the budget.
            loop.call_soon_threadsafe(publish_menu_ack, state, token)

        with (tempfile.TemporaryDirectory() as folder,
              patch.object(menu_lease, 'write_lease', side_effect=write) as patch_lease,
              self.assertLogs(menu_lease.LOG, level='DEBUG') as logs):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            issued = await menu_lease.wait_for_ack(state, 'mock', {}, token, None)
            self.assertLess(loop.time() - issued, 1.5)
            self.assertTrue(any('PATCH' in line and 'elapsed=' in line for line in logs.output))
            self.assertTrue(any('subscription ack=' in line and 'total=' in line for line in logs.output))
            patch_lease.assert_called_once()

    async def test_matching_subscription_ack_after_freshness_cutoff_is_rejected(self):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        loop = asyncio.get_running_loop()

        def write(*args):
            time.sleep(.07)
            loop.call_soon_threadsafe(publish_menu_ack, state, -42)

        with (tempfile.TemporaryDirectory() as folder,
              patch.object(menu_lease, 'write_lease', side_effect=write),
              patch.object(menu_lease, 'ACK_FRESHNESS', .05)):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            with self.assertRaisesRegex(TimeoutError, 'matching readback too old'):
                await menu_lease.wait_for_ack(state, 'mock', {}, -42, None)

    async def test_subscription_ignores_preexisting_matching_ack(self):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        publish_menu_ack(state, -42)
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(menu_lease, 'write_lease'),
              patch.object(menu_lease, 'ACK_TIMEOUT', .05)):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            with self.assertRaisesRegex(TimeoutError, 'not acknowledged'):
                await menu_lease.wait_for_ack(state, 'mock', {}, -42, None)

    async def test_delayed_lua_arm_and_readback_preserve_overlay(self):
        await self.exercise_delayed_lua_arm(slow_publication=False)

    async def test_slow_publication_renews_negative_verification(self):
        await self.exercise_delayed_lua_arm(slow_publication=True)

    async def test_arm_ack_timeout_revokes_before_retry(self):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        loop = asyncio.get_running_loop()
        writes = asyncio.Queue()

        def write(base, ids, token):
            loop.call_soon_threadsafe(writes.put_nowait, token)
            loop.call_soon_threadsafe(publish_menu_ack, state, min(token, 0))

        with (tempfile.TemporaryDirectory() as folder,
              patch.object(menu_lease, 'discover', return_value=('mock', {})),
              patch.object(menu_lease, 'write_lease', side_effect=write),
              patch.object(menu_lease, 'ACK_TIMEOUT', .15)):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            async with running(menu_lease.watch_menu_lease(state)):
                async with asyncio.timeout(2):
                    verification = await writes.get()
                    await state.changed.wait()
                    state.overlay_sent = state.overlay_ticket
                    state.menu_changed.set()
                    while (token := await writes.get()) != 0:
                        self.assertEqual(token, -verification)
                    self.assertIsNone(state.overlay_ticket)
                    with self.assertRaises(TimeoutError):
                        await asyncio.wait_for(writes.get(), .1)

    async def exercise_delayed_lua_arm(self, *, slow_publication):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        loop = asyncio.get_running_loop()
        requests = asyncio.Queue()
        publication = asyncio.Event()
        permit_arm = asyncio.Event()
        armed = asyncio.Event()
        tokens = []
        wire_token = verified = 0

        def patch_token(token):
            nonlocal wire_token
            wire_token = token
            tokens.append(token)
            requests.put_nowait(token)

        def write(base, ids, token):
            time.sleep(.012)  # PATCH and subscription updates run independently.
            loop.call_soon_threadsafe(patch_token, token)

        async def frames():
            nonlocal verified
            while True:
                await asyncio.sleep(.08)
                if wire_token < 0:
                    verified = -wire_token
                    armed.clear()
                    publish_menu_ack(state, wire_token)
                elif wire_token and permit_arm.is_set() and (wire_token == verified or armed.is_set()):
                    armed.set()
                    publish_menu_ack(state, wire_token)
                else:
                    publish_menu_ack(state, 0)

        async def publish():
            await state.changed.wait()
            ticket = state.overlay_ticket
            await publication.wait()
            state.overlay_sent = ticket
            state.menu_changed.set()

        with (tempfile.TemporaryDirectory() as folder,
              patch.object(menu_lease, 'discover', return_value=('mock', {})),
              patch.object(menu_lease, 'write_lease', side_effect=write)):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            async with running(frames(), publish(), menu_lease.watch_menu_lease(state)):
                async with asyncio.timeout(3):
                    verified_request = await requests.get()
                    if slow_publication:
                        while (refreshed := await requests.get()) == verified_request:
                            pass
                        self.assertLess(refreshed, 0)
                        verified_request = refreshed
                    else:
                        await state.changed.wait()
                    ticket = state.overlay_ticket
                    self.assertIsNotNone(ticket)
                    self.assertIsNone(state.overlay_sent)
                    publication.set()
                    while (initial_arm := await requests.get()) < 0:
                        pass
                    self.assertEqual(initial_arm, -verified_request)
                    await asyncio.sleep(.38)  # Longer than the normal renewal interval.
                    self.assertIs(state.overlay_ticket, ticket)
                    self.assertEqual({token for token in tokens if token > 0}, {initial_arm})
                    self.assertNotIn(0, tokens)
                    permit_arm.set()
                    await armed.wait()
                    while (renewal := await requests.get()) == initial_arm:
                        pass
                    self.assertEqual(renewal, initial_arm % 1_000_000 + 1)
                    self.assertIs(state.overlay_ticket, ticket)

    async def test_blocked_send_withdraws_heartbeat_and_reconnects(self):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = True
        device = SimpleNamespace(get_endpoint=lambda: 'mock-display')
        first, second = MockSocket(), MockSocket()
        blocked = asyncio.Event()
        loop = asyncio.get_running_loop()
        statuses = asyncio.Queue()
        connections = []

        async def stalled_send(frame):
            if frame == mobiflight.enhance(state.native).display:
                blocked.set()
                await asyncio.Future()
            await MockSocket.send(first, frame)

        @asynccontextmanager
        async def connect(*args, **kwargs):
            self.assertFalse(state.display_ready)
            socket = (first, second)[len(connections)]
            self.assertTrue(not connections or connections[-1].closed.is_set())
            connections.append(socket)
            try:
                yield socket
            finally:
                self.assertFalse(state.display_ready)
                self.assertIsNone(state.overlay_ticket)
                self.assertEqual(hardware_status.status_value(state, 7), 0)
                socket.closed.set()

        first.send = stalled_send
        with (patch.object(mobiflight.websockets, 'connect', side_effect=connect),
              patch.object(mobiflight, 'DISPLAY_SEND_TIMEOUT', .05),
              patch.object(mobiflight, 'DISPLAY_RETRY_DELAY', .01),
              patch.object(hardware_status, 'discover_status', return_value='mock'),
              patch.object(hardware_status, 'write_status',
                           side_effect=lambda url, n: loop.call_soon_threadsafe(statuses.put_nowait, n))):
            async with running(mobiflight.send_display(device, state)):
                self.assertEqual(await asyncio.wait_for(first.sent.get(), 1), mobiflight.FONT)
                self.assertEqual(await asyncio.wait_for(first.sent.get(), 1), state.native)
                await asyncio.sleep(.07)
                self.assertEqual(connections, [first])
                async with running(hardware_status.watch_hardware_status(state)):
                    self.assertGreater(await asyncio.wait_for(statuses.get(), 1), 0)
                    state.overlay_ticket = object()
                    state.changed.set()
                    await asyncio.wait_for(blocked.wait(), 1)
                    self.assertEqual(await asyncio.wait_for(second.sent.get(), 1), mobiflight.FONT)
                    self.assertEqual(await asyncio.wait_for(second.sent.get(), 1), state.native)
                    self.assertTrue(state.display_ready)
                    self.assertIsNone(state.overlay_sent)
                    self.assertEqual(hardware_status.status_value(state, 7), 0)
                    self.assertEqual(await asyncio.wait_for(statuses.get(), 1), 0)
                    self.assertGreater(await asyncio.wait_for(statuses.get(), 1), 0)

    async def test_lease_arms_only_after_display_send_completes(self):
        await self.exercise_send(invalidate=False)

    async def test_invalidated_inflight_frame_cannot_arm(self):
        await self.exercise_send(invalidate=True)

    async def exercise_send(self, *, invalidate):
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.bridge_ready = True
        device = SimpleNamespace(get_endpoint=lambda: 'mock-display')
        enhanced = mobiflight.enhance(state.native).display
        socket = MockSocket()
        started = asyncio.Event()
        release = asyncio.Event()
        writes = asyncio.Queue()
        loop = asyncio.get_running_loop()

        async def send(frame):
            if frame == enhanced:
                started.set()
                await release.wait()
            await MockSocket.send(socket, frame)

        def write(base, ids, token):
            loop.call_soon_threadsafe(writes.put_nowait, token)
            loop.call_soon_threadsafe(publish_menu_ack, state, token)

        socket.send = send
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(mobiflight.websockets, 'connect', return_value=connected(socket)),
              patch.object(menu_lease, 'discover', return_value=('mock', {})),
              patch.object(menu_lease, 'write_lease', side_effect=write)):
            state.link.root = Path(folder)
            (state.link.root / 'enable_native_menu.flag').touch()
            async with running(mobiflight.send_display(device, state), menu_lease.watch_menu_lease(state)):
                await asyncio.wait_for(started.wait(), 1)
                self.assertLess(await asyncio.wait_for(writes.get(), 1), 0)
                self.assertIsNone(state.overlay_sent)
                if invalidate:
                    state.bridge_ready = False
                    state.withdraw_overlay()
                    while (revoke := await asyncio.wait_for(writes.get(), 1)) < 0:
                        pass
                    self.assertEqual(revoke, 0)
                    release.set()
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), mobiflight.FONT)
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), state.native)
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), enhanced)
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), state.native)
                    self.assertIsNone(state.overlay_sent)
                    self.assertIsNone(state.overlay_ticket)
                else:
                    # Let the lease worker cycle while the writer is still blocked.
                    self.assertLess(await asyncio.wait_for(writes.get(), 1), 0)
                    release.set()
                    while (arm := await asyncio.wait_for(writes.get(), 1)) < 0:
                        pass
                    self.assertGreater(arm, 0)
                    self.assertIs(state.overlay_sent, state.overlay_ticket)

    async def test_native_cap_and_urgent_mode_change(self):
        state = mobiflight.DisplayState()
        state.native = 'native first'
        device = SimpleNamespace(get_endpoint=lambda: 'mock-display')
        socket = MockSocket()
        sleep_started = asyncio.Event()
        original_wait = asyncio.wait
        loop = asyncio.get_running_loop()

        async def observe_wait(*args, **kwargs):
            if kwargs.get('timeout', 0):
                sleep_started.set()
            return await original_wait(*args, **kwargs)

        with (patch.object(mobiflight.websockets, 'connect', return_value=connected(socket)),
              patch.object(mobiflight.asyncio, 'wait', side_effect=observe_wait)):
            async with running(mobiflight.send_display(device, state)):
                await asyncio.wait_for(socket.sent.get(), 1)  # font
                self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), 'native first')
                start = loop.time()
                state.native = 'native second'
                state.changed.set()
                self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), 'native second')
                self.assertGreaterEqual(loop.time() - start, .085)
                sleep_started.clear()
                state.native = 'pending native frame'
                state.changed.set()
                await asyncio.wait_for(sleep_started.wait(), 1)
                start = loop.time()
                state.app.select(2)
                state.changed.set()
                self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), state.session.render())
                self.assertLess(loop.time() - start, .08)
