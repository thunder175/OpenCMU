"""Booking and company printer regressions for the opt-in PAC adapter."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opencmu.core.session import Session
from opencmu.profiles.registry import PROFILES
from opencmu.services.communications import Providers
from opencmu.services.flight_store import decode, encode
from opencmu.services.hoppie import Link
from opencmu.services.pac import HELLO, PAC, PACClient, REVOKE, TOKEN, server_origin


def hello(key=1720000000.5):
    return {
        'airline': 'Pagani Air Cargo', 'pilot': {'id': 'PAC9901'}, 'notams': ['Ramp open'],
        'booking': {
            'requested_at': key, 'flight_number': 'PAC1022', 'aircraft': 'B733F',
            'airframe': 'NTEST', 'asset_id': 'ASSET7', 'communications_transport': 'native',
            'mission': {'origin': {'icao': 'KCVG'}, 'destination': {'icao': 'KCLT'}, 'soc': {'id': 'SECTOR7'}},
            'dispatch': {'release_no': 'PAC-1234', 'cargo': 'Test parcels', 'weights': {'payload_lbs': 20000},
                         'shipments': [{'shipment_id': 'SHIPMENT7'}, {'awb': 'FIXTURE-AWB'}]},
            'ofp': {'callsign': 'PGI1022', 'origin': {'icao': 'KCVG'}, 'destination': {'icao': 'KCLT'},
                    'route': 'ABC J1 DEF', 'block_fuel_lbs': 30000},
            'uplinks': [{'id': 'load001', 'kind': 'loadsheet', 'at': key, 'from': 'PACLD',
                         'title': 'LOADSHEET ED 1', 'text': 'PAYLOAD 20000 LB'}],
        },
    }


class PACWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'config.json').write_text(json.dumps({
            'va_reporting': {'provider': 'pac', 'server': 'https://invalid.example'},
        }))
        self.state = hello()

    def session(self, profile, aoc='pac'):
        def unexpected(*args):
            raise AssertionError('Unexpected Hoppie request')
        session = Session(lambda: None, profile_root=self.root, record_root=self.root,
                          presentation=profile, external_weather=False,
                          link=Link(lambda: None, root=self.root, exchange=unexpected),
                          communications=Providers(atc='off', aoc=aoc, metar='off', datis='off', taf='off'))
        self.addAsyncCleanup(session.close)
        return session

    def receive(self, session):
        from opencmu.services.pac import parse_hello
        session.va.receive(*parse_hello(session.va.client.server, 'PAC9901', self.state))

    async def test_both_layouts_adopt_confirmed_booking_into_durable_local_log(self):
        for profile in PROFILES.values():
            with self.subTest(profile=profile.identifier):
                session = self.session(profile)
                self.receive(session)
                cdu = session.cdu
                session.select(2)
                cdu.go('INIT')
                session.render()
                session.key(10)
                session.render()
                session.key(11)
                self.assertIsNone(session.lifecycle.record)
                session.key(11)
                leg = session.lifecycle.record
                self.assertEqual((leg.flight, leg.origin, leg.destination), ('PGI1022', 'KCVG', 'KCLT'))
                self.assertEqual(leg.va_booking, session.va.booking.identity)
                self.assertEqual(leg.va_booking.manifest, ('FIXTURE-AWB', 'SHIPMENT7'))
                self.assertEqual(decode(encode(leg)), leg)
                self.assertEqual(session.flight.adopted.get('block_fuel'), '30000')
                session.cdu.go('INBOX')
                session.render()
                session.key(7)
                self.assertEqual(cdu.selected['event_id'], 'load001')
                self.assertEqual(cdu.reply_address(), '')
                self.receive(session)
                self.assertFalse(session.msg)
                self.state = hello(1720000001.5)
                self.receive(session)
                self.assertEqual(cdu.message_pages(), [['PAC BOOKING UNAVAILABLE']])
                self.assertFalse(session.msg)
                await session.close()
                (self.root / 'current_flight.json').unlink()
                self.state = hello()

    async def test_replacement_between_review_and_confirm_requires_fresh_confirmation(self):
        session = self.session(next(iter(PROFILES.values())))
        self.receive(session)
        session.select(2)
        session.cdu.go('INIT')
        session.key(10)
        session.render()
        session.key(11)
        self.state = hello(1720000001.5)
        self.receive(session)
        session.key(11)
        self.assertIsNone(session.lifecycle.record)
        self.assertEqual(session.cdu.notice, 'PAC BOOKING CHANGED')
        session.render()
        session.key(11)
        self.assertIsNone(session.lifecycle.record)

    async def test_company_preferences_independently_gate_native_inbox(self):
        session = self.session(next(iter(PROFILES.values())), aoc='hoppie')
        self.receive(session)
        booking = session.va.booking
        session.lifecycle.start('PGI1022', 'KCVG', 'KCLT', va_booking=booking.identity)
        for field, value in zip(('flight', 'origin', 'destination'), ('PGI1022', 'KCVG', 'KCLT')):
            session.cdu.set_field(field, value)
        self.assertFalse(session.cdu.pac_messages())
        session.apply_providers(replace(session.communications, aoc='pac'))
        self.assertEqual(len(session.cdu.pac_messages()), 1)
        self.state['booking']['communications_override'] = 'hoppie'
        self.receive(session)
        self.assertFalse(session.cdu.pac_messages())

    async def test_recovered_leg_requires_original_booking_to_restore(self):
        profile = next(iter(PROFILES.values()))
        first = self.session(profile)
        self.receive(first)
        binding = first.va.booking.identity
        first.lifecycle.start('PGI1022', 'KCVG', 'KCLT', va_booking=binding)
        identifier = first.lifecycle.record.identifier
        await first.close()

        second = self.session(profile)
        second.select(2)
        second.cdu.go('INIT')
        self.state = hello(1720000001.5)
        self.receive(second)
        second.key(10)
        second.render()
        second.key(11)
        self.assertEqual(second.cdu.notice, 'FINISH CURRENT LEG')
        self.assertEqual(second.cdu.fields['flight'], '')
        self.state = hello()
        self.receive(second)
        second.render()
        second.key(11)
        second.key(11)
        self.assertEqual(second.lifecycle.record.identifier, identifier)
        self.assertTrue(second.lifecycle.suspended)
        self.assertEqual(second.cdu.fields['flight'], 'PGI1022')

    async def test_sign_in_refresh_and_disconnect_use_only_desktop_auth_and_reads(self):
        calls = []
        view = self.state

        class Client:
            server = 'https://invalid.example'

            def request(self, path, *, token='', body=None):
                calls.append((path, token, bool(body)))
                if path == TOKEN:
                    return {'pilot': view['pilot'], 'token': 'pac_synthetic'}
                if path == HELLO:
                    return view
                return {'ok': True}

        ready = asyncio.Event()
        provider = PAC(Client(), ready.set)
        self.addAsyncCleanup(provider.close)
        self.assertEqual(provider.connect('pac9901', 'synthetic'), '')
        for _ in range(5):
            if provider.booking:
                break
            ready.clear()
            await asyncio.wait_for(ready.wait(), 2)
        self.assertIsNotNone(provider.booking)
        await provider.close()
        self.assertIsNone(provider.booking)
        self.assertEqual(calls, [(TOKEN, '', True), (HELLO, 'pac_synthetic', False),
                                 (REVOKE, 'pac_synthetic', False)])

    async def test_invalid_credentials_clear_identity_and_stop_polling(self):
        class Client:
            server = 'https://invalid.example'

            def request(self, path, **kwargs):
                if path != TOKEN:
                    raise AssertionError(path)
                raise urllib.error.HTTPError(path, 401, '', {}, None)

        provider = PAC(Client(), lambda: None)
        self.assertEqual(provider.connect('PAC9901', 'bad'), '')
        await asyncio.wait_for(provider.task, 2)
        self.assertEqual(provider.status, 'PAC AUTH FAILED')
        self.assertFalse(provider.messages(None))


class PACTransportTests(unittest.TestCase):
    def test_plaintext_is_loopback_only(self):
        self.assertEqual(server_origin('https://PAC.example:443/'), 'https://pac.example')
        for address in ('http://pac.example', 'https://pilot@pac.example', 'https://pac.example/a',
                        'https://pac.example/?token=bad', 'https://pac.example/#', 'https://pac.example\\x'):
            with self.subTest(address=address), self.assertRaises(ValueError):
                server_origin(address)

    def test_redirect_cannot_relay_credentials_or_password(self):
        paths = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                paths.append(self.path)
                self.send_response(307)
                self.send_header('Location', '/unexpected')
                self.end_headers()

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                client = PACClient(f'http://127.0.0.1:{server.server_port}', Path('.'))
                with self.assertRaises(urllib.error.HTTPError) as error:
                    client.request(TOKEN, body={'password': 'synthetic'})
                self.assertEqual(error.exception.code, 307)
                error.exception.close()
                self.assertEqual(paths, [TOKEN])
            finally:
                server.shutdown()
                worker.join()
