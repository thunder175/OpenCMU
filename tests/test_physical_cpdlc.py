"""Physical CDU composition and shared Hoppie traffic, using offline fixtures."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from opencmu.aircraft.flightfactor_menu import synthetic_menu
from opencmu.core.keys import CHARS
from opencmu.services.cpdlc_codec import decode
from opencmu.services.hoppie import ProtocolError
from opencmu.services.live_atc import LiveATC
from opencmu.services.virtual_atc import VirtualATC
from tests.test_hardware_reliability import (
    MockSocket, connected, hardware_status, lua_bridge, mobiflight, running, stub,
)


CONTROLLED = {'profile': 'controlled-peer', 'peer': 'TESTPEER'}
ACCEPTED = ('TESTPEER', 'cpdlc', '/data2/12/1/NE/LOGON ACCEPTED')
UPLINK = ('TESTPEER', 'cpdlc', '/data2/13//WU/BENIGN SIM TEST')
KEYS = {char: code for code, char in CHARS.items()}


def frame_text(frame):
    return ''.join(cell[0] if cell else ' ' for cell in json.loads(frame)['Data'])


class PhysicalCompositionTests(unittest.TestCase):
    def test_live_simulation_profile_and_legacy_manual_use_read_only_captain_service(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for profile in ('live-sim', 'manual'):
                with self.subTest(profile=profile):
                    (root / 'config.json').write_text(json.dumps({
                        'mode': 'live', 'experimental_atc': {'profile': profile},
                    }))
                    state = mobiflight.DisplayState(root=root, captain=True)
                    service = state.app.atc.service
                    self.assertIs(state.link.cpdlc_handler, service)
                    self.assertTrue(service.sequential)
                    self.assertTrue(service.valid_station('SIMA'))
                    service.state, service.service_availability = 'LOGON ACCEPTED', 'AVAILABLE'
                    state.link.active = service.flight = 'TEST1'
                    state.link.status = 'CONNECTED'
                    self.assertFalse(service.responses_enabled)
                    self.assertFalse(service.request_ready)

    def test_validation_profile_uses_existing_captain_runtime(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            profile = {'profile': 'response-validation', 'peer_consent': True, 'peers': ['OCMUT1']}
            (root / 'config.json').write_text(json.dumps({'mode': 'live', 'experimental_atc': profile}))
            state = mobiflight.DisplayState(root=root, captain=True)
            self.assertIs(state.session.link, state.link)
            self.assertIs(state.link.cpdlc_handler, state.app.atc.service)
            self.assertTrue(state.app.atc.service.response_validation)
            self.assertFalse(state.app.atc.service.responses_enabled)

    def test_opt_in_requires_captain_live_link_and_valid_profile(self):
        cases = [
            ('live', {}, True),
            ('demo', CONTROLLED, True),
            ('demo', {'profile': 'live-sim'}, True),
            ('live', CONTROLLED, False),
            ('live', {'profile': 'controlled-peer', 'peer': 'KUSA'}, True),
            ('live', {'profile': 'controlled-peer', 'peer': 'SERVER'}, True),
            ('live', {'profile': 'controlled-peer'}, True),
            ('live', {'profile': 'kusa-probe', 'peer': 'TESTPEER'}, True),
            ('live', {'profile': 'unknown'}, True),
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for mode, atc, captain in cases:
                with self.subTest(mode=mode, atc=atc, captain=captain):
                    (root / 'config.json').write_text(json.dumps({'mode': mode, 'experimental_atc': atc}))
                    state = mobiflight.DisplayState(root=root, captain=captain)
                    self.assertIs(type(state.app.atc.service), VirtualATC)
                    self.assertEqual(state.app.atc.service.history_path, root / 'atc_history.json')
                    self.assertIsNone(state.link.cpdlc_handler)
                    self.assertEqual(state.link.mode, mode)


class PhysicalTrafficTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.calls = []
        self.records = []
        self.fail_poll = False
        self.fail_cpdlc = False

    def exchange(self, credential, owner, kind, peer, body):
        self.assertEqual(credential, 'FAKE-KEY')
        self.calls.append((kind, owner, peer, body))
        if kind == 'poll':
            if self.fail_poll:
                raise ProtocolError('SERVER REJECTED')
            return self.records
        if kind == 'cpdlc' and self.fail_cpdlc:
            raise TimeoutError()
        return []

    def compose(self, profile=CONTROLLED):
        (self.root / 'config.json').write_text(json.dumps({'mode': 'live', 'experimental_atc': profile}))
        self.state = mobiflight.DisplayState(
            root=self.root, captain=True, exchange=self.exchange, credential='FAKE-KEY',
        )
        self.link = self.state.link
        self.app = self.state.app
        self.pages = self.app.atc
        self.service = self.pages.service
        self.assertIsInstance(self.service, LiveATC)
        self.assertIs(self.state.session.link, self.link)
        self.assertIs(self.link.cpdlc_handler, self.service)

    async def drain(self):
        self.link.last_request = 0
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)

    async def action(self, name, *args):
        self.assertEqual(self.link.submit(name, *args), '')
        await self.drain()

    async def poll(self, *records):
        self.records = list(records)
        await self.action('poll')

    def type_keys(self, text):
        for char in text:
            self.state.session.key(KEYS[char])

    async def logon(self):
        self.app.select(2)
        self.app.go('STATUS')
        self.type_keys('TEST1')
        self.state.session.key(1)
        self.state.session.key(11)
        await self.drain()

        self.state.session.select(1)
        self.assertEqual(self.pages.station, '')
        self.state.session.key(7)
        self.assertEqual(self.app.notice, 'ENTER ATS UNIT AT 1L')
        self.type_keys('OTHER')
        self.state.session.key(1)
        self.state.session.key(7)
        self.assertEqual(self.pages.station, '')
        self.assertEqual([call[0] for call in self.calls], ['ping'])
        self.app.scratch = ''
        self.type_keys('TESTPEER')
        self.state.session.key(1)
        self.state.session.key(7)
        await self.drain()
        self.assertEqual(self.service.state, 'LOGON RELAYED')
        self.assertIn('LOGON RELAYED', frame_text(self.state.current()))
        self.assertEqual(self.calls[-1][2], 'TESTPEER')
        self.assertEqual(decode(self.calls[-1][3]).body, 'REQUEST LOGON')
        await self.poll(ACCEPTED)
        self.assertEqual(self.service.state, 'LOGON ACCEPTED')
        self.assertEqual(self.service.service_availability, 'UNKNOWN')
        self.assertIn('LOGON ACCEPTED', frame_text(self.state.current()))
        self.assertIn('UNKNOWN', frame_text(self.state.current()))
        self.service.mark_read(self.service.messages[-1])

    async def test_mixed_poll_msg_native_fmc_and_relayed_response(self):
        self.compose()
        state = self.state
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        async with running(self.link.run()):
            await self.logon()
            self.assertEqual(hardware_status.status_value(state, 8), 16)

            b = lua_bridge
            bridge = b.Bridge(state)
            bridge.update({b.MODE_REF: 1, b.SEQ_REF: 0, b.CURSOR_REF: 0, **dict.fromkeys(b.SLOT_REFS, 0)})
            bridge.update({b.MODE_REF: 0, b.SEQ_REF: 1, b.CURSOR_REF: 1, b.SLOT_REFS[0]: 190})
            self.assertEqual(state.current(), state.native)
            await self.poll(UPLINK, ('DISPATCH', 'telex', 'MOCK ACARS'),
                            ('OTHER', 'cpdlc', '/data2/14//WU/OTHER PEER'))
            self.assertEqual(self.link.history[-1]['body'], 'MOCK ACARS')
            self.assertEqual(self.link.dispatcher.held[-1]['peer'], 'OTHER')
            self.assertEqual(self.service.service_availability, 'AVAILABLE')
            self.assertEqual(hardware_status.status_value(state, 8), 17)
            self.assertEqual(state.current(), state.native)

            bridge.update({b.MODE_REF: 1, b.SEQ_REF: 2, b.CURSOR_REF: 2, b.SLOT_REFS[1]: 291})
            self.assertEqual(self.pages.screen, 'UPLINK')
            self.state.session.key(11)
            self.assertEqual(self.pages.screen, 'VERIFY RESPONSE')
            self.assertIn('SEND>', frame_text(state.current()))
            count = len(self.calls)
            self.state.session.key(11)
            await self.drain()
            self.assertEqual(len(self.calls), count + 1)
            packet = decode(self.calls[-1][3])
            self.assertEqual((packet.mrn, packet.body), (13, 'WILCO'))
            self.assertEqual(self.pages.selected.status, 'RELAYED')
            self.assertEqual(hardware_status.status_value(state, 8), 17)  # ACARS unread
            self.link.history[-1]['unread'] = False
            self.assertEqual(hardware_status.status_value(state, 8), 16)

    async def test_bridge_loss_keeps_network_session_then_reset_retires_uplink(self):
        self.compose()
        state = self.state
        b = lua_bridge
        state.native = synthetic_menu()
        state.bridge_ready = state.display_ready = True
        async with running(self.link.run()):
            await self.logon()
            with (patch.object(b, 'ff', stub.ff),
                  patch.object(b, 'find_refs', return_value=('mock', {})),
                  patch.object(b.websockets, 'connect', return_value=connected(MockSocket())),
                  patch.object(b, 'read_subscription', side_effect=TimeoutError('mock bridge loss'))):
                async with running(b.watch_mode(state)):
                    await asyncio.wait_for(state.menu_changed.wait(), 1)
                    self.assertEqual(state.current(), state.native)
                    self.assertEqual(hardware_status.status_value(state, 8), 0)
                    self.assertEqual(self.service.state, 'LOGON ACCEPTED')
                    await self.poll(UPLINK)
            old = self.service.messages[-1]
            self.assertTrue(old.unread)
            # Reconnect takes a fresh baseline without replaying the stale slot.
            state.bridge_ready = True
            bridge = b.Bridge(state)
            bridge.update({b.MODE_REF: 0, b.SEQ_REF: 4, b.CURSOR_REF: 4,
                           **(dict.fromkeys(b.SLOT_REFS, 0) | {b.SLOT_REFS[3]: 491})})
            self.assertEqual(self.app.mode, 0)
            self.assertEqual(hardware_status.status_value(state, 8), 17)
            bridge.update({b.MODE_REF: 1, b.SEQ_REF: 5, b.CURSOR_REF: 5, b.SLOT_REFS[4]: 591})
            self.assertIs(self.pages.selected, old)
            self.state.session.key(11)
            self.assertEqual(self.pages.screen, 'VERIFY RESPONSE')
            self.fail_poll = True
            await self.poll()
            self.fail_poll = False
            await self.action('connect', 'TEST1')
            await self.poll(UPLINK)
            self.assertEqual(self.link.dispatcher.held[-1]['body'], UPLINK[2])
            self.assertEqual(old.status, 'STALE')
            self.assertEqual(self.service.state, 'RECOVERY REQUIRED')
            self.assertTrue(self.service.link_online)
            self.assertFalse(self.service.responses_enabled)
            self.state.session.key(11)
            self.assertEqual([call[0] for call in self.calls].count('cpdlc'), 1)

    async def test_response_timeout_blocks_resend(self):
        self.compose()
        async with running(self.link.run()):
            await self.logon()
            await self.poll(UPLINK)
            self.state.session.select(1)
            self.state.session.key(11)
            self.assertIn('SEND>', frame_text(self.state.current()))
            self.fail_cpdlc = True
            self.state.session.key(11)
            await self.drain()
            self.assertEqual(self.service.state, 'UNCERTAIN')
            self.assertEqual(self.pages.selected.status, 'UNKNOWN')
            self.state.session.key(5)
            self.state.session.key(11)
            self.assertEqual([call[0] for call in self.calls].count('cpdlc'), 2)

    async def test_kusa_probe_remains_response_disabled(self):
        self.compose({'profile': 'kusa-probe'})
        async with running(self.link.run()):
            self.app.fields['flight'] = 'TEST1'
            await self.action('connect', 'TEST1')
            self.state.session.select(1)
            self.assertEqual(self.pages.station, 'KUSA')
            self.type_keys('OTHER')
            self.state.session.key(1)
            self.assertEqual(self.pages.station, 'KUSA')
            self.state.session.key(7)
            await self.drain()
            await self.poll(('KUSA', 'cpdlc', ACCEPTED[2]), ('KUSA', 'cpdlc', UPLINK[2]),
                            ('KUSA', 'cpdlc', '/data2/14//NE/CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION'))
            self.assertEqual(self.service.state, 'LOGON ACCEPTED')
            self.assertEqual(self.service.service_availability, 'UNAVAILABLE')
            self.assertFalse(self.service.responses_enabled)
            message = self.service.messages[-2]
            self.pages.open(message)
            self.state.session.key(5)
            self.assertFalse(self.service.respond(message, 'WILCO'))
            self.assertEqual([call[0] for call in self.calls].count('cpdlc'), 1)
