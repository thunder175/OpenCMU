"""Exercise real OpenCMU weather parsers with synthetic Hoppie wire envelopes."""
import asyncio
from datetime import timedelta
from email.message import Message
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import urllib.error
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from opencmu.core.session import Session
from opencmu.services.hoppie import Link, ProtocolError, http_exchange, parse_response
from opencmu.services.weather.datis import AtisInfo
from opencmu.services.weather.diagnostics import WeatherDiagnostics
from opencmu.services.weather.hoppie import HoppieATIS, parsed_report
from opencmu.services.weather.providers import Registration, provider_choices
from opencmu.services.weather.manager import Weather
from opencmu.services.weather.models import Report, Request, Result, Settings, Station
from tests.test_weather_services import NOW, frame


LIST = 'ok {Multiple matching VATSIM ATIS stations: EGLL_A_ATIS EGLL_D_ATIS}'
ARRIVAL = 'ok {EGLL_A_ATIS: INFORMATION ALPHA 1130Z\nSYNTHETIC ARRIVAL BULLETIN}'
DEPARTURE = 'ok {THIS IS HEATHROW DEPARTURE INFORMATION BRAVO\nSYNTHETIC DEPARTURE BULLETIN}'
COMBINED = 'ok {EGLL COMBINED ATIS INFORMATION A\nSYNTHETIC COMBINED BULLETIN}'
KRDU_BULLETIN = 'KRDU ATIS INFO V 1751Z\nWIND 240 AT 8 KNOTS'
KRDU_ACARS = f'ok {{acars info {{{KRDU_BULLETIN}}}}}'
KCLT_ARRIVAL = 'CLT ARR INFO H 1752Z.\nWIND 230 AT 9 KNOTS. VISIBILITY 10.'
KCLT_DEPARTURE = 'CLT DEP INFO U 1752Z.\nDEPARTURES RUNWAY 18L. ALTIMETER 3010.'


class OfflineRelay:
    def __init__(self, replies):
        self.replies = replies
        self.selectors = []

    async def request(self, kind, peer, packet, *, guard=None):
        return self.exchange('', 'TEST42', kind, peer, packet)

    def exchange(self, code, owner, kind, peer, packet):
        self.selectors.append(packet)
        reply = self.replies[packet]
        if isinstance(reply, Exception):
            raise reply
        return parse_response(reply, kind, packet=packet, weather_secret=code)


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
    def query(self, kind='ARRIVAL', policy='AUTO'):
        return Request('EGLL', policy, kind)

    def service(self, replies, *providers, settings=Settings()):
        relay = OfflineRelay(replies)
        adapter = HoppieATIS(relay.request, clock=lambda: NOW)
        return Weather(settings, (adapter, *providers), clock=lambda: NOW), relay

    async def test_general_atis_satisfies_all_direction_preferences_in_one_request(self):
        general = 'ok {acars info {KIND ATIS INFO V 1751Z.\nWIND 230 AT 8 KNOTS.}}'
        combined = 'ok {acars info {KIND COMBINED ATIS INFO W 1751Z.\nWIND 230 AT 8 KNOTS.}}'
        for reply, classification, expected in (
            (general, 'UNSPECIFIED', 'ATIS RECEIVED'),
            (combined, 'COMBINED', 'ATIS RECEIVED'),
        ):
            for preference in ('DEPARTURE', 'ARRIVAL'):
                with self.subTest(preference=preference, classification=classification):
                    service, relay = self.service({'vatatis KIND': reply})
                    result = await service.lookup(Request('KIND', 'VATSIM', preference))
                    self.assertEqual(result.status, expected)
                    self.assertEqual(result.selector_attempts, (('KIND', 'OK'),))
                    report, = result.reports
                    self.assertEqual((report.kind, report.selector, report.station), (classification, 'KIND', ''))
                    self.assertEqual(relay.selectors, ['vatatis KIND'])

    async def test_vatsim_accepts_bulletins_regardless_of_issuance_time(self):
        for stamp, issued_at, reported_time in (
            ('2026-12-05T09:59Z', NOW - timedelta(days=2, hours=2, minutes=1), ''),
            ('2026-12-07T12:01Z', NOW + timedelta(minutes=1), ''),
            ('0959Z', None, '0959Z'),
            ('', None, ''),
        ):
            for policy in ('VATSIM', 'AUTO'):
                with self.subTest(stamp=stamp, policy=policy):
                    bulletin = f'EGLL ATIS V {stamp}'.rstrip() + '.\nWIND 230 AT 8 KNOTS.'
                    real = RealFixture(real_report('COMBINED', NOW))
                    service, relay = self.service({'vatatis EGLL': f'ok {{acars info {{{bulletin}}}}}'}, real)
                    result = await service.lookup(self.query('DEPARTURE', policy))
                    self.assertEqual(result.status, 'ATIS RECEIVED')
                    self.assertEqual(result.attempts, (('VATSIM', 'OK'),))
                    self.assertEqual(relay.selectors, ['vatatis EGLL'])
                    real.fetch.assert_not_called()
                    report, = result.reports
                    self.assertEqual(report.text, bulletin)
                    self.assertEqual(report.issued_at, issued_at)
                    self.assertEqual(report.reported_time, reported_time)

    async def test_direction_preferred_over_general_from_same_source(self):
        arrival = real_report('ARRIVAL', NOW - timedelta(minutes=5))
        general = real_report('UNSPECIFIED', NOW)
        service, _ = self.service({}, RealFixture(general, arrival))
        result = await service.lookup(self.query('ARRIVAL', 'REAL'))
        self.assertEqual(result.reports, (arrival,))
        result = await service.lookup(self.query('DEPARTURE', 'REAL'))
        self.assertEqual(result.reports, (general,))

    def test_directional_headers_preserve_identity_and_dayless_time(self):
        for prefix, header, expected_type, code, suffix in (
            ('CLT', 'ARR INFO', 'ARRIVAL', 'H', 'A'),
            ('CLT', 'DEP INFO', 'DEPARTURE', 'U', 'D'),
            ('KCLT', 'ARR INFO', 'ARRIVAL', 'H', 'A'),
            ('KCLT', 'DEP INFO', 'DEPARTURE', 'U', 'D'),
            ('CLT', 'ARRIVAL INFORMATION', 'ARRIVAL', 'H', 'A'),
            ('CLT', 'DEPARTURE INFORMATION', 'DEPARTURE', 'U', 'D'),
            ('KCLT', 'ARRIVAL INFORMATION', 'ARRIVAL', 'H', 'A'),
            ('KCLT', 'DEPARTURE INFORMATION', 'DEPARTURE', 'U', 'D'),
        ):
            bulletin = f'{prefix} {header} {code} 1752Z.\nWIND 230 AT 9 KNOTS.'
            for selected in (None, Station(f'KCLT_{suffix}', selector_only=True)):
                with self.subTest(heading=bulletin.splitlines()[0], selected=selected):
                    result = parsed_report(bulletin, 'KCLT', NOW, selected)
                    self.assertEqual(result.status, 'OK')
                    report, = result.reports
                    self.assertEqual((report.airport, report.kind, report.code), ('KCLT', expected_type, code))
                    self.assertEqual(report.reported_time, '1752Z')
                    self.assertIsNone(report.issued_at)
                    self.assertEqual(report.text, bulletin)
                    self.assertEqual(report.station, '')
                    self.assertEqual(report.selector, selected.selector if selected else 'KCLT')
        international = parsed_report('EGLL DEPARTURE INFO U 1752Z, WIND 180 AT 6 KNOTS', 'EGLL', NOW)
        self.assertEqual(international.reports[0].reported_time, '1752Z')

    def test_directional_headers_reject_unrelated_airport_and_non_us_suffix(self):
        for airport, indicated in (('KCLT', 'ATL'), ('KCLT', 'KATL'), ('EDDF', 'DDF'), ('PHNL', 'HNL')):
            with self.subTest(airport=airport, indicated=indicated):
                bulletin = KCLT_ARRIVAL.replace('CLT', indicated, 1)
                self.assertEqual(parsed_report(bulletin, airport, NOW).status, 'MALFORMED')

    def test_directional_headers_reject_conflicting_selectors(self):
        for bulletin, suffix in ((KCLT_ARRIVAL, 'D'), (KCLT_DEPARTURE, 'A')):
            for text in (bulletin, 'K' + bulletin):
                with self.subTest(heading=text.splitlines()[0], selector=suffix):
                    selected = Station(f'KCLT_{suffix}', selector_only=True)
                    self.assertEqual(parsed_report(text, 'KCLT', NOW, selected).status, 'MALFORMED')

    async def test_undated_live_atis_is_usable_and_has_priority(self):
        for text, hint in (
            (COMBINED, ''), ('ok {EGLL COMBINED ATIS WIND 270 AT 8 KNOTS}', ''),
            ('ok {EGLL COMBINED ATIS A 1130Z. SIM DATA}', '1130Z'),
        ):
            with self.subTest(text=text):
                real = RealFixture(real_report('COMBINED', NOW))
                service, relay = self.service({'vatatis EGLL': text}, real)
                result = await service.lookup(self.query())
                self.assertEqual(result.status, 'ATIS RECEIVED')
                rendered = result.reports[0]
                self.assertEqual((rendered.provider, rendered.reported_time), ('VATSIM', hint))
                self.assertIsNone(rendered.issued_at)
                self.assertEqual(rendered.retrieved_at, NOW)
                real.fetch.assert_not_called()
                self.assertEqual(relay.selectors, ['vatatis EGLL'])
                self.assertEqual(result.selector_attempts, (('EGLL', 'OK'),))

    async def test_specific_direction_resolves_opposite_plain_bulletin(self):
        for kind, suffix, opposite, wanted in (
            ('ARRIVAL', 'A', DEPARTURE, ARRIVAL),
            ('DEPARTURE', 'D', ARRIVAL, DEPARTURE),
        ):
            with self.subTest(requested=kind):
                selector = f'EGLL_{suffix}'
                service, relay = self.service({'vatatis EGLL': opposite, f'vatatis {selector}': wanted})
                result = await service.lookup(self.query(kind, 'VATSIM'))
                self.assertEqual(relay.selectors, ['vatatis EGLL', f'vatatis {selector}'])
                self.assertEqual(result.selector_attempts, (('EGLL', 'OK'), (selector, 'OK')))
                self.assertEqual([(r.kind, r.text) for r in result.reports], [(kind, wanted[4:-1])])
                service, relay = self.service({'vatatis EGLL': wanted})
                self.assertEqual((await service.lookup(self.query(kind))).reports[0].selector, 'EGLL')
                self.assertEqual(relay.selectors, ['vatatis EGLL'])

    async def test_failed_followup_to_opposite_direction_is_reported(self):
        service, _ = self.service({'vatatis EGLL': ARRIVAL, 'vatatis EGLL_D': TimeoutError()})
        result = await service.lookup(self.query('DEPARTURE', 'VATSIM'))
        self.assertEqual(result.status, 'TIMEOUT')
        self.assertFalse(result.reports)
        self.assertEqual(result.selector_attempts, (('EGLL', 'OK'), ('EGLL_D', 'TIMEOUT')))

    async def test_correlated_envelopes_for_observed_no_data(self):
        for reply in (
            'ok {THIS ATIS IS NOT AVAILABLE}',
            '\ufeffOK {{  THIS\r\n ATIS IS NOT AVAILABLE   }}',
            'ok {vatatis KIAD} {SERVER INFO {THIS ATIS IS NOT AVAILABLE}}',
            'ok {REQUEST: vatatis KIAD:\r\n THIS ATIS IS NOT AVAILABLE}',
            'ok VATATIS KIAD THIS ATIS IS NOT AVAILABLE',
            'error {INFOREQ {THIS ATIS IS NOT AVAILABLE}}',
        ):
            with self.subTest(reply=reply):
                service, relay = self.service({'vatatis KIAD': reply, 'vatatis KIAD_A': reply.replace('KIAD', 'KIAD_A')})
                result = await service.lookup(Request('KIAD', 'VATSIM', 'ARRIVAL'))
                self.assertEqual(result.status, 'NO DATA')
                self.assertEqual(relay.selectors, ['vatatis KIAD', 'vatatis KIAD_A'])
        for invalid in ('ok {vatatis EGLL} {THIS ATIS IS NOT AVAILABLE}',
                        'ok {THIS ATIS IS NOT AVAILABLE', 'ok {unknown} {THIS ATIS IS NOT AVAILABLE}'):
            service, relay = self.service({'vatatis KIAD': invalid})
            self.assertEqual((await service.lookup(Request('KIAD', 'VATSIM', 'DEPARTURE'))).status, 'MALFORMED')
            self.assertEqual(relay.selectors, ['vatatis KIAD'])

    async def test_multiline_acars_info_no_data_resolves_only_preferred_selector(self):
        for kind, suffix in (('ARRIVAL', 'A'), ('DEPARTURE', 'D')):
            with self.subTest(kind=kind):
                selector = 'KIAD_' + suffix
                service, relay = self.service({
                    'vatatis KIAD': 'ok {acars info {THIS ATIS IS NOT\nAVAILABLE}}',
                    'vatatis ' + selector: 'OK {AcArS\tINFO {THIS ATIS IS NOT\r\n AVAILABLE}}',
                })
                result = await service.lookup(Request('KIAD', 'VATSIM', kind))
                self.assertEqual(result.status, 'NO DATA')
                self.assertEqual(relay.selectors, ['vatatis KIAD', 'vatatis ' + selector])
                self.assertEqual(result.selector_attempts, (('KIAD', 'NO DATA'), (selector, 'NO DATA')))

    async def test_acars_info_keeps_airport_and_station_correlation(self):
        for reply in (
            'ok {vatatis KIAD} ' + KRDU_ACARS[3:],
            'ok {acars info {KIAD ATIS INFO V 1751Z\nWIND 240 AT 8 KNOTS}}',
            'ok {proxy info {' + KRDU_BULLETIN + '}}',
        ):
            with self.subTest(reply=reply):
                service, relay = self.service({'vatatis KRDU': reply})
                result = await service.lookup(Request('KRDU', 'VATSIM', 'DEPARTURE'))
                self.assertEqual(result.status, 'MALFORMED')
                self.assertEqual(relay.selectors, ['vatatis KRDU'])
        service, relay = self.service({
            'vatatis KRDU': 'ok {acars info {THIS ATIS IS NOT AVAILABLE}}',
            'vatatis KRDU_A': 'ok {acars info {KRDU_D_ATIS: INFORMATION V 1751Z\nWIND 240 AT 8 KNOTS}}',
        })
        result = await service.lookup(Request('KRDU', 'VATSIM', 'ARRIVAL'))
        self.assertEqual(result.status, 'MALFORMED')
        self.assertEqual(relay.selectors, ['vatatis KRDU', 'vatatis KRDU_A'])
        self.assertFalse(result.reports)

    def test_acars_info_diagnostic_marker_and_credential_redaction(self):
        response = 'ok {acars info {KRDU ATIS INFO V 1751Z\nWIND 240 AT 8 KNOTS}}'
        shape = parse_response(response, 'inforeq', packet='vatatis KRDU').weather_shape
        self.assertTrue(shape.startswith('ok {acars info {KRDU ATIS INFO '))
        self.assertNotIn('1751Z', shape)
        self.assertNotIn('WIND', shape)
        self.assertTrue(shape.endswith('}}'))
        redacted = parse_response(response, 'inforeq', packet='vatatis KRDU', weather_secret='ACARS').weather_shape
        self.assertNotIn('acars', redacted.lower())
        self.assertTrue(redacted.startswith('ok {… info {'))

    async def test_only_preferred_direction_is_requested_from_no_data_and_station_list(self):
        for initial in ('ok {THIS ATIS IS NOT AVAILABLE}', LIST,
                        'ok {VATATIS EGLL} {{EGLL_A_ATIS},{EGLL_D_ATIS}}'):
            for kind, suffix, reply in (('ARRIVAL', 'A', ARRIVAL), ('DEPARTURE', 'D', DEPARTURE)):
                with self.subTest(initial=initial, kind=kind):
                    selector = 'EGLL_' + suffix
                    service, relay = self.service({'vatatis EGLL': initial, 'vatatis ' + selector: reply})
                    result = await service.lookup(self.query(kind))
                    self.assertEqual(relay.selectors, ['vatatis EGLL', 'vatatis ' + selector])
                    self.assertEqual(result.status, 'ATIS RECEIVED')
                    report, = result.reports
                    self.assertEqual((report.kind, report.selector, report.text), (kind, selector, reply[4:-1]))

    async def test_auth_and_transport_failures_stop_directional_requests(self):
        for failure, status in ((TimeoutError(), 'TIMEOUT'), ('error {invalid logon}', 'AUTH FAILED'),
                                (urllib.error.HTTPError('https://example.invalid', 429, '', {}, None), 'RATE LIMITED')):
            for preceding in (False, True):
                with self.subTest(failure=failure, preceding=preceding):
                    replies = {'vatatis EGLL': 'ok {NO ATIS}' if preceding else failure, 'vatatis EGLL_A': failure}
                    service, relay = self.service(replies)
                    result = await service.lookup(self.query(policy='VATSIM'))
                    self.assertEqual(result.status, status)
                    self.assertEqual(relay.selectors, list(replies) if preceding else ['vatatis EGLL'])

    async def test_generation_change_stops_directional_requests(self):
        service, relay = self.service({'vatatis EGLL': 'ok {NO ATIS}'})
        result = await service.lookup(self.query(), guard=lambda: not relay.selectors)
        self.assertEqual(result.status, 'CANCELLED')
        self.assertEqual(relay.selectors, ['vatatis EGLL'])

    async def test_real_world_authorization_dynamic_no_data_and_caching(self):
        now = NOW
        config = {'atis_info_airports': ['KIAD']}
        self.assertFalse(provider_choices(config)['atis_info'])
        loader = Mock(return_value={'error': 'No results found'})
        adapter = AtisInfo(Path('/unused'), fetch=loader, clock=lambda: now)
        query = Request('NZAA', 'REAL', 'DEPARTURE')
        service = Weather(Settings(), (adapter,), clock=lambda: now, live=True, choices=provider_choices(config))
        self.assertEqual((await service.lookup(query)).status, 'REAL UNAVAILABLE')
        service.choices['atis_info'] = True
        self.assertEqual((await service.lookup(query)).status, 'REAL UNAVAILABLE')
        loader.assert_not_called()
        # Enable only in this offline test to exercise the provider response path.
        service.registrations['ATIS.INFO'] = Registration('ATIS.INFO', 'atis_info', True, True)
        self.assertEqual(adapter.coverage_status(query.airport), 'COVERAGE UNKNOWN')
        for _ in range(2):
            outcome = await service.lookup(query)
            self.assertEqual(outcome.status, 'NO USABLE ATIS')
            self.assertEqual(outcome.unknown_coverage, ('ATIS.INFO',))
        loader.assert_called_once_with('NZAA', Path('/unused'))
        now += timedelta(minutes=2)
        loader.return_value = [{'airport': 'NZAA', 'code': 'B', 'datis': 'SIM BULLETIN',
                                'type': 'combined', 'time': '2026-12-07T11:45Z'}]
        self.assertEqual((await service.lookup(query)).reports[0].airport, 'NZAA')
        self.assertEqual(loader.call_count, 2)

    async def test_http_decoder_and_bounded_redacted_diagnostics(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = Message()
        response.headers['Content-Type'] = 'text/plain; charset=ISO-8859-1'
        original = '  EGLL COMBINED ATIS INFORMATION A\r\nSIMULÉ BULLETIN  '
        opener = Mock()
        opener.open.return_value = response
        with patch('opencmu.services.hoppie.urllib.request.build_opener', return_value=opener):
            response.read.return_value = ('ok {' + original + '}').encode('latin1')
            self.assertEqual(http_exchange('FAKE', 'TEST42', 'inforeq', packet='vatatis EGLL')[0][2], original)
            response.headers.replace_header('Content-Type', 'text/plain; charset=utf-8')
            response.read.return_value = b'ok {\xff}'
            with self.assertRaisesRegex(ProtocolError, 'MALFORMED ATIS ENCODING'):
                http_exchange('FAKE', 'TEST42', 'inforeq', packet='vatatis EGLL')
        with TemporaryDirectory() as root:
            path = Path(root) / 'weather-diagnostics.jsonl'
            trace = WeatherDiagnostics(path)
            relay = OfflineRelay({'vatatis EGLL': 'ok {PRIVATE-UNRELATED-CPDLC AVAILABLE}\n'
                                                   'https://example.invalid/?logon=MYSECRET'})
            async def request(kind, peer, packet, **kwargs):
                return relay.exchange('AVAILABLE', 'TEST42', kind, peer, packet)
            adapter = HoppieATIS(request, clock=lambda: NOW, diagnostics=trace)
            service = Weather(Settings(), (adapter,), clock=lambda: NOW, diagnostics=trace)
            self.assertEqual((await service.lookup(self.query())).status, 'NO USABLE ATIS')
            log = path.read_text()
            self.assertNotIn('MYSECRET', log)
            self.assertNotIn('AVAILABLE', log)
            self.assertNotIn('CPDLC', log)
            self.assertNotIn('http', log)
            self.assertIn('MALFORMED ATIS ENVELOPE', log)
            self.assertIn('"utc":', log)
            with patch('opencmu.services.weather.diagnostics.MAX_LOG_BYTES', 300):
                for _ in range(5):
                    trace.emit('sample', value='a' * 120)
            self.assertTrue(path.with_suffix('.jsonl.1').exists())
            self.assertLess(path.stat().st_size, 300)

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
        service, relay = self.service({'vatatis EGLL': 'ok {EGLL_D_ATIS}'})
        result = await service.lookup(self.query('ARRIVAL', 'VATSIM'))
        self.assertEqual((result.status, result.stations), ('TYPE UNAVAILABLE', ()))
        self.assertEqual(relay.selectors, ['vatatis EGLL'])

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
                result = await service.lookup(self.query('ARRIVAL', 'VATSIM'))
                self.assertEqual(result.status, 'MALFORMED')
                self.assertEqual(relay.selectors, ['vatatis EGLL'])
        service, _ = self.service({'vatatis EGLL': LIST,
                                   'vatatis EGLL_A': 'ok {EGLL_D_ATIS B 1130Z. SIM DATA}'})
        result = await service.lookup(self.query('ARRIVAL', 'VATSIM'))
        self.assertEqual(result.status, 'MALFORMED')
        self.assertFalse(result.stations)
        self.assertFalse(result.reports)

class CduWeatherInteropTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        (self.root/'config.json').write_text(json.dumps({'weather': {'report_type': 'BOTH'}}))
        replies = {'vatatis EGLL': LIST, 'vatatis EGLL_A': LIST, 'vatatis EGLL_D': LIST}
        self.relay = OfflineRelay(replies)
        def exchange(*args):
            self.link.last_request = 0
            return self.relay.exchange(*args)
        self.link = Link(lambda: None, root=self.root, exchange=exchange, credential='FAKE')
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
        async with asyncio.timeout(1):
            while self.link.busy:
                self.link.last_request = 0
                await asyncio.sleep(.005)

    async def test_station_selection_and_request_identity(self):
        self.session.key(11)
        await self.drain()
        self.assertIn('STATIONS>', frame(self.session))
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'SELECT VATSIM STATION')
        self.session.key(71)
        self.assertFalse(frame(self.session).splitlines()[13].strip())
        self.assertIn('STATIONS>', frame(self.session))
        self.session.key(9)
        self.assertEqual(self.session.cdu.screen, 'ATIS')
        self.session.key(7)  # policy
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.go('ATIS')
        self.session.key(2)  # report type
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.go('ATIS')
        self.session.cdu.fields['atis'] = 'KJFK'
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.cdu.fields['atis'] = 'EGLL'
        self.session.key(10)
        self.assertIn('EGLL_D_ATIS>', frame(self.session))
        self.relay.replies['vatatis EGLL_D'] = DEPARTURE
        self.session.key(7)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL_D', 'vatatis EGLL_D'])
        record = self.link.history[-1]
        self.assertEqual(record['body'], DEPARTURE[4:-1])
        self.assertEqual(record['weather']['provider'], 'VATSIM')
        self.assertTrue(self.session.msg)
        self.session.key(12)
        screen = frame(self.session)
        self.assertIn('D-ATIS', screen)
        self.assertIn('THIS IS HEATHROW', screen)
        self.assertNotIn('SERVER', screen)

    async def test_displayed_station_list_cannot_cross_reset(self):
        self.session.key(11)
        await self.drain()
        self.session.key(10)
        self.assertIn('EGLL_D_ATIS>', frame(self.session))
        self.link.clear_connection()
        self.link.active, self.link.status = 'TEST42', 'CONNECTED'
        self.session.key(7)
        self.assertIn('REQUEST STATIONS AGAIN', frame(self.session))
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL_D'])

    async def test_older_directional_bulletin_reaches_review_without_age_advisory(self):
        bulletin = 'EGLL DEPARTURE ATIS V 2026-12-05T09:59Z.\nWIND 230 AT 8 KNOTS.'
        self.relay.replies.update({
            'vatatis EGLL': 'ok {acars info {THIS ATIS IS NOT AVAILABLE}}',
            'vatatis EGLL_D': f'ok {{acars info {{{bulletin}}}}}',
        })
        self.session.key(7)  # VATSIM
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL_D'])
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS RECEIVED')
        record, = self.link.history
        self.assertEqual(record['body'], bulletin)
        self.assertEqual(record['weather']['issued_at'], '2026-12-05T09:59:00+00:00')
        self.session.key(12)
        review = frame(self.session)
        self.assertIn('WIND 230 AT 8 KNOTS.', review)
        self.assertNotIn('STALE', review)
        self.assertNotIn('AGE UNVERIFIED', review)

    async def test_provider_expired_notice_is_not_a_bulletin_or_pilot_age_advisory(self):
        self.relay.replies['vatatis EGLL'] = 'ok {acars info {THIS ATIS IS EXPIRED}}'
        self.session.key(7)  # VATSIM
        self.session.key(11)
        await self.drain()
        self.assertFalse(self.link.history)
        self.assertEqual(self.link.weather.outcome.attempts, (('VATSIM', 'STALE'),))
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'NO USABLE ATIS')

    async def test_acars_info_bulletin_reaches_inbox_and_activates_msg(self):
        self.session.cdu.fields['atis'] = 'KRDU'
        bulletin = KRDU_BULLETIN + '\n' + '\n'.join(f'RUNWAY NOTE {n}.' for n in range(1, 9)) + '\nRMK {ATIS}.'
        self.relay.replies['vatatis KRDU'] = f'ok {{acars info {{{bulletin}}}}}'
        self.assertIn('<DEP', frame(self.session))
        self.assertFalse(self.session.msg)
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis KRDU'])
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS RECEIVED')
        self.assertTrue(self.session.msg)
        record, = self.link.history
        self.assertEqual(record['body'], bulletin)
        self.assertEqual(record['weather']['type'], 'UNSPECIFIED')
        self.assertEqual(record['weather']['airport'], 'KRDU')
        self.assertEqual(record['weather']['code'], 'V')
        self.assertEqual(record['weather']['reported_time'], '1751Z')
        self.assertIsNone(record['weather']['issued_at'])
        saved, = json.loads((self.root/'history.json').read_text())
        self.assertEqual(saved['body'], bulletin)
        self.assertTrue(saved['unread'])
        self.assertFalse(saved['reviewed'])
        self.link.receive([('DISPATCH', 'TELEX', 'SIM DISPATCH REPLY')])
        ordinary = self.link.history[-1]
        self.assertTrue(ordinary['unread'])
        self.session.select(0)
        self.session.select(2)
        self.session.key(8)  # Operations
        self.session.key(8)  # Received messages
        for _ in range(3):
            rows = frame(self.session).splitlines()
            self.assertTrue(rows[2].startswith('TELEX') and rows[2].endswith('NEW>'))
            self.assertTrue(rows[4].startswith('D-ATIS') and rows[4].endswith('NEW>'))
            self.assertTrue(self.session.msg)
        self.assertTrue(record['unread'])
        self.assertTrue(ordinary['unread'])
        self.session.key(8)  # D-ATIS in the rendered second row
        rows = frame(self.session).splitlines()
        self.assertIn('1/2', rows[0])
        self.assertIn('D-ATIS', rows[1])
        self.assertTrue(rows[1].endswith('OPENED'))
        self.assertEqual(rows[2].strip(), 'KRDU ATIS INFO V 1751Z')
        self.assertFalse(record['unread'])
        self.assertFalse(record['reviewed'])
        self.assertTrue(self.session.msg)
        self.session.key(6)
        self.assertTrue(frame(self.session).splitlines()[4].endswith('OLD>'))
        self.session.key(8)
        self.session.key(29)
        self.assertIn('RMK {ATIS}.', frame(self.session))
        self.assertIn('VIEWED', frame(self.session))
        self.assertNotIn('acars info', frame(self.session).lower())
        self.session.key(28)
        self.assertIn('VIEWED', frame(self.session).splitlines()[1])
        self.session.key(6)
        frame(self.session)
        self.session.key(7)
        self.assertIn('VIEWED', frame(self.session).splitlines()[1])
        self.assertTrue(ordinary['reviewed'])
        self.assertFalse(self.session.msg)

        reloaded = Link(lambda: None, root=self.root)
        reloaded.mode = 'live'
        restarted = Session(lambda: None, link=reloaded)
        restarted.select(2)
        restarted.cdu.fields['flight'] = 'TEST42'
        restarted.key(8)
        restarted.key(8)
        self.assertEqual(frame(restarted).count('OLD>'), 2)
        restarted.key(8)
        self.assertTrue(frame(restarted).splitlines()[1].endswith('VIEWED'))
        self.assertIn('1/2', frame(restarted).splitlines()[0])

    async def test_atis_scratchpad_notice_dismissal_and_repeat_request(self):
        self.relay.replies['vatatis EGLL'] = COMBINED
        c = self.session.cdu
        c.go('WEATHER')
        self.session.key(2)
        c.scratch = 'KIND'
        for request_count in (1, 2):
            self.session.key(11)
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS PENDING')
            await self.drain()
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS RECEIVED')
            row = json.loads(self.session.render())['Data'][-24:]
            self.assertEqual({cell[1] for cell in row if cell}, {'g'})
            self.assertEqual(c.scratch, 'KIND')
            outcome = self.link.weather.outcome
            self.session.key(71)
            for _ in range(3):
                self.assertEqual(frame(self.session).splitlines()[13].strip(), 'KIND')
            self.session.key(6)
            self.session.key(2)
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'KIND')
            self.assertIs(self.link.weather.outcome, outcome)
            self.assertEqual(outcome.attempts, (('VATSIM', 'OK'),))
            self.assertEqual(len(self.link.history), request_count)
            self.assertEqual(self.link.history[-1]['body'], outcome.reports[0].text)
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL'])
        self.assertTrue(self.session.msg)
        self.session.key(71)
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'KIN')

    async def test_operational_source_and_direction_options_are_restricted(self):
        for source in ('AUTO', 'VATSIM', 'REAL', 'AUTO'):
            rows = frame(self.session).splitlines()
            self.assertTrue(rows[2].endswith(source + '>'))
            self.assertEqual(rows[4].strip(), '<DEP')
            self.assertTrue(all(not row.strip() for row in rows[7:10]))
            self.session.key(8)
            self.assertEqual(frame(self.session).splitlines()[4].strip(), '<DEP')
            self.session.key(7)
        for direction in ('<DEP', '<ARR', '<DEP'):
            self.assertEqual(frame(self.session).splitlines()[4].strip(), direction)
            self.session.key(2)
        self.session.cdu.go('ATIS')
        self.session.key(7)
        self.session.key(7)
        self.session.key(11)
        await self.drain()
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'REAL UNAVAILABLE')
        self.assertFalse(self.relay.selectors)

    async def test_acars_info_compact_split_bulletins_create_two_inbox_records(self):
        self.session.cdu.fields['atis'] = 'KCLT'
        self.relay.replies.update({
            'vatatis KCLT': 'ok {acars info {THIS ATIS IS NOT AVAILABLE}}',
            'vatatis KCLT_A': f'ok {{acars info {{{KCLT_ARRIVAL}}}}}',
            'vatatis KCLT_D': f'ok {{acars info {{{KCLT_DEPARTURE}}}}}',
        })
        self.assertFalse(self.session.msg)
        self.session.key(2)
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis KCLT', 'vatatis KCLT_A'])
        self.session.key(2)
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis KCLT', 'vatatis KCLT_A',
                                               'vatatis KCLT', 'vatatis KCLT_D'])
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS RECEIVED')
        self.assertTrue(self.session.msg)
        self.assertEqual([record['body'] for record in self.link.history], [KCLT_ARRIVAL, KCLT_DEPARTURE])
        for record, direction, code, selector in zip(
            self.link.history, ('ARRIVAL', 'DEPARTURE'), ('H', 'U'), ('KCLT_A', 'KCLT_D'), strict=True
        ):
            meta = record['weather']
            self.assertEqual((meta['airport'], meta['type'], meta['code']), ('KCLT', direction, code))
            self.assertEqual((meta['provider'], meta['selector'], meta['station']), ('VATSIM', selector, ''))
            self.assertEqual(meta['reported_time'], '1752Z')
            self.assertIsNone(meta['issued_at'])
            self.assertEqual(meta['selector_attempts'], {'KCLT': 'NO DATA', selector: 'OK'})
        self.assertEqual(json.loads((self.root/'history.json').read_text()), self.link.history)
        self.session.cdu.open_message(self.link.history[0])
        self.assertTrue(self.session.msg)
        self.session.cdu.open_message(self.link.history[1])
        self.assertFalse(self.session.msg)

    async def test_usable_common_bulletin_hides_station_action(self):
        self.relay.replies['vatatis EGLL'] = COMBINED
        self.session.key(11)
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis EGLL'])
        self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS RECEIVED')
        self.assertNotIn('STATIONS>', frame(self.session))
        self.session.key(10)
        self.assertEqual(self.session.cdu.screen, 'ATIS')

    async def test_config_reads_last_atis_outcome_without_another_request(self):
        self.relay.replies.update({'vatatis EGLL': ARRIVAL, 'vatatis EGLL_D': TimeoutError()})
        self.session.key(11)
        await self.drain()
        self.session.key(7)
        self.assertFalse(frame(self.session).splitlines()[13].strip())
        self.session.config()
        self.session.key(5)
        self.assertIn('ATIS RESULTS>', frame(self.session))
        self.session.key(10)
        rows = frame(self.session).splitlines()
        self.assertIn('1/2', rows[0])
        self.assertEqual(rows[1].split(), ['EGLL', 'DEP', 'AUTO'])
        for text in ('TIMEOUT', 'ATIS.INFO', 'PROVIDER DISABLED'):
            self.assertIn(text, '\n'.join(rows))
        self.session.key(29)
        rows = frame(self.session).splitlines()
        self.assertIn('2/2', rows[0])
        self.assertIn('VATSIM SELECTORS', rows[2])
        self.assertEqual(rows[3].split(), ['EGLL', 'OK'])
        self.assertEqual(rows[5].split(), ['EGLL_D', 'TIMEOUT'])
        self.session.key(28)
        self.assertIn('TIMEOUT', frame(self.session))
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL_D'])
        self.link.clear_connection()
        self.assertIn('NO ATIS LOOKUP', frame(self.session))
        self.session.key(6)
        self.assertEqual(self.session.cdu.screen, 'CONFIG DIAGNOSTICS')

    async def test_connection_generation_changes_during_directional_exchange(self):
        self.relay.replies.update({'vatatis EGLL': 'ok {NO ATIS}', 'vatatis EGLL_A': ARRIVAL})
        entered, release = asyncio.Event(), Event()
        loop = asyncio.get_running_loop()
        original_exchange = self.link.exchange

        def delayed_exchange(code, owner, kind, peer, packet):
            result = original_exchange(code, owner, kind, peer, packet)
            if packet == 'vatatis EGLL_A':
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(timeout=3):
                    raise RuntimeError('Directional test fixture did not resume')
            return result

        self.link.exchange = delayed_exchange
        self.session.key(2)
        self.session.key(11)
        try:
            async with asyncio.timeout(1):
                await entered.wait()
            self.link.clear_connection()
            self.link.active, self.link.status = 'TEST42', 'CONNECTED'
        finally:
            release.set()
        await self.drain()
        self.assertEqual(self.relay.selectors, ['vatatis EGLL', 'vatatis EGLL_A'])
        self.assertFalse(self.link.history)
        self.assertEqual(self.link.weather.outcome.selector_attempts, ())
        self.assertNotIn('SOURCES>', frame(self.session))
