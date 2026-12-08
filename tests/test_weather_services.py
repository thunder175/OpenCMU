"""Offline coverage for shared ATIS policy, transport and message review."""
import asyncio
from datetime import datetime, timedelta, timezone
from email.message import Message
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from opencmu.core.session import Session
from opencmu.services.hoppie import Link, ProtocolError, parse_response
from opencmu.services.live_atc import LiveATC
from opencmu.services.weather.datis import AtisInfo, MAX_BYTES, fetch_json
from opencmu.services.weather.fixtures import FixtureWeather
from opencmu.services.weather.hoppie import HoppieATIS
from opencmu.services.weather.manager import Weather
from opencmu.services.weather.models import Report, Request, Result, Settings

NOW = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
PACKET = 'KJFK COMBINED ATIS INFORMATION A 2026-12-07T11:30Z\nSYNTHETIC BULLETIN'
METAR = 'KIAD 071852Z\n31019G34KT 10SM FEW060\nBKN250 13/M01 A2988 RMK\nAO2 PK WND 30039/1802\nSLP118 {NOTE @HQ} T01331011'
TAF = '\n'.join((
    'TAF KIAD 071720Z 0718/0824', '31019G34KT P6SM', 'FEW060 BKN250', 'FM072200 29012KT',
    'P6SM SCT045', 'FM080100 27008KT', 'P6SM SKC', 'FM081200 21005KT', 'P6SM BKN120',
    'RMK {SYNTHETIC {BRIEF}}.',
))


def frame(session):
    cells = json.loads(session.render())['Data']
    return '\n'.join(''.join(cell[0] if cell else ' ' for cell in cells[i:i+24])
                     for i in range(0, len(cells), 24))


class ManagerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = NOW
        self.fixture = FixtureWeather(clock=lambda: self.now)
        self.service = Weather(Settings(), self.fixture.providers(), clock=lambda: self.now)

    async def lookup(self, scenario, airport='KJFK', policy='AUTO', kind='DEPARTURE'):
        self.fixture.scenario = scenario
        self.service.cache.clear()
        return await self.service.lookup(Request(airport, policy, kind))

    async def test_vatsim_priority_no_data_and_error_fallback(self):
        result = await self.lookup('vatsim')
        self.assertEqual(result.attempts, (('VATSIM', 'OK'),))
        self.assertEqual(result.reports[0].provider, 'VATSIM')
        for scenario, expected in (('fallback', 'NO DATA'), ('timeout', 'TIMEOUT'), ('ambiguous', 'AMBIGUOUS')):
            with self.subTest(scenario=scenario):
                result = await self.lookup(scenario)
                self.assertEqual(result.reports[0].provider, 'ATIS.INFO')
                self.assertIn(('VATSIM', expected), result.attempts)
                if scenario != 'fallback':
                    self.assertEqual(result.status, 'VATSIM UNVERIFIED')
        result = await self.lookup('fallback', policy='VATSIM')
        self.assertEqual(result.status, 'NO DATA')
        self.assertEqual(result.attempts, (('VATSIM', 'NO DATA'),))
        self.service.settings = Settings(real_world_fallback=False)
        self.assertFalse((await self.lookup('fallback')).reports)
        self.assertTrue((await self.lookup('fallback', policy='REAL')).reports)

    async def test_coverage_and_multiple_report_types(self):
        for airport in ('EGLL', 'KJFK'):
            result = await self.lookup('international', airport)
            self.assertEqual(result.reports[0].provider, 'ATIS.GURU')
            self.assertIn(('ATIS.INFO', 'OUT OF COVERAGE' if airport == 'EGLL' else 'NO DATA'), result.attempts)
        for kind in ('ARRIVAL', 'DEPARTURE'):
            result = await self.lookup('split', policy='REAL', kind=kind)
            self.assertEqual([r.kind for r in result.reports], [kind])
        result = await self.lookup('arrival', policy='REAL', kind='DEPARTURE')
        self.assertIn(('ATIS.INFO', 'TYPE UNAVAILABLE'), result.attempts)
        combined = await self.lookup('combined', policy='REAL', kind='DEPARTURE')
        self.assertEqual(combined.reports[0].kind, 'COMBINED')
        self.assertFalse((await self.lookup('unsupported', 'ZZZZ')).reports)
        self.assertFalse((await self.lookup('none')).reports)
        self.assertIn(('ATIS.INFO', 'MALFORMED'), (await self.lookup('malformed', policy='REAL')).attempts)

    async def test_fixed_freshness_rechecks_cached_real_reports(self):
        for scenario, reason in (('stale', 'STALE'), ('unknown', 'AGE UNVERIFIED')):
            result = await self.lookup(scenario)
            self.assertFalse(result.reports)
            self.assertIn(('ATIS.INFO', reason), result.attempts)
        _, provider, _ = self.fixture.providers()
        report = Report('ATIS.INFO', 'KORD', 'COMBINED', 'ORIGINAL', NOW, real_world=True,
                        issued_at=NOW-timedelta(minutes=119, seconds=45))
        provider.fetch = AsyncMock(return_value=Result('OK', (report,)))
        service = Weather(Settings(), (provider,), clock=lambda: self.now)
        request = Request('KORD', 'REAL', 'DEPARTURE')
        self.assertEqual((await service.lookup(request)).reports, (report,))
        self.now += timedelta(seconds=30)
        outcome = await service.lookup(request)
        self.assertFalse(outcome.reports)
        self.assertEqual(outcome.attempts, (('ATIS.INFO', 'STALE'),))
        provider.fetch.assert_awaited_once()

    async def test_real_world_uses_freshest_eligible_report(self):
        arrival = Report('ATIS.INFO', 'KJFK', 'ARRIVAL', 'ORIGINAL A', NOW,
                         issued_at=NOW-timedelta(minutes=15), real_world=True)
        departure = Report('ATIS.GURU', 'KJFK', 'DEPARTURE', 'ORIGINAL D', NOW,
                           issued_at=NOW-timedelta(minutes=5), real_world=True)
        first, second, third = self.fixture.providers()
        second.fetch = AsyncMock(return_value=Result('OK', (arrival,)))
        third.fetch = AsyncMock(return_value=Result('OK', (departure,)))
        service = Weather(Settings(), (first, second, third), clock=lambda: NOW)
        reports = (await service.lookup(Request('KJFK', 'REAL', 'DEPARTURE'))).reports
        self.assertEqual(reports, (departure,))
        service = Weather(Settings(), (first,), clock=lambda: NOW)
        self.assertEqual((await service.lookup(Request('EGLL', 'REAL', 'DEPARTURE'))).status, 'REAL UNAVAILABLE')

    def test_invalid_icao_rejected_before_fetch(self):
        for airport in ('K/JF', 'KJF', 'KJFK?X=1', 'egll', 'ÅAAA'):
            with self.subTest(airport=airport), self.assertRaises(ValueError):
                Request(airport, 'AUTO', 'DEPARTURE')


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    def test_weather_decoder_preserves_wrapped_and_plain_bulletins(self):
        for command, airport, bulletin in (('metar', 'KIAD', METAR), ('taf', 'KIAD', TAF), ('vatatis', 'KJFK', PACKET)):
            for reply in (f'ok {{acars info {{{bulletin}}}}}', 'ok ' + bulletin, f'ok {{{bulletin}}}'):
                with self.subTest(command=command, wrapped=reply.startswith('ok {acars')):
                    rows = parse_response(reply, 'inforeq', packet=f'{command} {airport}')
                    self.assertEqual(rows, [('SERVER', 'INFO', bulletin)])

    def test_weather_decoder_rejects_malformed_envelopes(self):
        for command in ('metar', 'taf', 'vatatis'):
            for reply in ('ok {acars info {REPORT}', 'ok {acars info REPORT}', 'ok {acars info {}}',
                          'ok {acars info {REPORT}} trailing'):
                with self.subTest(command=command, reply=reply), self.assertRaises(ProtocolError):
                    parse_response(reply, 'inforeq', packet=f'{command} KIAD')
        unrelated = parse_response('ok {SIM telex {acars info {HOLD}}}', 'poll')
        self.assertEqual(unrelated, [('SIM', 'telex', 'acars info {HOLD}')])

    async def test_hoppie_distinguishes_no_data_ambiguity_timeouts_and_malformed(self):
        client = AsyncMock()
        provider = HoppieATIS(client, clock=lambda: NOW)
        for text, state in (
            (PACKET, 'OK'), ('NO ATIS FOUND FOR KJFK', 'NO DATA'),
            ('KJFK_A_ATIS KJFK_D_ATIS', 'AMBIGUOUS'), ('SERVICE ERROR', 'MALFORMED'),
            ('EGLL ATIS INFORMATION A 1130Z\nTEST', 'MALFORMED'),
            ('KJFK ATIS INFORMATION A 1130Z\n' + 'L'*16000, 'MALFORMED'),
        ):
            client.return_value = [('SERVER', 'INFO', text)]
            self.assertEqual((await provider.fetch('KJFK')).status, state)
        client.return_value = [('SERVER', 'INFO', 'KJFK_A_ATIS A 1130Z\nARRIVAL TEST')]
        report = (await provider.fetch('KJFK')).reports[0]
        self.assertEqual((report.kind, report.reported_time, report.issued_at), ('ARRIVAL', '1130Z', None))
        client.side_effect = TimeoutError
        self.assertEqual((await provider.fetch('KJFK')).status, 'TIMEOUT')
        client.side_effect = ProtocolError('WEATHER AUTH FAILED')
        self.assertEqual((await provider.fetch('KJFK')).status, 'AUTH FAILED')
        with self.assertRaisesRegex(ProtocolError, 'WEATHER AUTH FAILED'):
            parse_response('error {Invalid logon}', 'inforeq')

    async def test_atis_info_strict_json_and_dynamic_lookup(self):
        exact_text = '  SIMULATED BULLETIN\n KEEP THIS TEXT  '
        update = '2026-12-07T11:52:31.3485098Z'
        rows = [{'airport': 'KJFK', 'code': 'A', 'datis': exact_text, 'type': 'arr', 'time': '1130',
                 'updatedAt': update},
                {'airport': 'KJFK', 'code': 'B', 'datis': 'SIM DEP', 'type': 'dep', 'time': '2026-12-07T11:55Z'}]
        loader = Mock(return_value=rows)
        adapter = AtisInfo(Path('/tmp'), fetch=loader, clock=lambda: NOW)
        self.assertEqual(adapter.coverage_status('EGLL'), 'COVERAGE UNKNOWN')
        self.assertEqual((await adapter.fetch('E/LL')).status, 'MALFORMED')
        loader.assert_not_called()
        result = await adapter.fetch('KJFK')
        self.assertEqual(result.reports[0].text, exact_text)
        self.assertIsNone(result.reports[0].issued_at)
        self.assertIsNone(result.reports[0].received_at)
        self.assertEqual(result.reports[0].source_updated_at, update)
        self.assertEqual(result.reports[0].reported_time, '1130')
        self.assertEqual(result.reports[1].issued_at, NOW-timedelta(minutes=5))
        loader.return_value = [{**rows[0], 'airport': 'EGLL'}]
        self.assertEqual((await adapter.fetch('KJFK')).status, 'MALFORMED')
        loader.return_value = {'error': 'No results found'}
        self.assertEqual((await adapter.fetch('KJFK')).status, 'NO DATA')
        loader.side_effect = urllib.error.HTTPError('https://atis.info', 429, '', {}, None)
        self.assertEqual((await adapter.fetch('KJFK')).status, 'RATE LIMITED')

    def test_https_request_has_only_icao_and_response_size_limit(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = Message()
        response.headers['Content-Type'] = 'application/json'
        response.read.return_value = b' '*(MAX_BYTES+1)
        opener = Mock()
        opener.open.return_value = response
        with (patch('opencmu.services.weather.datis.urllib.request.build_opener', return_value=opener),
              patch('opencmu.services.weather.datis.trusted_https_context') as context):
            with self.assertRaisesRegex(ValueError, 'Oversized'):
                fetch_json('KJFK', Path('/tmp'))
            context.assert_called_once()
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, 'https://atis.info/api/KJFK')
        self.assertIsNone(request.data)
        self.assertIsNone(request.get_header('Authorization'))
        self.assertLessEqual(opener.open.call_args.kwargs['timeout'], 6)


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root/'config.json').write_text(json.dumps({
            'mode': 'live', 'airline': {'preset': 'pagani-air-cargo'},
            'weather': {'private_extension': True, 'atis_info_airports': ['EGLL']},
        }))
        self.link = Link(lambda: None, root=self.root, exchange=self.exchange, credential='FAKE')
        self.link.active, self.link.status = 'PGI42', 'CONNECTED'
        self.requests = []
        self.atc = LiveATC(self.link, manual=True)
        self.fixture = FixtureWeather(clock=lambda: NOW)
        self.session = Session(lambda: None, link=self.link, atc_service=self.atc,
                               external_weather=False, weather_fixture=self.fixture)
        self.cdu = self.session.cdu
        self.cdu.fields.update(flight='PGI42', origin='EGLL', destination='EDDF')
        self.session.select(2)

    def exchange(self, code, owner, kind, peer, body):
        self.requests.append((kind, body))
        if kind == 'inforeq':
            if body.startswith('taf'):
                raise ProtocolError('SERVER REJECTED')
            return [('SERVER', 'INFO', 'METAR EGLL SIMULATION TEST')]
        return []

    async def drain(self):
        async with asyncio.timeout(1):
            while self.link.busy:
                await asyncio.sleep(.005)

    async def test_hoppie_weather_auth_rejection_also_stops_background_polling(self):
        self.session = Session(lambda: None, link=self.link, atc_service=self.atc, external_weather=True)
        self.link.exchange = lambda *args: parse_response('error {invalid logon}', 'inforeq',
                                                          packet='vatatis EGLL')
        self.link.next_poll = float('inf')
        task = asyncio.create_task(self.link.run())
        try:
            self.assertEqual(self.link.submit('atis', Request('EGLL', 'VATSIM', 'ARRIVAL')), '')
            await self.drain()
            self.assertEqual(self.link.error, 'WEATHER AUTH FAILED')
            self.assertEqual(self.link.active, '')
            self.assertIsNone(self.link.next_poll)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_surface_weather_envelopes_reach_inbox_as_bulletins(self):
        for product, text in (('metar', METAR), ('taf', TAF)):
            with self.subTest(product=product):
                raw = f'ok {{acars info {{{text}}}}}'
                self.link.exchange = lambda code, owner, kind, peer, packet: parse_response(raw, kind, packet=packet)
                self.link.last_request = 0
                context = self.link.connection_epoch, self.link.active, self.link.mode
                await self.link.execute('weather', (product, 'KIAD', context))
                record = self.link.history[-1]
                self.assertEqual(record['body'], text)
                self.assertEqual(record['peer'], 'SERVER')
                self.assertEqual(record['weather'], {'product': product.upper(), 'airport': 'KIAD'})
                self.assertTrue(self.session.msg)
                self.cdu.open_message(record)
                rows = frame(self.session).splitlines()
                self.assertIn(product.upper(), rows[1])
                self.assertTrue(rows[1][:6].endswith('Z'))
                header_rows = rows[2:4] if product == 'taf' else rows[2:3]
                self.assertEqual(' '.join(row.strip() for row in header_rows), text.splitlines()[0])
                self.assertNotIn('SERVER', '\n'.join(rows))
                self.assertNotIn('acars info', '\n'.join(rows).lower())
                if product == 'taf':
                    self.assertIn('1/2', rows[0])
                    self.assertIn('OPENED', rows[1])
                    self.session.key(29)
                    self.assertIn('2/2', frame(self.session))
                    self.assertIn('RMK {SYNTHETIC {BRIEF}}.', frame(self.session))
                    self.assertIn('VIEWED', frame(self.session))
                    self.session.key(28)
                    self.assertIn('1/2', frame(self.session))
                else:
                    self.assertIn('{NOTE @HQ}', frame(self.session))
                    self.assertIn('VIEWED', rows[1])
                self.assertFalse(self.session.msg)

    def test_opening_history_unwraps_only_recognized_legacy_weather(self):
        messages = [
            {'kind': 'INFO', 'body': f'acars info {{{METAR}}}'},
            {'kind': 'INFO', 'body': f'acars info {{{TAF}}}'},
            {'kind': 'INFO', 'body': 'acars info {DISPATCH NOTE}'},
            {'kind': 'TELEX', 'body': f'acars info {{{METAR}}}'},
        ]
        for message in messages:
            message.update(owner='PGI42', direction='RX', peer='SERVER', utc='1852Z', mode='live', unread=True)
        (self.root/'history.json').write_text(json.dumps(messages))
        history = Link(lambda: None, root=self.root).history
        self.assertEqual([item['body'] for item in history], [METAR, TAF, messages[2]['body'], messages[3]['body']])
        self.assertEqual([self.cdu.category(item) for item in history], ['METAR', 'TAF', 'WX INFO', 'TELEX'])

    def test_legacy_opened_message_can_be_reviewed(self):
        legacy = dict(owner='PGI42', direction='RX', peer='DISPATCH', kind='TELEX',
                      utc='1852Z', mode='live', unread=False, body='TEST LINE\n' * 9)
        (self.root/'history.json').write_text(json.dumps([legacy]))
        link = Link(lambda: None, root=self.root)
        session = Session(lambda: None, link=link)
        session.select(2)
        session.cdu.fields['flight'] = 'PGI42'
        session.key(8)
        session.key(8)
        self.assertIn('OLD>', frame(session))
        session.key(7)
        self.assertIn('OPENED', frame(session))
        self.assertEqual(json.loads((self.root/'history.json').read_text()), [legacy])
        session.key(29)
        self.assertIn('VIEWED', frame(session))
        self.assertEqual(json.loads((self.root/'history.json').read_text()),
                         [dict(legacy, reviewed=True)])

    async def test_international_inbox_raw_provenance_and_metar_separate(self):
        task = asyncio.create_task(self.link.run())
        try:
            self.fixture.scenario = 'international'
            self.cdu.go('ATIS')
            self.session.key(11)
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'ATIS PENDING')
            await self.drain()
            self.assertTrue(self.session.msg)
            record = self.link.history[-1]
            self.assertEqual(record['weather']['provider'], 'ATIS.GURU')
            self.assertEqual(record['weather']['retrieved_at'], NOW.isoformat())
            self.assertIn('\n', record['body'])
            self.assertEqual(self.requests, [])
            self.session.key(12)
            self.assertIn('D-ATIS', frame(self.session))
            self.assertNotIn('SERVER', frame(self.session))
            self.assertFalse(self.session.msg)
            self.cdu.go('ATIS')
            self.fixture.scenario = 'none'
            self.link.weather.cache.clear()
            self.session.key(11)
            await self.drain()
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'NO USABLE ATIS')
            self.assertNotIn('METAR>', frame(self.session))
            self.assertNotIn('SOURCES>', frame(self.session))
            self.cdu.scratch = 'KIND'
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'NO USABLE ATIS')
            row = json.loads(self.session.render())['Data'][-24:]
            self.assertEqual({cell[1] for cell in row if cell}, {'a'})
            self.session.key(71)
            self.assertEqual(frame(self.session).splitlines()[13].strip(), 'KIND')
            for code in (4, 9, 10):
                self.session.key(code)
                self.assertEqual(self.cdu.screen, 'ATIS')
            self.session.key(6)
            self.cdu.go('WEATHER')
            self.session.key(1)
            self.assertEqual(self.cdu.screen, 'METAR')
            self.assertEqual(self.requests, [])
            self.session.key(11)
            await self.drain()
            self.assertEqual(self.requests[-1], ('inforeq', 'metar EGLL'))
            self.assertEqual(self.link.history[-1]['weather']['product'], 'METAR')
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_delayed_result_cannot_cross_connection_epoch(self):
        started, release = asyncio.Event(), asyncio.Event()
        original = self.link.weather.providers[0].fetch

        async def stalled(*args, **kwargs):
            started.set()
            await release.wait()
            return await original(*args, **kwargs)

        self.link.weather.providers[0].fetch = stalled
        task = asyncio.create_task(self.link.run())
        try:
            self.assertEqual(self.link.submit('atis', Request('EGLL', 'AUTO', 'DEPARTURE')), '')
            async with asyncio.timeout(1):
                await started.wait()
            self.link.clear_connection()
            self.link.active, self.link.status = 'PGI42', 'CONNECTED'
            release.set()
            await self.drain()
            self.assertEqual(self.link.history, [])
            self.assertIsNone(self.link.weather.last_request)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_weather_failure_does_not_clear_shared_atc_or_loadsheet(self):
        task = asyncio.create_task(self.link.run())
        try:
            self.atc.state, self.atc.flight, self.atc.active = 'LOGON ACCEPTED', 'PGI42', True
            service = self.link.loadsheet
            service.status = 'REQUESTED'
            self.link.last_request = 0
            self.assertEqual(self.link.submit('weather', 'taf', 'EGLL'), '')
            await self.drain()
            self.assertEqual(self.link.active, 'PGI42')
            self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
            self.assertEqual(service.status, 'REQUESTED')
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_temporary_policy_and_mixed_shared_dispatch(self):
        task = asyncio.create_task(self.link.run())
        try:
            service = self.link.loadsheet
            service.identity = ('PGI42', 'live')
            service.status = 'REQUESTED'
            self.atc.peer = 'EGGX'
            self.atc.flight = 'PGI42'
            self.atc.state, self.atc.active = 'LOGON ACCEPTED', True
            self.cdu.go('ATIS')
            self.fixture.scenario = 'fallback'
            self.session.key(7)
            self.session.key(11)
            await self.drain()
            self.assertEqual(self.link.weather.last_request.policy, 'VATSIM')
            self.assertFalse(self.link.weather.outcome.reports)
            self.cdu.go('ATIS')
            self.fixture.scenario = 'international'
            self.session.key(11)
            await self.drain()
            self.link.receive([('EGGX', 'cpdlc', '/data2/20//NE/SIM MESSAGE'),
                               ('PACLD', 'telex', 'PAC LOAD CONTROL NO PAC FLIGHT FOUND FOR THIS CALLSIGN.'),
                               ('SIMDISP', 'telex', 'SIM DISPATCH')])
            self.assertEqual(self.atc.messages[-1].body, 'SIM MESSAGE')
            self.assertEqual(service.status, 'NO PAC FLIGHT FOUND')
            self.assertEqual(self.link.history[-3]['weather']['airport'], 'EGLL')
            self.assertEqual(self.link.history[-1]['body'], 'SIM DISPATCH')
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def test_weather_config_atomic_section_and_restart(self):
        self.link.clear_connection()
        path = self.root/'config.json'
        config = json.loads(path.read_text())
        config['weather'].update(policy='ATIS.INFO', report_type='BOTH', historical=True,
                                 warning_minutes=30, max_auto_minutes=90, allow_age_unverified_real_weather=True,
                                 providers={'atis_info': True, 'atis_guru': False})
        path.write_text(json.dumps(config))
        self.session.config()
        for code in (2, 10):
            self.session.key(code)
        self.assertIn('<REAL', frame(self.session))
        self.assertIn('DEP>', frame(self.session))
        self.assertNotIn('AGE', frame(self.session))
        for code in (1, 1, 7, 2, 11):
            self.session.key(code)
        self.assertIn('VERIFY WEATHER SAVE', frame(self.session))
        self.session.key(11)
        data = json.loads((self.root/'config.json').read_text())
        self.assertIn('RESTART REQUIRED', frame(self.session))
        self.assertEqual(data['weather']['policy'], 'VATSIM')
        self.assertEqual(data['weather']['report_type'], 'ARRIVAL')
        self.assertFalse(data['weather']['real_world_fallback'])
        self.assertTrue(data['weather']['private_extension'])
        self.assertEqual(data['airline']['preset'], 'pagani-air-cargo')
        self.assertEqual(data['weather']['providers'], {'atis_info': True, 'atis_guru': False})
        for obsolete in ('historical', 'warning_minutes', 'max_auto_minutes', 'allow_age_unverified_real_weather'):
            self.assertNotIn(obsolete, data['weather'])
        self.assertEqual(self.link.weather.settings.policy, 'AUTO')
