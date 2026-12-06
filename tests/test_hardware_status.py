"""Offline tests of the captain-only hardware status transport."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from opencmu.core.session import Session
from tests.test_core import Fake

stub = ModuleType('opencmu.aircraft.flightfactor')
stub.ff = SimpleNamespace()
with patch.dict(sys.modules, {'opencmu.aircraft.flightfactor': stub}):
    from opencmu.interfaces import hardware_status as hw


class StatusTests(unittest.TestCase):
    def test_session_msg_and_mode_independence(self):
        s = Session(lambda: None, link=Fake())
        s.link.history.clear()
        state = SimpleNamespace(session=s, bridge_ready=True, display_ready=True, display_reset=None, native='frame')
        self.assertEqual(hw.status_value(state, 99), 198)
        s.cdu.fields['flight'] = 'TEST'
        s.link.history.append(dict(owner='TEST', mode=s.link.mode, direction='RX', unread=True))
        self.assertTrue(s.msg)
        for mode in (0, 1, 2):
            s.select(mode)
            self.assertEqual(hw.status_value(state, 99), 199)
        s.link.history.clear()
        self.assertEqual(hw.status_value(state, 99), 198)
        service = s.cdu.atc.service
        self.assertTrue(service.connect('DEMO', 'TEST'))
        self.assertEqual(hw.status_value(state, 99), 199)
        service.mark_read(service.messages[0])
        self.assertEqual(hw.status_value(state, 99), 198)
        for attr in ('bridge_ready', 'display_ready', 'native'):
            old = getattr(state, attr)
            setattr(state, attr, False)
            self.assertEqual(hw.status_value(state, 100), 0)
            setattr(state, attr, old)

    def test_only_msg_source_changed(self):
        root = Path(__file__).resolve().parents[1]
        old = json.loads((root/'tests'/'fixtures'/'router_previous.json').read_text())
        new = json.loads((root/'tests'/'fixtures'/'router_current.json').read_text())
        rows = [c for f in new['ConfigFiles'] for c in f['ConfigItems'] if c.get('GUID') == 'fixture-captain-msg']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['Source']['XplaneDataRef']['Path'], 'opencmu/cdu/msg_combined')
        rows[0]['Source']['XplaneDataRef']['Path'] = 'war/main/53'
        self.assertEqual(old, new)


class StatusLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_renewal_and_shutdown(self):
        s = SimpleNamespace(session=SimpleNamespace(msg=True), bridge_ready=True, display_ready=True, display_reset=None, native='frame')
        writes = []
        with patch.object(hw, 'discover_status', return_value='mock'), patch.object(hw, 'write_status', side_effect=lambda url, n: writes.append(n)):
            task = asyncio.create_task(hw.watch_hardware_status(s))
            try:
                await asyncio.sleep(.6)
                self.assertGreaterEqual(len(writes), 2)
                self.assertNotEqual(writes[0], writes[1])
                self.assertTrue(all(n % 2 == 1 for n in writes))
                s.display_ready = False
                await asyncio.sleep(.6)
                self.assertEqual(writes[-1], 0)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            self.assertEqual(writes[-1], 0)
