"""Exercise live selection through both CDU presentations with offline exchanges."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from opencmu.core.session import Session
from opencmu.pages.comms_config import COMMS_CONFIG
from opencmu.profiles.boeing import PEGASUS
from opencmu.profiles.boeing_747 import BOEING_747
from opencmu.services.beyondatc import BeyondATCClient
from opencmu.services.communications import Providers
from opencmu.services.hoppie import Link
from tools.build_page_atlas import text_rows


class CommsConfigTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = self.root / 'config.json'
        self.batc_calls = []
        self.hoppie_calls = []

    def save(self, atc='hoppie', **options):
        self.settings.write_text(json.dumps({'mode': 'live', 'extra': 'keep',
                                             'communications': {'atc': atc, 'extra': 23, **options}}))

    def hoppie(self, key, flight, kind, peer, body):
        self.hoppie_calls.append((flight, kind, body))
        return []

    def batc(self, path, query):
        self.batc_calls.append((path, query))
        if query.get('type') == 'ping' and query.get('packet'):
            return 200, 'ok {' + query['packet'] + '}'
        return 200, 'ok'

    def make_session(self, profile=PEGASUS, *, live=True):
        options = Providers.load(json.loads(self.settings.read_text())) if live else None
        link = Link(lambda: None, root=self.root, exchange=self.hoppie, credential='FIXTURE')
        link.mode = 'live' if live else 'demo'
        return Session(lambda: None, link=link, communications=options, presentation=profile,
                       beyondatc_client=BeyondATCClient(self.batc))

    @staticmethod
    async def drain(link):
        async with asyncio.timeout(2):
            while link.busy:
                await asyncio.sleep(.001)

    @staticmethod
    def open_config(session):
        session.config()
        session.key(12)

    @staticmethod
    def rows(session):
        return text_rows(json.loads(session.render())['Data'])

    async def stop(self, session, task):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await session.close()

    async def test_747_uses_flt_init_and_hot_starts_batc_without_reconnecting_aoc(self):
        self.save()
        session = self.make_session(BOEING_747)
        task = asyncio.create_task(session.run_links())
        self.addAsyncCleanup(self.stop, session, task)
        session.cdu.set_field('flight', 'LAB742')
        self.assertEqual(session.link.submit('connect', 'LAB742'), '')
        await self.drain(session.link)
        epoch, poll = session.link.connection_epoch, session.link.next_poll

        session.config()
        session.key(2)
        session.key(4)
        self.assertIn('COMMS CONFIG', self.rows(session)[10])
        session.key(5)
        self.assertEqual(session.cdu.screen, COMMS_CONFIG)
        session.key(1)
        self.assertEqual(session.communications.atc, 'hoppie')
        self.assertIn('APPLY>', self.rows(session)[10])
        session.key(11)
        self.assertEqual(session.communications.atc, 'beyondatc')
        self.assertEqual(session.link.active, 'LAB742')
        self.assertIs(session.link.connection_epoch, epoch)
        self.assertEqual(session.link.next_poll, poll)
        self.assertIsNone(session.link.cpdlc_handler)
        self.assertEqual(session.link.history, [])
        self.assertEqual(self.batc_calls, [])
        self.assertEqual(self.hoppie_calls, [('LAB742', 'ping', '')])

        session.key(6)
        self.assertEqual(session.cdu.screen, 'INIT')
        session.select(1)
        self.assertIn('BEYONDATC', self.rows(session)[9])
        clock = iter(range(100, 10000, 5))
        session.batc_link.loop_time = lambda: next(clock)
        session.key(5)
        await self.drain(session.batc_link)
        self.assertEqual([query['type'] for _, query in self.batc_calls], ['ping', 'poll'])
        self.open_config(session)
        session.key(1)
        self.assertEqual(session.cdu.notice, 'DISCONNECT ATC FIRST')

        session.key(7)
        self.assertIn('APPLY>', self.rows(session)[10])
        self.assertTrue(session.cdu.atc.service.connect('XQAA', 'LAB742'))
        await self.drain(session.batc_link)
        self.assertEqual(session.cdu.atc.service.state, 'LOGON RELAYED')
        before = self.settings.read_bytes()
        session.key(11)
        self.assertEqual(session.cdu.notice, 'END ATC SESSION FIRST')
        self.open_config(session)
        for key in (1, 2, 7):
            session.key(key)
            self.assertEqual(session.cdu.notice, 'END ATC SESSION FIRST')
        session.key(11)
        self.assertEqual(self.settings.read_bytes(), before)

    async def test_pegasus_can_switch_weather_and_atc_with_hoppie_aoc_connected(self):
        self.save('beyondatc', weather={'datis': 'legacy', 'future': 'keep'})
        session = self.make_session()
        session.link.active, session.link.status = 'LAB742', 'LINK READY'
        epoch = session.link.connection_epoch
        self.open_config(session)
        self.assertEqual(session.cdu.screen, COMMS_CONFIG)
        session.key(2)
        self.assertEqual(session.cdu.notice, 'DISCONNECT AOC FIRST')
        session.link.weather_pending = True
        session.key(8)
        self.assertEqual(session.cdu.notice, 'WEATHER BUSY')
        session.link.weather_pending = False
        session.key(8)
        session.key(11)
        self.assertEqual(session.cdu.weather_source('atis'), 'beyondatc')
        self.assertEqual(session.cdu.weather_source('metar'), 'legacy')
        for _ in range(4):
            session.key(1)
        session.key(11)
        self.assertEqual(session.communications.atc, 'hoppie')
        self.assertIs(session.link.connection_epoch, epoch)
        self.assertIs(session.link.cpdlc_handler, session.cdu.atc.service)
        self.assertEqual(session.link.active, 'LAB742')
        config = json.loads(self.settings.read_text())
        self.assertEqual(config['communications']['weather'], {'datis': 'beyondatc', 'future': 'keep'})
        self.assertEqual(config['communications']['extra'], 23)
        self.assertEqual(config['extra'], 'keep')
        session.select(1)
        self.assertIn('HOPPIE', self.rows(session)[9])

    async def test_preserves_staged_choices_on_external_config_edit(self):
        self.save()
        session = self.make_session(live=False)
        self.open_config(session)
        session.key(1)
        self.settings.write_text(json.dumps({'mode': 'demo', 'outside': True}))
        session.key(11)
        self.assertEqual(session.cdu.notice, 'REOPEN CONFIG TO UPDATE')
        self.assertTrue(json.loads(self.settings.read_text())['outside'])
        self.assertIsNone(session.batc_link)
        self.assertEqual(self.hoppie_calls + self.batc_calls, [])

    async def test_aoc_enables_polling_on_an_existing_weather_only_link(self):
        self.save('local', aoc='off')
        session = self.make_session()
        task = asyncio.create_task(session.run_links())
        self.addAsyncCleanup(self.stop, session, task)
        self.assertEqual(session.link.submit('connect', 'LAB742'), '')
        await self.drain(session.link)
        self.assertIsNone(session.link.next_poll)
        epoch = session.link.connection_epoch
        self.open_config(session)
        session.key(2)
        session.key(11)
        self.assertTrue(session.link.company_enabled)
        self.assertIsNotNone(session.link.next_poll)
        self.assertIs(session.link.connection_epoch, epoch)
        self.assertEqual(self.hoppie_calls, [('LAB742', 'ping', '')])
        self.assertEqual(session.link.submit('disconnect'), '')
        session.key(2)
        session.key(11)
        self.assertFalse(session.link.company_enabled)
        self.assertIsNone(session.link.next_poll)
