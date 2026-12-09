"""Shared diagnostics and continuity of hardware/communications under telemetry faults."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from opencmu.aircraft.xplane import XPlaneTelemetry
from opencmu.core.session import Session
from opencmu.pages.telemetry import TELEMETRY
from opencmu.services.telemetry.fixtures import FixtureTelemetry
from opencmu.services.telemetry.model import State
from tests.test_hardware_reliability import MockSocket, connected, hardware_status, mobiflight, running
from tests.test_xplane_telemetry import Socket, records, until
from tools.build_page_atlas import no_exchange


def text(session):
    return ''.join(cell[0] if cell else ' ' for cell in json.loads(session.render())['Data'])


def diagnostics(session):
    session.config()
    session.key(5)
    session.cdu.config.diagnostic_mode = True
    session.key(8)
    assert session.cdu.screen == TELEMETRY


class SharedTelemetry(unittest.TestCase):
    def test_native_configuration_default_validation_and_captain_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for value, expected in ((None, State.DISABLED), ({'enabled': 1}, State.UNAVAILABLE),
                                    ({'enabled': False}, State.DISABLED), ({'enabled': True}, State.UNAVAILABLE)):
                with self.subTest(value=value):
                    (root / 'config.json').write_text(json.dumps(
                        {'telemetry': value} if value is not None else {}))
                    captain = mobiflight.DisplayState(root=root, captain=True, exchange=no_exchange)
                    secondary = mobiflight.DisplayState(root=root, captain=False, exchange=no_exchange)
                    self.assertEqual(isinstance(captain.session.telemetry, mobiflight.XPlaneTelemetry),
                                     bool(value) and value['enabled'] is True)
                    self.assertEqual(captain.session.telemetry.snapshot().state, expected)
                    self.assertEqual(secondary.session.telemetry.snapshot().state, State.DISABLED)

    def test_aircraft_state_displays_valid_masses_and_flow_in_pounds(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = FixtureTelemetry()
            fixture.choose('Cruise')
            session = Session(lambda: None, root=Path(directory), telemetry=fixture, exchange=no_exchange)
            diagnostics(session)
            session.cdu.page = 2
            frame = text(session)
            self.assertIn('FOB LB', frame)
            self.assertIn('GROSS WT LB', frame)
            self.assertIn('TOTAL FLOW LB/H', frame)
            for kg in (22000, 134500, 4600):
                self.assertIn(f'{kg / .45359237:.0f}', frame)
            self.assertEqual(fixture.snapshot().value('fuel_kg'), 22000)
            fixture.choose('Stale')
            self.assertIn('STALE', text(session))

    def test_diagnostics_share_fixture_and_gate_access(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = FixtureTelemetry()
            fixture.choose('Cruise')
            standalone = Session(lambda: None, root=root, telemetry=fixture, exchange=no_exchange)
            captain = mobiflight.DisplayState(root=root, captain=True, telemetry=fixture, exchange=no_exchange)
            standalone.config()
            standalone.key(5)
            self.assertNotIn('TELEMETRY>', text(standalone))
            standalone.key(8)
            self.assertEqual(standalone.cdu.screen, 'CONFIG DIAGNOSTICS')
            diagnostics(standalone)
            diagnostics(captain.session)
            for heading in ('AIRCRAFT STATUS', 'POS / ENVIRONMENT', 'AIRCRAFT STATE', 'FLIGHT PARAMETERS'):
                self.assertIn(heading, text(standalone))
                self.assertEqual(text(standalone), text(captain.session))
                standalone.key(29)
                captain.session.key(29)
            fixture.choose('Stale')
            standalone.key(28)
            standalone.key(28)
            self.assertIn('STALE', text(standalone))
            self.assertNotIn('35000', text(standalone))
            standalone.key(6)
            self.assertEqual(standalone.cdu.screen, 'CONFIG DIAGNOSTICS')


class IndependentTelemetry(unittest.IsolatedAsyncioTestCase):
    async def test_stalled_telemetry_does_not_own_captain_display_or_acars_worker(self):
        socket = Socket()
        flight_events = []
        test_loop = asyncio.get_running_loop()
        heartbeat = asyncio.Queue()

        @asynccontextmanager
        async def connect(*args, **kwargs):
            yield socket

        provider = XPlaneTelemetry(lambda: None, lambda *args, **kwargs: flight_events.append(args),
                                   discover_refs=lambda: records('fuel_kg', 'uptime'), connect=connect)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'config.json').write_text(json.dumps(
                {'mode': 'live', 'experimental_atc': {'profile': 'live-sim'}}))
            traffic = []

            def exchange(code, flight, kind, facility, body):
                traffic.append((kind, body))
                return []

            state = mobiflight.DisplayState(root=root, captain=True, telemetry=provider,
                                           credential='FIXTURE', exchange=exchange)
            state.native = mobiflight.WAITING
            state.bridge_ready = True
            link = state.link
            atc = state.app.atc.service
            display = MockSocket()
            device = SimpleNamespace(get_endpoint=lambda: 'mock-captain')
            with (patch.object(mobiflight.websockets, 'connect', return_value=connected(display)),
                  patch.object(hardware_status, 'discover_status', return_value='mock-status'),
                  patch.object(hardware_status, 'write_status',
                               side_effect=lambda _, value: test_loop.call_soon_threadsafe(heartbeat.put_nowait, value))):
                async with running(provider.run(), link.run(), mobiflight.send_display(device, state),
                                   hardware_status.watch_hardware_status(state)):
                    await asyncio.wait_for(socket.outgoing.get(), 1)
                    self.assertEqual(await asyncio.wait_for(display.sent.get(), 1), mobiflight.FONT)
                    self.assertEqual(await asyncio.wait_for(display.sent.get(), 1), state.native)
                    async with asyncio.timeout(2):
                        while not await heartbeat.get():
                            pass
                    self.assertEqual(link.submit('connect', 'SYN42'), '')
                    await until(lambda: not link.busy)
                    link.last_request = 0
                    self.assertTrue(atc.connect('SIMA', 'SYN42'))
                    await until(lambda: not link.busy)
                    link.receive([('SIMA', 'CPDLC', '/data2/10/1/NE/LOGON ACCEPTED')])
                    self.assertEqual(atc.state, 'LOGON ACCEPTED')

                    socket.incoming.put_nowait(OSError('fixture interrupted telemetry'))
                    await until(lambda: provider.snapshot().state == State.DISCONNECTED)
                    self.assertTrue(atc.active)
                    self.assertEqual(link.active, 'SYN42')
                    link.last_request = 0
                    self.assertEqual(link.submit('telex', 'DISPATCH', 'OFFLINE SIM TEST'), '')
                    await until(lambda: not link.busy)
                    self.assertEqual(traffic[-1], ('telex', 'OFFLINE SIM TEST'))
                    state.session.select(2)
                    state.changed.set()
                    self.assertNotEqual(await asyncio.wait_for(display.sent.get(), 1), state.native)
                    state.session.select(0)
                    state.changed.set()
                    self.assertEqual(await asyncio.wait_for(display.sent.get(), 1), state.native)
        self.assertEqual(flight_events, [('telemetry', 'acquisition_error')])
