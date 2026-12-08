"""Offline Hoppie-envelope regressions for the actual response-validation stack."""
from dataclasses import replace
from pathlib import Path
import asyncio
import json
import tempfile
import time
import unittest

from opencmu.core.session import Session
from opencmu.services.cpdlc_lab import ResponseValidationPeer
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from tests.test_pagani_loadsheet import RAW
from tests.test_simbrief import OFP


FIRST, SECOND = 'OCMUT1', 'OCMUT2'
CONFIG = {'profile': 'response-validation', 'peers': [FIRST, SECOND], 'peer_consent': True}


class ResponseValidationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        path = tempfile.TemporaryDirectory()
        self.addCleanup(path.cleanup)
        root = Path(path.name)
        (root / 'config.json').write_text(json.dumps({
            'mode': 'live', 'experimental_atc': CONFIG, 'simbrief': {'pilot_id': '42'},
            'airline': {'preset': 'pagani-air-cargo'},
        }))
        self.peer = ResponseValidationPeer(FIRST, SECOND)
        self.link = Link(lambda: None, root=root, exchange=self.peer.exchange, credential='FAKE')
        self.link.active, self.link.status = 'PAC42', 'LINK READY'
        self.atc = LiveATC.validation_fixture(self.link, CONFIG)
        self.session = Session(lambda: None, link=self.link, atc_service=self.atc)
        self.cdu = self.session.cdu
        self.cdu.fields['flight'] = self.link.active
        self.task = asyncio.create_task(self.link.run())
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def drain(self):
        self.link.last_request = 0
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)

    async def poll(self):
        self.assertEqual(self.link.submit('poll'), '')
        await self.drain()

    async def logon(self, station=FIRST, accepted=True):
        self.assertTrue(self.atc.connect(station, self.link.active))
        await self.drain()
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.peer.uplink(station, 'NE', 'LOGON ACCEPTED' if accepted else 'LOGON REJECTED')
        await self.poll()
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED' if accepted else 'LOGON REJECTED')

    async def close(self):
        self.assertTrue(self.atc.disconnect())
        await self.drain()
        self.assertEqual(self.atc.state, 'END RELAYED')
        logoff = self.peer.outgoing[-1][2]
        self.assertEqual((logoff.mrn, logoff.ra, logoff.body), (None, 'N', 'LOGOFF'))
        self.assertFalse(self.atc.connect(SECOND, self.link.active))
        self.assertTrue(self.atc.confirm_peer_closed())

    def text(self):
        return ''.join(cell[0] if cell else ' ' for cell in json.loads(self.session.render())['Data'])

    def test_configuration_is_explicit_and_excludes_public_stations(self):
        for values in ({'peer_consent': 'true'}, {'peer_consent': False}, {'peers': []},
                       {'peers': [FIRST, 'KUSA']}, {'peers': ['NATX']}, {'peer': FIRST}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                LiveATC.validation_fixture(self.link, CONFIG | values)
        self.assertFalse(self.atc.valid_station('OCMUT3'))
        self.assertFalse(self.atc.connect('KUSA', self.link.active))
        self.assertEqual(self.peer.outgoing, [])

    async def test_rejection_unavailability_unknown_attributes_and_stale_references(self):
        await self.logon(accepted=False)
        await self.logon(SECOND)
        self.assertEqual(self.atc.service_availability, 'UNKNOWN')
        old = self.peer.uplink(SECOND, 'Y', 'SIM UNKNOWN ATTRIBUTE')
        self.peer.queue(SECOND, replace(old, min=0))
        self.peer.queue(SECOND, replace(old, min=400, mrn=None))
        await self.poll()
        self.assertEqual(self.atc.messages[-1].status, 'UNSUPPORTED')
        self.assertEqual(self.atc.rejected, 2)
        self.assertFalse(self.atc.responses_enabled)
        self.peer.uplink(SECOND, 'WU', 'END SERVICE')
        await self.poll()
        pending = self.atc.pending[0]
        self.atc.mark_read(pending)
        self.assertEqual(pending.status, 'REVIEWED')
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.peer.uplink(SECOND, 'NE', 'CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION')
        await self.poll()
        self.assertEqual(pending.status, 'STALE')
        self.assertEqual(self.atc.service_availability, 'UNAVAILABLE')
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.assertFalse(self.atc.respond(pending, 'WILCO'))

    async def test_all_response_types_and_independent_dialogues(self):
        await self.logon()
        # Identical body deliberately supplies no hint about permitted responses.
        cases = [('WU', 'WILCO'), ('WU', 'UNABLE'), ('R', 'ROGER'), ('AN', 'AFFIRM'), ('AN', 'NEGATIVE')]
        packets = [self.peer.uplink(FIRST, attribute, 'SIM MESSAGE') for attribute, _ in cases]
        await self.poll()
        messages = self.atc.pending[:]
        self.assertEqual(len(messages), len(cases))
        self.assertFalse(self.atc.respond(messages[0], 'WILCO'))
        for message in messages:
            self.atc.mark_read(message)
        self.assertFalse(self.atc.respond(messages[0], 'ROGER'))
        self.assertTrue(self.atc.respond(messages[0], 'STANDBY'))
        self.assertEqual(messages[0].status, 'QUEUED')
        await self.drain()
        self.assertEqual(messages[0].status, 'STANDBY')
        self.assertEqual(len(self.atc.pending), len(cases))
        self.assertFalse(self.atc.respond(messages[0], 'STANDBY'))
        for packet, message, (_, response) in zip(packets, messages, cases):
            self.assertTrue(self.atc.respond(message, response))
            await self.drain()
            self.assertEqual(message.status, 'RELAYED')
            sent = self.peer.outgoing[-1][2]
            wire_text = 'AFFIRMATIVE' if response == 'AFFIRM' else response
            self.assertEqual((sent.ra, sent.mrn, sent.body), ('N', packet.min, wire_text))
            self.assertFalse(self.atc.respond(message, response))
        await self.close()
        self.assertTrue(all(message.status == 'CLOSED' for message in messages))
        await self.logon(SECOND)
        self.assertIn(messages[0], self.atc.archive)
        self.assertFalse(self.atc.respond(messages[0], 'WILCO'))
        await self.close()
        await self.logon(FIRST)
        self.peer.queue(FIRST, packets[0])
        await self.poll()
        self.assertEqual(self.atc.pending, [])

    async def test_affirm_button_previews_and_sends_affirmative(self):
        await self.logon()
        packet = self.peer.uplink(FIRST, 'AN', 'SIM YES OR NO CHECK')
        await self.poll()
        self.session.select(1)
        page = self.cdu.atc
        page.open(self.atc.pending[0])
        self.assertIn('<NEGATIVE        AFFIRM>', self.text())
        self.session.key(11)
        self.assertIn('AFFIRMATIVE', self.text())
        self.assertTrue(self.atc.pending)
        self.session.key(11)
        await self.drain()
        reply = self.peer.outgoing[-1][2]
        self.assertEqual((reply.mrn, reply.ra, reply.body), (packet.min, 'N', 'AFFIRMATIVE'))

    async def test_snapshot_conflict_and_confirmation_invalidated_by_reset(self):
        await self.logon()
        first = self.peer.uplink(FIRST, 'WU', 'FIRST DIALOGUE')
        await self.poll()
        self.session.select(1)
        page = self.cdu.atc
        page.go('LOG')
        self.text()
        self.peer.uplink(FIRST, 'R', 'SECOND DIALOGUE')
        await self.poll()
        self.session.key(7)
        self.assertEqual(page.selected.body, first.body)
        self.assertIn('<UNABLE           WILCO>', self.text())
        self.session.key(11)
        self.assertIn('UPLINK MIN', self.text())
        self.peer.queue(FIRST, first)
        self.peer.queue(FIRST, replace(first, body='CONFLICT'))
        await self.poll()
        self.assertEqual(self.atc.duplicates, 1)
        self.assertEqual(page.selected.status, 'CONFLICT')
        self.assertNotIn('SEND>', self.text())
        self.session.key(11)
        self.assertEqual(len(self.peer.outgoing), 1)
        page.open(self.atc.pending[0])
        self.text()
        self.session.key(11)
        self.assertIn('SEND>', self.text())
        self.peer.lose_next_poll = True
        await self.poll()
        self.assertEqual(self.link.status, 'LINK DEGRADED')
        await self.poll()
        self.assertEqual(self.link.status, 'CONNECTED')
        self.session.key(11)
        self.assertEqual(len(self.peer.outgoing), 1)
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertFalse(self.atc.can_respond_to(page.selected))

    async def test_guard_cancels_stale_queued_response_and_uncertain_is_never_retried(self):
        await self.logon()
        self.peer.uplink(FIRST, 'WU', 'CANCEL BEFORE TRANSMISSION')
        await self.poll()
        msg = self.atc.pending[0]
        self.atc.mark_read(msg)
        self.assertTrue(self.atc.respond(msg, 'WILCO'))
        self.link.clear_connection()
        await self.drain()
        self.assertEqual(self.atc.messages[-1].status, 'NOT SENT')
        self.assertEqual(len(self.peer.outgoing), 1)
        self.assertEqual(self.link.submit('connect', 'PAC42'), '')
        await self.drain()
        self.assertTrue(self.atc.confirm_peer_closed())
        await self.logon(SECOND)
        self.peer.uplink(SECOND, 'WU', 'WITHHOLD RELAY ACK')
        await self.poll()
        msg = self.atc.pending[0]
        self.atc.mark_read(msg)
        self.peer.lose_next_response_ack = True
        self.assertTrue(self.atc.respond(msg, 'STANDBY'))
        await self.drain()
        self.assertEqual(msg.status, 'UNCERTAIN')
        self.assertEqual(self.atc.state, 'UNCERTAIN')
        self.assertFalse(self.atc.respond(msg, 'WILCO'))
        self.assertFalse(self.atc.disconnect())
        self.assertEqual(sum(packet.body == 'STANDBY' for _, _, packet in self.peer.outgoing), 1)
        self.assertTrue(self.atc.confirm_peer_closed())

    async def test_conflict_during_transport_pacing_cancels_before_exchange(self):
        await self.logon()
        packet = self.peer.uplink(FIRST, 'WU', 'PACED RESPONSE')
        await self.poll()
        msg = self.atc.pending[0]
        self.atc.mark_read(msg)
        self.link.last_request = time.monotonic() - 2.95
        self.assertTrue(self.atc.respond(msg, 'STANDBY'))
        await asyncio.sleep(.01)
        changed = replace(packet, body='CHANGED WHILE QUEUED')
        self.assertFalse(self.atc.receive('PAC42', FIRST, f'/data2/{changed.min}/{changed.mrn}/WU/{changed.body}'))
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)
        self.assertEqual(msg.status, 'CONFLICT')
        self.assertEqual(self.atc.messages[-1].status, 'NOT SENT')
        self.assertEqual(len(self.peer.outgoing), 1)

    async def test_aoc_adoption_loadsheet_acars_and_response_share_link(self):
        self.session.select(2)
        self.cdu.go('INIT')
        simbrief = self.session.flight.simbrief
        simbrief.fetch = lambda _: OFP
        self.session.key(11)
        self.session.key(7)
        await simbrief.task
        self.session.key(11)
        self.session.key(11)
        adopted = self.session.flight.adopted
        self.assertEqual(adopted.get('destination'), 'KORD')
        await self.logon()
        self.assertEqual(self.link.loadsheet.submit(self.link), '')
        await self.drain()
        self.peer.incoming += [('PACLD', 'telex', RAW), ('DISPATCH', 'telex', 'SIM DISPATCH')]
        packet = self.peer.uplink(FIRST, 'R', 'SIM RESPONSE CHECK')
        await self.poll()
        self.assertTrue(self.session.msg)
        self.cdu.go('LOADSHEET')
        self.session.key(8)
        self.text()
        for _ in range(self.cdu.pac_pages.pages(self.cdu) - 1):
            self.session.key(29)
            self.text()
        self.session.key(11)
        self.assertIn('ACCEPT>', self.text())
        self.session.key(11)
        accepted = self.link.loadsheet.accepted
        self.assertEqual(accepted.source.raw, RAW)
        self.session.select(1)
        self.assertIn('ATC LOG', self.text())
        self.session.key(7)
        self.assertIn('ROGER', self.text())
        self.session.key(11)
        self.assertIn('SEND>', self.text())
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.peer.outgoing[-1][2].mrn, packet.min)
        await self.close()
        await self.logon(SECOND)
        self.assertIs(self.session.flight.adopted, adopted)
        self.assertIs(self.link.loadsheet.accepted, accepted)
        self.assertTrue(any(record['body'] == 'SIM DISPATCH' for record in self.link.visible('PAC42')))
        self.assertEqual(self.link.submit('telex', 'DISPATCH', 'SIM TELEX'), '')
        await self.drain()
        self.assertIn(('PAC42', 'DISPATCH', 'SIM TELEX'), self.peer.outgoing)
