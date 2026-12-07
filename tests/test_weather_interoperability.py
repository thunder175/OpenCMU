"""Exercise real OpenCMU weather parsers with synthetic Hoppie wire envelopes."""
import asyncio
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from opencmu.core.session import Session
from opencmu.pages.weather import weather_review
from opencmu.services.hoppie import Link, parse_response
from opencmu.services.weather.hoppie import HoppieATIS
from opencmu.services.weather.manager import Weather
from opencmu.services.weather.models import Report, Request, Result, Settings, Station
from tests.test_weather_services import NOW, frame


LIST = 'ok {Multiple matching VATSIM ATIS stations: EGLL_A_ATIS EGLL_D_ATIS}'
ARRIVAL = 'ok {EGLL_A_ATIS: INFORMATION ALPHA 1130Z\nSYNTHETIC ARRIVAL BULLETIN}'
DEPARTURE = 'ok {THIS IS HEATHROW DEPARTURE INFORMATION BRAVO\nSYNTHETIC DEPARTURE BULLETIN}'
COMBINED = 'ok {EGLL COMBINED ATIS INFORMATION A\nSYNTHETIC COMBINED BULLETIN}'


class OfflineRelay:
    def __init__(self, replies):
        self.replies = replies
        self.selectors = []

    async def request(self, kind, peer, packet, *, guard=None):
        return self.exchange('', 'TEST42', kind, peer, packet)

    def exchange(self, code, owner, kind, peer, packet):
        self.selectors.append(packet)
        return parse_response(self.replies[packet], kind)


class RealFixture:
    name = 'ATIS.INFO'
    real_world = True

    def __init__(self, *reports):
        self.fetch = AsyncMock(return_value=Result('OK', reports))

    def covers(self, airport):
        return airport == 'EGLL'


def real_report(kind, issued=None):
    return Report('ATIS.INFO', 'EGLL', kind, 'ORIGINAL REAL WX FIXTURE', NOW, issued_at=issued,
                  source_updated_at=NOW.isoformat(), real_world=True)


class InteropTests(IsolatedAsyncioTestCase):
    def query(self, kind='BOTH', policy='AUTO', historical=False):
        return Request('EGLL', policy, kind, historical)

    def service(self, replies, *providers, settings=Settings()):
        relay = OfflineRelay(replies)
        adapter = HoppieATIS(relay.request, clock=lambda: NOW)
        return Weather(settings, (adapter, *providers), clock=lambda: NOW), relay

    async def test_undated_live_atis_is_usable_and_has_priority(self):
        for text, hint in (
            (COMBINED, ''), ('ok {EGLL COMBINED ATIS WIND 270 AT 8 KNOTS}', ''),
            ('ok {EGLL COMBINED ATIS A 1130Z. SIM DATA}', '1130Z'),
        ):
            with self.subTest(text=text):
                real = RealFixture(real_report('COMBINED', NOW))
                service, relay = self.service({'vatatis EGLL': text}, real)
                result = await service.lookup(self.query())
                self.assertEqual(result.status, 'AGE UNVERIFIED')
                rendered = result.reports[0]
                self.assertEqual((rendered.provider, rendered.reported_time), ('VATSIM', hint))
                self.assertIsNone(rendered.issued_at)
                self.assertEqual(rendered.retrieved_at, NOW)
                real.fetch.assert_not_called()
                self.assertEqual(relay.selectors, ['vatatis EGLL'])

    async def test_unique_directional_station_is_resolved_once(self):
        for kind, suffix, packet in (('ARRIVAL', 'A', ARRIVAL), ('DEPARTURE', 'D', DEPARTURE)):
            with self.subTest(kind=kind):
                service, relay = self.service({'vatatis EGLL': LIST, 'vatatis EGLL_' + suffix: packet})
                result = await service.lookup(self.query(kind))
                self.assertEqual(relay.selectors, ['vatatis EGLL', 'vatatis EGLL_' + suffix])
                self.assertEqual(result.stations, ())
                self.assertEqual(result.reports[0].kind, kind)
                self.assertEqual(result.reports[0].station, f'EGLL_{suffix}_ATIS')
                self.assertIsNone(result.reports[0].issued_at)
        service, relay = self.service({'vatatis EGLL': LIST, 'vatatis EGLL_A': LIST})
        result = await service.lookup(self.query('ARRIVAL'))
        self.assertEqual(relay.selectors, ['vatatis EGLL', 'vatatis EGLL_A'])
        self.assertEqual(result.status, 'SELECT VATSIM STATION')

    async def test_bad_station_lists_and_unrelated_reports_are_rejected(self):
        for reply in (
            'ok {Stations: EGLL_A_ATIS KJFK_D_ATIS}',
            'ok {Stations: EGLL_A_ATIS EGLL_APP}',
            'ok {Stations: EGLL_A-ATIS EGLL_D_ATIS}',
            'ok {EGLL_A_ATIS EGLL_APP}',
            'ok {THIS IS KJFK ATIS INFORMATION A 1130Z. SIM DATA}',
            'ok {CONTACT EGLL APP FOR ATIS INFORMATION A 1130Z}',
            'ok {EGLL ATIS INFORMATION A 2561Z. BAD TIME}',
            'ok {NO ATIS FOUND FOR KJFK}',
        ):
            with self.subTest(reply=reply):
                service, relay = self.service({'vatatis EGLL': reply})
                result = await service.lookup(self.query('ARRIVAL', 'VATSIM ONLY'))
                self.assertEqual(result.status, 'MALFORMED')
                self.assertEqual(relay.selectors, ['vatatis EGLL'])
        service, _ = self.service({'vatatis EGLL': LIST,
                                   'vatatis EGLL_A': 'ok {EGLL_D_ATIS B 1130Z. SIM DATA}'})
        self.assertFalse((await service.lookup(self.query('ARRIVAL'))).reports)

    async def test_age_opt_in_keeps_strict_default_and_excessive_age_limit(self):
        unknown = real_report('COMBINED')
        old = real_report('COMBINED', NOW - timedelta(minutes=121))
        allowed = Settings(allow_age_unverified_real_weather=True)
        self.assertFalse(Settings.load({'allow_age_unverified_real_weather': 'true'}).allow_age_unverified_real_weather)
        for settings, report, expected in ((Settings(), unknown, 'AGE UNVERIFIED'),
                                           (allowed, unknown, 'AGE UNVERIFIED'),
                                           (allowed, old, 'STALE')):
            with self.subTest(settings=settings, report=report):
                service, _ = self.service({}, RealFixture(report), settings=settings)
                result = await service.lookup(self.query(policy='ATIS.INFO'))
                self.assertEqual(result.status, expected)
                self.assertEqual(bool(result.reports), settings is allowed and report is unknown)
        review = weather_review(unknown.metadata(allowed), now=lambda: NOW)
        self.assertIn('REAL WX - SIM REFERENCE', review)
        self.assertIn('AGE UNVERIFIED', review)
        service, _ = self.service({}, RealFixture(old), settings=allowed)
        self.assertEqual((await service.lookup(self.query(policy='ATIS.INFO', historical=True))).reports, (old,))
        for report in ('ok {EGLL ATIS A 2026-12-07T09:59Z SIM}', 'ok {THIS ATIS IS STALE}'):
            service, _ = self.service({'vatatis EGLL': report})
            self.assertEqual((await service.lookup(self.query(policy='VATSIM ONLY'))).status, 'STALE')

    async def test_partial_then_combined_keeps_provenance(self):
        separate = 'ok {EGLL ARRIVAL ATIS A 1130Z. ORIGINAL ARRIVAL}'
        combined = real_report('COMBINED', NOW)
        service, _ = self.service({'vatatis EGLL': separate}, RealFixture(combined))
        result = await service.lookup(self.query())
        self.assertEqual([(report.provider, report.kind) for report in result.reports],
                         [('VATSIM', 'ARRIVAL'), ('ATIS.INFO', 'COMBINED')])
        self.assertNotEqual(result.status, 'PARTIAL ATIS')
        service, _ = self.service({'vatatis EGLL': separate})
        self.assertEqual((await service.lookup(self.query())).status, 'PARTIAL ATIS')
        service, _ = self.service({}, RealFixture(real_report('ARRIVAL', NOW),
                                                 real_report('COMBINED', NOW - timedelta(minutes=30))))
        self.assertEqual((await service.lookup(self.query(policy='REAL WORLD'))).reports[0].kind, 'COMBINED')
        service, _ = self.service({'vatatis EGLL': 'ok {EGLL ATIS A 1130Z. ORIGINAL BULLETIN}'})
        result = await service.lookup(self.query(policy='VATSIM ONLY'))
        self.assertEqual((result.status, result.reports[0].kind), ('TYPE UNSPECIFIED', 'UNSPECIFIED'))


class CduWeatherInteropTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        replies = {'vatatis EGLL': LIST, 'vatatis EGLL_A': ARRIVAL, 'vatatis EGLL_D': DEPARTURE}
        self.relay = OfflineRelay(replies)
        self.link = Link(lambda: None, root=self.root, exchange=self.relay.exchange, credential='FAKE')
        self.link.mode = 'live'
        self.session = Session(lambda: None, link=self.link)
        self.session.cdu.fields.update(flight='TEST42', origin='EGLL')
        self.link.active, self.link.status = 'TEST42', 'CONNECTED'
        self.session.select(2)
        self.session.cdu.go('ATIS')
        self.task = asyncio.create_task(self.link.run())

    async def asyncTearDown(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def drain(self):
        self.link.last_request = 0
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)

    async def test_station_selection_and_request_identity(self):
        self.session.key(11)
        await self.drain()
        self.assertIn('STATIONS>', frame(self.session))
        self.session.key(7)  # policy
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.go('ATIS')
        self.session.key(2)  # report type
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.go('ATIS')
        self.session.key(8)  # historical mode
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.go('ATIS')
        self.session.cdu.fields['atis'] = 'KJFK'
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.fields['atis'] = 'EGLL'
        self.session.key(10)
        self.assertIn('EGLL_D_ATIS>', frame(self.session))
        self.session.key(8)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL_D'])
        record = self.link.history[-1]
        self.assertEqual(record['body'], DEPARTURE[4:-1])
        self.assertEqual(record['weather']['provider'], 'VATSIM')
        self.assertTrue(self.session.msg)
        self.session.key(12)
        screen = frame(self.session)
        self.assertIn('EGLL VATSIM', screen)
        self.assertIn('AGE UNVERIFIED', screen)

    async def test_displayed_station_list_cannot_cross_reset(self):
        self.session.key(11)
        await self.drain()
        self.session.key(10)
        self.assertIn('EGLL_A_ATIS>', frame(self.session))
        self.link.clear_connection()
        self.link.active, self.link.status = 'TEST42', 'CONNECTED'
        self.session.key(7)
        self.assertIn('REQUEST STATIONS AGAIN', frame(self.session))
        self.assertEqual(self.relay.selectors, ['vatatis EGLL'])

    def test_weather_config_saves_default_off_opt_in_and_reports_provider_state(self):
        self.link.clear_connection()
        self.session.config()
        for code in (2, 10, 10):
            self.session.key(code)
        page = frame(self.session)
        self.assertIn('NO OPT-IN AIRPORTS', page)
        self.assertIn('LIVE ATIS.GURU DISABLED', page)
        self.session.key(6)
        self.assertIn('<REAL WX OFF', frame(self.session))
        self.session.key(4)
        self.session.key(11)
        self.assertIn('AGE-UNVERIFIED OFF>ON', frame(self.session))
        self.session.key(11)
        self.assertIn('RESTART REQUIRED', frame(self.session))
        self.assertFalse(self.link.weather.settings.allow_age_unverified_real_weather)
        fresh = Session(lambda: None, root=self.root)
        self.assertTrue(fresh.link.weather.settings.allow_age_unverified_real_weather)
