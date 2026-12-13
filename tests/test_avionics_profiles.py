import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from opencmu.core.session import Session
from opencmu.profiles.boeing import PEGASUS
from opencmu.profiles.registry import BOEING_747, resolve_profile
from opencmu.services.cpdlc_codec import decode
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from tools.build_page_atlas import build_pages, no_exchange, text_rows


class ProfileSettingsTests(unittest.TestCase):
    def test_default_and_compatible_components(self):
        self.assertIs(resolve_profile({}).profile, PEGASUS)
        for profile in (PEGASUS, BOEING_747):
            config = {'profile': profile.identifier, 'atc_layout': profile.atc.identifier,
                      'aoc_layout': profile.aoc.identifier}
            self.assertIs(resolve_profile({'cdu': config}).profile, profile)
        for request in ({'profile': '737'}, {'profile': []}, {'profile': BOEING_747.identifier,
                                                             'aoc_layout': PEGASUS.aoc.identifier}, []):
            selection = resolve_profile({'cdu': request})
            self.assertIs(selection.profile, PEGASUS)
            self.assertTrue(selection.issue)

    def test_physical_selector_stages_saves_and_preserves_running_session(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'config.json'
            data = {'airline': {'preset': 'pagani-air-cargo'}, 'telemetry': {'enabled': False}}
            path.write_text(json.dumps(data))
            session = Session(lambda: None, root=root, exchange=no_exchange, native_adapter='FLIGHTFACTOR')
            original = session.link, session.lifecycle, session.telemetry
            session.config()
            session.key(3)
            session.key(7)
            session.key(6)
            self.assertEqual(json.loads(path.read_text()), data)
            session.key(3)
            session.key(7)
            session.key(11)
            self.assertEqual(json.loads(path.read_text()), {**data, 'cdu': {'profile': BOEING_747.identifier}})
            self.assertIs(session.presentation, PEGASUS)
            self.assertEqual((session.link, session.lifecycle, session.telemetry), original)
            self.assertIn('RESTART TO APPLY', ''.join(text_rows(json.loads(session.render())['Data'])))
            restart = Session(lambda: None, root=root, exchange=no_exchange)
            self.assertIs(restart.presentation, BOEING_747)
            self.assertEqual(restart.cdu.airline, session.cdu.airline)
            self.assertNotEqual(restart.cdu.native_adapter, session.cdu.native_adapter)

    def test_invalid_saved_profile_is_preserved_and_concurrent_save_is_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'config.json'
            invalid = {'cdu': {'profile': 'collins-pending', 'custom': 42}}
            path.write_text(json.dumps(invalid))
            session = Session(lambda: None, root=root, exchange=no_exchange)
            session.config()
            session.key(3)
            self.assertEqual(json.loads(path.read_text()), invalid)
            session.key(7)
            changed = {**invalid, 'weather': {'provider': 'AUTO'}}
            path.write_text(json.dumps(changed))
            session.key(11)
            self.assertEqual(session.cdu.notice, 'REOPEN CONFIG TO UPDATE')
            self.assertEqual(json.loads(path.read_text()), changed)

    def test_747_menus_and_atlas_are_auditable_without_network(self):
        with TemporaryDirectory() as directory:
            app = Session(lambda: None, root=directory, exchange=no_exchange, presentation=BOEING_747)
            app.menu()
            app.key(2)
            self.assertIn('FMC COMM', ''.join(text_rows(json.loads(app.render())['Data'])))
            app.key(2)
            self.assertEqual(app.cdu.notice, 'FUNCTION NOT AVAILABLE')
            app.key(10)
            self.assertEqual(app.cdu.screen, 'OPS')
            app.key(6)
            app.key(29)
            rows = text_rows(json.loads(app.render())['Data'])
            self.assertIn('2/2', rows[0])
            self.assertIn('WIND REQUEST', rows[4])
            app.key(1)
            self.assertEqual(app.cdu.notice, 'FUNCTION NOT AVAILABLE')
            self.assertEqual(app.cdu.page, 1)
            app.key(10)
            self.assertEqual(app.cdu.screen, 'STATUS')
            app.key(6)
            self.assertEqual(app.cdu.page, 1)
            app.key(28)
            self.assertEqual(app.cdu.page, 0)
            app.select(1)
            app.cdu.atc.go('INDEX')
            app.key(1)
            self.assertEqual(app.cdu.atc.screen, 'INDEX')
            app.key(4)
            app.key(12)
            self.assertEqual(app.cdu.atc.log_scope, 'ARCHIVE')
            app.key(12)
            self.assertEqual(app.cdu.atc.log_scope, 'CURRENT')
        pages = build_pages(BOEING_747)
        self.assertTrue(all(not page.audit and len(page.cells) == 336 for page in pages))
        self.assertTrue(all(page.profile == BOEING_747.identifier for page in pages))

    def test_747_home_status_tracks_link_at_6r_on_both_pages(self):
        with TemporaryDirectory() as directory:
            app = Session(lambda: None, root=directory, exchange=no_exchange, presentation=BOEING_747)
            app.select(2)
            for status in ('STANDBY', 'LINK READY'):
                app.cdu.link.status = status
                rows = text_rows(json.loads(app.render())['Data'])
                self.assertIn('OFFLINE FIXTURE', rows[9])
                self.assertTrue(rows[11].endswith('DATA LINK'))
                self.assertEqual(rows[12].strip(), status)
                app.key(29)

    def test_747_live_index_has_reference_positions_and_inert_unavailable_keys(self):
        with TemporaryDirectory() as directory:
            link = Link(lambda: None, root=directory, exchange=no_exchange, credential='MOCK')
            link.mode = 'live'
            service = LiveATC(link)
            app = Session(lambda: None, link=link, atc_service=service, presentation=BOEING_747)
            app.select(1)
            app.cdu.atc.go('INDEX')
            rows = text_rows(json.loads(app.render())['Data'])
            self.assertIn('EMERG INOP', rows[2])
            self.assertTrue(rows[2].endswith('POS RPT INOP'))
            self.assertTrue(rows[4].endswith('EXPECT INOP'))
            self.assertEqual(rows[6].strip(), 'REPORT INOP')
            self.assertTrue(rows[8].endswith('CLRNC INOP'))
            self.assertIn('LOGON/STATUS', rows[10])
            self.assertTrue(rows[10].endswith('VOICE INOP'))
            self.assertEqual(rows[12].strip(), 'PRINT LOG INOP')
            for code in (1, 3, 6, 7, 8, 9, 10, 11, 12):
                app.key(code)
                self.assertEqual(app.cdu.atc.screen, 'INDEX')
                self.assertFalse(link.busy)
            app.key(5)
            self.assertEqual(app.cdu.atc.screen, 'LOGON')


class ProtocolParityTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, root, profile):
        packets = []

        def exchange(code, callsign, kind, station, wire):
            self.assertEqual((code, callsign, kind, station), ('MOCK', 'SIM42', 'cpdlc', 'ENO6'))
            packets.append(decode(wire))
            return []

        link = Link(lambda: None, root=root, exchange=exchange, credential='MOCK')
        link.mode, link.active, link.status = 'live', 'SIM42', 'LINK READY'
        service = LiveATC(link)
        session = Session(lambda: None, link=link, presentation=profile, atc_service=service,
                          external_weather=False)
        session.cdu.fields['flight'] = 'SIM42'
        session.select(1)
        worker = asyncio.create_task(link.run())

        async def wait_packet():
            async with asyncio.timeout(1):
                while link.busy:
                    await asyncio.sleep(.001)

        try:
            self.assertTrue(service.connect('ENO6', 'SIM42'))
            await wait_packet()
            self.assertTrue(service.receive('SIM42', 'ENO6', '/data2/10/1/NE/LOGON ACCEPTED'))
            link.last_request = 0
            session.cdu.atc.go('INDEX')
            session.key(2)
            session.key(3)
            session.key(11)
            self.assertEqual(len(packets), 1)
            session.key(6)
            session.cdu.scratch = '41000'
            session.key(1)
            self.assertEqual(session.cdu.atc.request_entry, 'FL410')
            session.key(11)
            session.render()
            session.key(11)
            await wait_packet()
            wire = '/data2/20/2/WU/CLIMB TO FL410'
            self.assertFalse(service.receive('SIM42', 'EDGN', wire))
            self.assertTrue(service.receive('SIM42', 'ENO6', wire))
            self.assertTrue(service.receive('SIM42', 'ENO6', wire))
            self.assertEqual(service.duplicates, 1)
            self.assertEqual(len(service.pending), 1)
            return packets, session
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    async def test_equivalent_packets_correlation_and_independent_terminal_state(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first, pegasus = await self.exercise(root/'pegasus', PEGASUS)
            second, fans = await self.exercise(root/'fans', BOEING_747)
            self.assertEqual(first, second)
            self.assertEqual((first[-1].body, first[-1].ra, first[-1].mrn), ('REQUEST FL410', 'Y', None))
            pegasus.cdu.scratch = 'ONE'
            self.assertNotEqual(pegasus.cdu.scratch, fans.cdu.scratch)
            self.assertIsNot(pegasus.cdu.atc, fans.cdu.atc)
