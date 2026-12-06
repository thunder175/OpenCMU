import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from opencmu.core.session import Session
from opencmu.services.hoppie import Link


class AirlineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'config.json').write_text(json.dumps({
            'mode': 'live',
            'airline': {'preset': 'pagani-air-cargo', 'dispatch': 'PACDSP',
                        'operations': 'PACOPS', 'maintenance': 'PACMX'},
        }))
        self.commands = []
        self.incoming = []
        self.failed = False

        def exchange(code, owner, kind, peer, packet):
            assert code == 'FAKE'
            self.commands.append((owner, kind, peer, packet))
            if self.failed:
                raise TimeoutError()
            return self.incoming if kind == 'poll' else []

        self.link = Link(lambda: None, root=self.root, exchange=exchange, credential='FAKE')
        self.link.active, self.link.status = 'PAC42', 'CONNECTED'
        self.session = Session(lambda: None, link=self.link)
        self.cdu = self.session.cdu
        self.cdu.select(2)
        self.cdu.fields['flight'] = 'PAC42'
        self.cdu.go('PREFLIGHT')
        self.cdu.key(4)
        self.task = asyncio.create_task(self.link.run())
        self.addAsyncCleanup(self.stop_link)

    async def stop_link(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def wait(self):
        self.link.last_request = 0
        async with asyncio.timeout(1):
            while self.link.busy: await asyncio.sleep(.005)

    async def test_request_review_and_raw_persistence(self):
        self.assertEqual(self.cdu.screen, 'LOADSHEET')
        self.assertEqual(self.cdu.recipients, {'OPS COMMS': 'PACOPS', 'MX COMMS': 'PACMX',
                                             'DISPATCH': 'PACDSP', 'TELEX': ''})
        self.cdu.key(7)
        self.assertEqual(self.commands, [])
        self.cdu.key(7)
        await self.wait()
        self.assertEqual(self.commands, [('PAC42', 'telex', 'PACLD', 'REQ LS')])
        self.assertEqual(self.link.loadsheet.status, 'REQUESTED')
        self.cdu.key(7)
        self.assertEqual(len(self.commands), 1)
        self.incoming = [('OTHER', 'telex', 'unrelated'), ('PACLD', 'telex', 'raw\ntext @ as received')]
        self.assertEqual(self.link.submit('poll'), '')
        await self.wait()
        self.assertEqual(self.link.loadsheet.status, 'REPLY RECEIVED')
        self.cdu.key(8)
        self.assertEqual(self.cdu.screen, 'LOADSHEET REVIEW')
        self.assertEqual(self.cdu.loadsheet_review['body'], self.incoming[-1][2])
        self.cdu.key(11)
        self.assertEqual(self.link.loadsheet.status, 'RECEIVED')
        history = json.loads((self.root / 'history.json').read_text())
        self.assertEqual(history[-1]['body'], self.incoming[-1][2])
        self.assertEqual(history[-2]['body'], 'unrelated')

    async def test_failure_and_replaced_candidate_remain_unconfirmed(self):
        self.failed = True
        self.cdu.key(7)
        self.cdu.key(7)
        await self.wait()
        self.assertEqual(self.link.loadsheet.status, 'FAILED')
        self.failed = False
        self.cdu.key(7)
        self.cdu.key(7)
        await self.wait()
        self.link.receive([('PACLD', 'TELEX', 'first')])
        self.cdu.key(8)
        self.link.receive([('PACLD', 'TELEX', 'later')])
        self.cdu.key(11)
        self.assertEqual(self.link.loadsheet.status, 'REPLY RECEIVED')
        self.link.clear_connection()
        self.assertEqual(self.link.loadsheet.status, 'FAILED')
        self.assertEqual([call[3] for call in self.commands], ['REQ LS', 'REQ LS'])

    async def test_confirmed_loadsheet_is_historical_after_reconnect(self):
        self.cdu.key(7)
        self.cdu.key(7)
        await self.wait()
        self.link.receive([('PACLD', 'TELEX', 'old loadsheet')])
        self.cdu.key(8)
        self.cdu.key(11)
        self.assertEqual(self.link.loadsheet.status, 'RECEIVED')
        self.assertEqual(self.link.submit('disconnect'), '')
        self.assertIsNone(self.link.loadsheet.received)
        self.assertEqual(self.link.submit('connect', 'PAC43'), '')
        await self.wait()
        self.assertEqual(self.link.loadsheet.status, 'IDLE')
        self.assertEqual(self.cdu.loadsheet_pages(), [['REVIEW FROM ACARS INBOX']])
        self.assertEqual(self.link.visible('PAC43'), [])
        self.assertEqual(self.link.visible('PAC42')[-1]['body'], 'old loadsheet')

    async def test_custom_request_full_preview_and_connection_change_cancels_confirm(self):
        from dataclasses import replace
        profile = self.link.loadsheet.profile
        packet = 'CUSTOM REQUEST FOR FREIGHT WITH A LONG QUALIFIER'
        self.link.loadsheet.profile = replace(profile, load_control='EXAMPLE', loadsheet_request=packet)
        self.cdu.key(7)
        self.assertEqual(self.cdu.screen, 'LOADSHEET SEND')
        cells = json.loads(self.cdu.render())['Data']
        chars = ''.join(cell[0] if cell else ' ' for cell in cells)
        self.assertIn('EXAMPLE', chars)
        self.assertEqual(chars[4*24:7*24].rstrip(), packet)
        self.assertEqual(self.commands, [])
        self.link.clear_connection()
        self.cdu.key(7)
        self.assertEqual(self.cdu.notice, 'REVIEW REQUEST AGAIN')
        self.assertEqual(self.commands, [])

    async def test_airport_edit_retires_pending_loadsheet_for_same_callsign(self):
        self.cdu.key(7)
        self.cdu.key(7)
        await self.wait()
        self.link.receive([('PACLD', 'TELEX', 'prior airport load')])
        self.cdu.go('INIT')
        self.cdu.scratch = 'KSFO'
        self.cdu.key(2)
        self.assertEqual(self.link.active, 'PAC42')
        self.assertEqual(self.link.loadsheet.status, 'IDLE')
        self.assertIsNone(self.link.loadsheet.candidate)
        self.assertEqual(self.link.visible('PAC42')[-1]['body'], 'prior airport load')
