"""Pilot-selected facilities exercise the shared link, CDU and in-memory archives offline."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from opencmu.core.session import Session
from opencmu.services.cpdlc_codec import MAX_MESSAGE_ID, decode
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from tests.test_pagani_loadsheet import RAW
from tests.test_simbrief import OFP


class ManualTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / 'config.json').write_text(json.dumps({
            'mode': 'live', 'experimental_atc': {'profile': 'live-sim'},
            'airline': {'preset': 'pagani-air-cargo'},
            'simbrief': {'pilot_id': '42'},
        }))
        self.calls = []
        self.fail_send = False
        self.incoming = []

        def exchange(code, owner, kind, peer, body):
            self.assertEqual(code, 'FAKE')
            self.calls.append((kind, owner, peer, body))
            if self.fail_send and kind == 'cpdlc':
                raise TimeoutError()
            return self.incoming if kind == 'poll' else []

        self.link = Link(lambda: None, root=root, exchange=exchange, credential='FAKE')
        self.link.active, self.link.status = 'TEST1', 'CONNECTED'
        self.atc = LiveATC.from_config(self.link)
        self.session = Session(lambda: None, link=self.link, atc_service=self.atc)
        self.cdu = self.session.cdu
        self.cdu.fields['flight'] = 'TEST1'
        self.task = asyncio.create_task(self.link.run())

    async def asyncTearDown(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def drain(self):
        self.link.last_request = 0
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)

    def packet(self, station, body, *, min=10, mrn=None, ra='NE'):
        self.link.receive([(station, 'cpdlc', f'/data2/{min}/{mrn if mrn is not None else ""}/{ra}/{body}')])

    async def start(self, station, *, accepted=True):
        self.assertTrue(self.atc.connect(station, 'TEST1'))
        await self.drain()
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.packet(station, 'LOGON ACCEPTED' if accepted else 'LOGON REJECTED', mrn=self.atc.logon_id)
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED' if accepted else 'LOGON REJECTED')

    async def end(self):
        self.assertTrue(self.atc.disconnect())
        await self.drain()
        self.assertEqual(self.atc.state, 'END RELAYED')
        self.assertTrue(self.atc.can_start)

    def text(self):
        return ''.join(cell[0] if cell else ' ' for cell in json.loads(self.session.render())['Data'])

    async def test_manual_entry_requires_confirmation_and_cancels_on_connection_reset(self):
        self.session.select(1)
        for invalid in ('ABC', 'ABCDE', 'DEMO', 'NAT/'):
            self.cdu.scratch = invalid
            self.session.key(1)
            self.assertEqual(self.cdu.atc.station, '')
        self.cdu.scratch = 'KUSA'
        self.session.key(1)
        self.session.key(7)
        self.assertIn('VERIFY ATC LOGON', self.text())
        self.assertIn('TEST1', self.text())
        self.assertEqual(self.calls, [])
        self.session.key(6)
        self.assertEqual(self.calls, [])
        self.session.key(7)
        self.link.clear_connection()
        self.link.active, self.link.status = 'TEST1', 'CONNECTED'
        self.session.key(11)
        self.assertEqual(self.calls, [])
        self.session.key(7)
        self.text()
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.calls[-1][2], 'KUSA')
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.assertNotIn('ACT CTR', self.text())
        self.packet('KUSA', 'LOGON ACCEPTED', mrn=self.atc.logon_id)
        self.assertIn('ACT CTR', self.text())
        self.assertEqual(self.atc.service_availability, 'UNKNOWN')
        self.packet('KUSA', 'CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION', min=11)
        self.assertEqual(self.atc.service_availability, 'UNAVAILABLE')
        self.assertIn('LOGON ACCEPTED', self.text())
        self.assertIn('UNAVAILABLE', self.text())

    async def test_sequential_stations_and_same_station_stale_messages(self):
        await self.start('CZQX', accepted=False)
        await self.start('NATX')
        previous_logon = self.atc.logon_id
        self.packet('NATX', 'TEST UPLINK', min=12, ra='WU')
        msg = self.atc.messages[-1]
        self.assertEqual(msg.status, 'OPEN')
        self.assertEqual(self.atc.service_availability, 'AVAILABLE')
        self.assertFalse(self.atc.respond(msg, 'WILCO'))
        self.assertIn('WILCO', self.atc.response_choices(msg))
        for mode in (0, 2, 1):
            self.session.select(mode)
            self.assertTrue(self.session.msg)
        self.packet('NATX', 'TEST UPLINK', min=12, ra='WU')
        self.packet('NATX', 'CONFLICT', min=12, ra='WU')
        self.assertEqual(self.atc.duplicates, 1)
        self.assertEqual(self.atc.rejected, 1)
        await self.end()
        await self.start('EGGX')
        self.packet('NATX', 'LATE OLD STATION', min=13)
        self.assertEqual(self.link.dispatcher.held[-1]['peer'], 'NATX')
        self.assertIn(msg, self.atc.archive)
        self.assertFalse(msg.unread)
        await self.end()
        self.assertTrue(self.atc.connect('NATX', 'TEST1'))
        await self.drain()
        self.packet('NATX', 'LOGON ACCEPTED', mrn=previous_logon)
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.packet('NATX', 'LOGON ACCEPTED', mrn=self.atc.logon_id)
        self.packet('NATX', 'TEST UPLINK', min=12, ra='WU')
        self.assertIn('TEST UPLINK', self.link.dispatcher.held[-1]['body'])
        self.packet('NATX', 'CORRELATED UPLINK', min=15, mrn=self.atc.logon_id)
        self.assertEqual(self.atc.messages[-1].body, 'CORRELATED UPLINK')
        ids = [decode(body).min for kind, _, _, body in self.calls if kind == 'cpdlc']
        self.assertEqual(ids, list(range(1, len(ids) + 1)))
        self.assertEqual(self.link.active, 'TEST1')

    async def test_uncertain_logoff_reconnect_and_explicit_reconciliation(self):
        await self.start('NATX')
        self.fail_send = True
        self.assertTrue(self.atc.disconnect())
        await self.drain()
        self.assertEqual(self.atc.state, 'UNCERTAIN')
        self.assertFalse(self.atc.disconnect())
        self.assertTrue(self.atc.reset())
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.link.clear_connection()
        self.fail_send = False
        self.assertEqual(self.link.submit('connect', 'TEST1'), '')
        await self.drain()
        self.assertFalse(self.atc.connect('EGGX', 'TEST1'))
        self.assertTrue(self.atc.confirm_peer_closed())
        await self.start('EGGX')
        self.assertEqual(sum(decode(body).body == 'LOGOFF' for kind, _, _, body in self.calls if kind == 'cpdlc'), 1)

    async def test_pacld_and_telex_survive_station_transition(self):
        await self.start('NATX')
        self.assertEqual(self.link.loadsheet.submit(self.link), '')
        await self.drain()
        await self.end()
        await self.start('EGGX')
        self.link.receive([('PACLD', 'telex', 'LOADSHEET TEXT'), ('DISPATCH', 'telex', 'ACARS TEXT')])
        self.assertEqual(self.link.loadsheet.candidate['body'], 'LOADSHEET TEXT')
        self.assertEqual(self.link.visible('TEST1')[-1]['body'], 'ACARS TEXT')
        self.assertTrue(self.link.loadsheet.confirm(self.link.loadsheet.candidate))
        self.assertEqual(self.atc.peer, 'EGGX')

    async def test_station_change_preserves_adopted_ofp_and_accepted_structured_edition(self):
        self.link.active = self.cdu.fields['flight'] = 'PAC42'
        self.session.select(2)
        self.cdu.go('INIT')
        self.session.flight.simbrief.fetch = Mock(return_value=OFP)
        self.session.key(11)
        self.session.key(7)
        await self.session.flight.simbrief.task
        self.session.key(11)
        self.session.key(11)
        adopted = self.session.flight.adopted
        self.assertEqual(adopted.get('destination'), 'KORD')

        self.session.select(1)
        self.cdu.scratch = 'NATX'
        self.session.key(1)
        self.session.key(7)
        self.text()
        self.session.key(11)
        await self.drain()
        self.packet('NATX', 'LOGON ACCEPTED', mrn=self.atc.logon_id)
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')

        self.session.select(2)
        self.cdu.go('PREFLIGHT')
        self.session.key(4)
        self.session.key(7)
        self.session.key(7)
        await self.drain()
        self.incoming = [('PACLD', 'telex', RAW),
                         ('NATX', 'cpdlc', '/data2/12//NE/TEST UPLINK'),
                         ('DISPATCH', 'telex', 'DISPATCH REPLY')]
        self.assertEqual(self.link.submit('poll'), '')
        await self.drain()
        self.assertTrue(self.session.msg)
        message = self.atc.messages[-1]
        self.assertEqual(message.body, 'TEST UPLINK')
        self.assertEqual(self.atc.response_choices(message), ())
        self.assertFalse(self.atc.respond(message, 'WILCO'))
        self.session.key(8)
        self.assertIn('LOADSHEET SUMMARY', self.text())
        for _ in range(self.cdu.pac_pages.pages(self.cdu) - 1):
            self.session.key(29)
            self.text()
        self.session.key(11)
        self.assertIn('ACCEPT>', self.text())
        self.session.key(11)
        accepted = self.link.loadsheet.accepted
        self.assertEqual(accepted.source.raw, RAW)
        self.session.key(5)
        self.session.key(5)
        self.assertIn('OFP CONV', self.text())

        self.session.select(1)
        await self.end()
        self.assertTrue(self.atc.connect('EGGX', 'PAC42'))
        await self.drain()
        self.packet('EGGX', 'LOGON ACCEPTED', mrn=self.atc.logon_id)
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.assertIn(message, self.atc.archive)
        self.assertIs(self.session.flight.adopted, adopted)
        self.assertFalse(self.session.flight.stale)
        self.assertIs(self.link.loadsheet.accepted, accepted)
        self.assertEqual(self.link.active, 'PAC42')

        self.session.select(2)
        self.cdu.go('TELEX')
        self.cdu.recipients['TELEX'] = 'DISPATCH'
        self.cdu.drafts['TELEX'][0] = 'TEST DISPATCH'
        self.session.key(11)
        self.text()
        self.session.key(11)
        await self.drain()
        self.assertIn(('telex', 'PAC42', 'PACLD', 'REQ LS'), self.calls)
        self.assertIn(('telex', 'PAC42', 'DISPATCH', 'TEST DISPATCH'), self.calls)
        self.assertTrue(any(row['body'] == 'DISPATCH REPLY' for row in self.link.visible('PAC42')))

    async def test_id_limit_reserves_logoff_and_does_not_reuse_ids(self):
        self.atc.next_min = MAX_MESSAGE_ID - 1
        await self.start('NATX')
        await self.end()
        self.assertFalse(self.atc.connect('EGGX', 'TEST1'))
        self.assertEqual(self.atc.peer, 'NATX')
        self.assertEqual(self.atc.state, 'END RELAYED')
        self.assertEqual([decode(call[3]).min for call in self.calls], [MAX_MESSAGE_ID - 1, MAX_MESSAGE_ID])
