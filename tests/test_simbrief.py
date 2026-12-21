import json
import ssl
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from opencmu.core.cdu import CDU
from opencmu.core.session import Session
from opencmu.pages.flight import FlightPages
from opencmu.services.flight_store import archived_flight, decode
from opencmu.services.oooi import Event
from opencmu.services.simbrief import SimBrief, fetch_ofp, normalize_ofp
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
    async def test_adopted_legs_deduplicate_revisions_and_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            session = Session(lambda: None, root=root, record_root=root)
            try:
                c = session.cdu
                c.select(2)

                def adopt(raw):
                    c.flight_pages.review = normalize_ofp(raw)
                    c.go('OFP REVIEW')
                    c.key(11)

                adopt(OFP)
                first = session.lifecycle.record
                self.assertEqual(first.ofp_leg, 'PAC42/20231114')
                event = Event(100, 101, 'AUTO', 'FIXTURE')
                session.lifecycle.capture('OUT', event)
                revised = dict(OFP, general={'route': 'DCT OTHER'},
                               times={'est_out': 1700000060})
                adopt(revised)
                self.assertIs(session.lifecycle.record, first)
                self.assertEqual(first.events['OUT'], event)
                for name in ('OFF', 'ON', 'IN'):
                    session.lifecycle.capture(name, event)
                session.lifecycle.finish()
                adopt(revised)
                self.assertIs(session.lifecycle.record, first)
                adopt(dict(OFP, atc={'callsign': 'PAC51'}))
                second = session.lifecycle.record
                self.assertNotEqual(second.identifier, first.identifier)
                self.assertEqual(archived_flight(root, first.identifier).events['OUT'], event)
                session.lifecycle.close_incomplete()
                adopt(OFP)
                self.assertIs(session.lifecycle.record, second)
                self.assertEqual(c.notice, 'OFP LEG ALREADY ARCHIVED')
                await session.flight_store.flush()
                self.assertEqual(decode((root / 'current_flight.json').read_bytes()).ofp_leg, second.ofp_leg)
            finally:
                await session.close()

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
            from tools.build_page_atlas import text_rows
            rows = text_rows(json.loads(c.render())['Data'])
            self.assertIn('ACTIVE ACARS', rows[1])
            self.assertIn('SOURCE OFP', rows[1])
            self.assertIn('TEST123', rows[2])
            self.assertIn('PAC42', rows[2])
            c.key(11)
            self.assertEqual(c.notice, 'CONFIRM KEEP TEST123')
            self.assertEqual(c.fields['origin'], 'KSEA')
            c.key(11)
            self.assertEqual(c.fields['flight'], 'TEST123')
            self.assertEqual(c.link.active, 'TEST123')
            self.assertEqual(c.flight_pages.adopted.get('flight'), 'PAC42')
            self.assertEqual(c.flight_pages.adopted.get('route'), 'DCT TEST')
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
            c.back()
            c.scratch = 'KSEA'
            c.key(2)
            c.key(9)
            chars = ''.join(cell[0] if cell else ' ' for cell in json.loads(c.render())['Data'])
            self.assertIn('OFP STALE - READOPT', chars)
            self.assertNotIn('18500', chars)

    def test_keep_callsign_confirmation_rechecks_acars_and_atc(self):
        from types import SimpleNamespace

        c = CDU(Fake(), flight_pages=FlightPages(None))
        c.select(2)
        c.go('OFP REVIEW')
        c.flight_pages.review = normalize_ofp(OFP)
        c.link.connection_epoch = object()
        c.key(11)
        c.link.connection_epoch = object()
        c.key(11)
        self.assertEqual(c.notice, 'ACARS CHANGED - REVIEW')
        self.assertIsNone(c.flight_pages.adopted)
        c.key(11)
        service = c.atc.service
        c.atc.service = SimpleNamespace(active=False, locked=True, unread=False)
        try:
            c.key(11)
            self.assertEqual(c.notice, 'END ATC SESSION FIRST')
            self.assertIsNone(c.confirm)
        finally:
            c.atc.service = service
        self.assertIsNone(c.flight_pages.adopted)

    def test_review_rounds_elapsed_ete_without_utc_suffix(self):
        pages = FlightPages(None)
        ofp = dict(OFP, times=dict(OFP['times'], est_time_enroute='20599'))
        pages.review = normalize_ofp(ofp)
        lines = [line for page in pages.review_pages() for line in page]
        self.assertIn('ETE 05:43', lines)
        self.assertIn('OUT 22:13Z', lines)
        self.assertEqual(pages.review.get('ete'), '20599')

    def test_simbrief_uses_local_bundle_with_normal_tls_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / 'cacert.pem'
            bundle.touch()
            verified = ssl.create_default_context()
            context = Mock(wraps=verified)
            context.load_verify_locations = Mock()
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read.return_value = json.dumps(OFP).encode()
            with (patch('opencmu.core.configuration.ssl.create_default_context', return_value=context),
                  patch('opencmu.services.simbrief.urllib.request.urlopen', return_value=response) as open_url):
                self.assertEqual(fetch_ofp({'userid': '123'}, root=root), OFP)
            context.load_verify_locations.assert_called_once_with(cafile=str(bundle))
            self.assertIs(open_url.call_args.kwargs['context'], context)
            self.assertTrue(verified.check_hostname)
            self.assertEqual(verified.verify_mode, ssl.CERT_REQUIRED)
            bundle.unlink()
            script = root / 'Winwing'
            script.mkdir()
            bundle = script / 'cacert.pem'
            bundle.touch()
            context.load_verify_locations.reset_mock()
            with (patch.dict('os.environ', {'OPENCMU_MF_SCRIPT_DIR': str(script)}),
                  patch('opencmu.core.configuration.ssl.create_default_context', return_value=context),
                  patch('opencmu.services.simbrief.urllib.request.urlopen', return_value=response)):
                fetch_ofp({'userid': '123'}, root=root)
            context.load_verify_locations.assert_called_once_with(cafile=str(bundle))

    def test_official_flight_identity_fallback_and_invalid_payload(self):
        raw = dict(OFP, atc={}, general={'icao_airline': 'PAC', 'flight_number': '123'})
        self.assertEqual(normalize_ofp(raw).get('flight'), 'PAC123')
        with self.assertRaises(ValueError):
            normalize_ofp({'fetch': {'status': 'Error'}})
