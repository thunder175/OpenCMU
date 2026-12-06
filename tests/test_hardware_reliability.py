"""Offline bridge, display writer and MENU lease integration regressions."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import sys
import tempfile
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


class BridgeHealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_idle_subscription_verified_then_stalled_socket_fails_closed(self):
        b = lua_bridge
        socket = MockSocket()
        state = mobiflight.DisplayState()
        state.native = synthetic_menu()
        state.display_ready = True
        ids = {ref: i for i, ref in enumerate([*b.REFS, b.PROBE_REF, b.ECHO_REF], 1)}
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
                first = await asyncio.wait_for(writes.get(), 1)
                update(dict.fromkeys(b.REFS, 0) | {b.ECHO_REF: -first})
                second = await asyncio.wait_for(writes.get(), 1)
                self.assertFalse(state.bridge_ready)
                update({b.ECHO_REF: second})
                await asyncio.wait_for(state.menu_changed.wait(), 1)
                self.assertTrue(state.bridge_ready)
                third = await asyncio.wait_for(writes.get(), 1)
                update({b.ECHO_REF: third})
                # No key, mode, cursor or slot changes are needed for health.
                fourth = await asyncio.wait_for(writes.get(), 1)
                self.assertTrue(state.bridge_ready)
                self.assertGreater(hardware_status.status_value(state, 7), 0)
                state.overlay_sent = state.overlay_ticket = object()
                state.app.select(2)
                state.menu_changed.clear()
                update({b.ECHO_REF: second})  # a stale echo cannot renew health
                await asyncio.wait_for(state.menu_changed.wait(), 1)
                self.assertNotEqual(fourth, second)
                self.assertFalse(socket.closed.is_set())
                self.assertFalse(state.bridge_ready)
                self.assertIsNone(state.overlay_ticket)
                self.assertIsNone(state.overlay_sent)
                self.assertEqual(state.app.mode, 0)
                self.assertEqual(hardware_status.status_value(state, 7), 0)


class DisplayLeaseTests(unittest.IsolatedAsyncioTestCase):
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
        verified = False

        async def send(frame):
            if frame == enhanced:
                started.set()
                await release.wait()
            await MockSocket.send(socket, frame)

        def exchange(base, ids, token):
            nonlocal verified
            loop.call_soon_threadsafe(writes.put_nowait, token)
            if token < 0 and not verified:
                verified = True
                return 0
            return token

        socket.send = send
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(mobiflight.websockets, 'connect', return_value=connected(socket)),
              patch.object(menu_lease, 'discover', return_value=('mock', {})),
              patch.object(menu_lease, 'exchange', side_effect=exchange)):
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
