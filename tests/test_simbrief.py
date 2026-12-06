import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from opencmu.core.cdu import CDU
from opencmu.pages.flight import FlightPages
from opencmu.services.simbrief import SimBrief, normalize_ofp
from tests.test_core import Fake


OFP = {
    'atc': {'callsign': 'PAC42'},
    'aircraft': {'icaocode': 'B763'},
    'origin': {'icao_code': 'KJFK'},
    'destination': {'icao_code': 'KORD'},
    'alternate': {'icao_code': 'KMDW'},
    'params': {'units': 'kgs'},
    'general': {'route': 'DCT TEST'},
    'fuel': {'plan_ramp': '18500', 'enroute_burn': 10500},
    'weights': {'payload': '42000', 'est_zfw': '140000', 'est_tow': '160000'},
    'times': {'est_out': 1700000000, 'est_time_enroute': '7200'},
}


class SimBriefTests(unittest.IsolatedAsyncioTestCase):
    async def test_background_fetch_cache_failure_and_account_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fetch = Mock(side_effect=[OFP, TimeoutError()])
            service = SimBrief(root, {'pilot_id': '1234'}, lambda: None, fetch=fetch)
            service.start()
            first = service.task
            service.start()
            self.assertIs(service.task, first)
            await first
            self.assertEqual(service.plan.get('payload'), '42000')
            self.assertEqual(service.plan.get('block_fuel'), '18500')
            self.assertEqual(service.plan.get('ete'), '7200')
            fetch.assert_called_once_with({'userid': '1234'})
            service.start()
            await service.task
            self.assertEqual(service.status, 'FETCH FAILED / CACHED')
            self.assertEqual(SimBrief(root, {'pilot_id': '1234'}, lambda: None).status, 'CACHED')
            self.assertIsNone(SimBrief(root, {'username': 'different'}, lambda: None).plan)

    async def test_review_requires_adopt_and_weather_uses_existing_page(self):
        with tempfile.TemporaryDirectory() as folder:
            svc = SimBrief(Path(folder), {'username': 'test'}, lambda: None, fetch=lambda _: OFP)
            c = CDU(Fake(), flight_pages=FlightPages(svc))
            c.select(2)
            c.go('INIT')
            c.scratch = 'KSEA'
            c.key(2)
            self.assertEqual(c.fields['origin'], 'KSEA')
            c.key(11)
            c.key(7)
            await svc.task
            c.key(11)
            self.assertEqual(c.screen, 'OFP REVIEW')
            self.assertEqual(c.fields['origin'], 'KSEA')
            c.key(11)
            self.assertEqual(c.notice, 'CHECK ACARS CALLSIGN')
            c.link.active = ''
            c.key(11)
            self.assertEqual(c.fields['origin'], 'KJFK')
            self.assertEqual(c.fields['alternate'], 'KMDW')
            c.key(4)
            c.key(3)
            self.assertEqual(c.screen, 'METAR')
            self.assertEqual(c.fields['metar'], 'KMDW')
            c.back()
            c.back()
            c.key(9)
            chars = ''.join(cell[0] if cell else ' ' for cell in json.loads(c.render())['Data'])
            self.assertIn('18500', chars)

    def test_official_flight_identity_fallback_and_invalid_payload(self):
        raw = dict(OFP, atc={}, general={'icao_airline': 'PAC', 'flight_number': '123'})
        self.assertEqual(normalize_ofp(raw).get('flight'), 'PAC123')
        with self.assertRaises(ValueError):
            normalize_ofp({'fetch': {'status': 'Error'}})
