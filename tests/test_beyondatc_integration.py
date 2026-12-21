"""Replay the assessed interface through both application lanes without sockets."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from opencmu.core.session import Session
from opencmu.profiles.boeing_747 import BOEING_747
from opencmu.services.beyondatc import CONNECT, BeyondATCClient, BeyondATCLink, http_get
from opencmu.services.communications import Providers
from opencmu.services.departure_clearance import DepartureRequest, clearance_destination
from opencmu.services.hoppie import Link
from opencmu.services.simbrief import FlightPlan
from tools.build_page_atlas import text_rows

VECTORS = {item['id']: item for item in json.loads(
    (Path(__file__).parent / 'fixtures/beyondatc/exchanges.json').read_text())}


def acars_vector(kind, peer, packet='', response='ok'):
    query = {'from': 'LAB742', 'to': peer, 'type': kind}
    if packet:
        query['packet'] = packet
    return {'method': 'GET', 'path': CONNECT, 'query': query, 'status': 200, 'response': response}


def uplink(peer, minimum, reference, attribute, text):
    return acars_vector('poll', peer, response=f'ok {{{peer} cpdlc {{/data2/{minimum}/{reference}/{attribute}/{text}}}}}')


class Replay:
    def __init__(self):
        self.expected = []
        self.calls = []
        self.station = 'SERVER'
        self.station_available = True

    def __call__(self, path, query):
        self.calls.append((path, query))
        item = self.expected[0]
        vector = VECTORS[item] if isinstance(item, str) else item
        expected = vector['query'].copy()
        if query.get('type') == 'ping' and 'packet' in query and expected['type'] in ('cpdlc', 'telex'):
            assert query['packet'] == expected['to'].lower() and query['to'] == 'SERVER'
            return 200, 'ok {' + query['packet'] + '}' if self.station_available else 'ok'
        self.expected.pop(0)
        if 'packet' in expected:
            expected['packet'] = expected['packet'].lower()
        if expected.get('type') == 'poll':
            expected['to'] = self.station
        assert (path, query) == (vector['path'], expected), (path, query, vector.get('id'))
        if expected.get('type') == 'telex' or expected.get('packet', '').endswith('/request logon'):
            self.station = expected['to']
        return vector['status'], vector['response']


class BeyondATCTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.wire = Replay()
        self.hoppie_calls = []
        self.session = self.make_session(Providers(atc='beyondatc', datis='beyondatc', metar='beyondatc', taf='off'))
        self.cdu = self.session.cdu
        self.cdu.set_field('flight', 'LAB742')
        self.batc = self.session.batc_link
        self.atc = self.cdu.atc.service
        clock = iter(range(100, 10000, 5))
        self.batc.loop_time = lambda: next(clock)
        self.worker = asyncio.create_task(self.session.run_links())
        self.addAsyncCleanup(self.stop)

    def make_session(self, providers, **options):
        link = Link(lambda: None, root=self.root, credential='FIXTURE', exchange=self.hoppie)
        link.mode = 'live'
        return Session(lambda: None, link=link, communications=providers,
                       beyondatc_client=BeyondATCClient(self.wire), **options)

    def hoppie(self, key, flight, kind, peer, packet):
        self.hoppie_calls.append((key, flight, kind, peer, packet))
        return []

    async def stop(self):
        await self.session.close()
        self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)
        self.assertEqual(self.wire.expected, [])

    @staticmethod
    async def drain(link):
        async with asyncio.timeout(2):
            while link.busy:
                await asyncio.sleep(.001)

    async def connect(self, through_cdu=False):
        self.wire.expected.extend(('probe', 'poll_idle'))
        if through_cdu:
            self.session.select(1)
            self.session.key(5)
        else:
            self.assertEqual(self.batc.submit('connect', 'LAB742'), '')
        await self.drain(self.batc)
        self.assertEqual(self.batc.status, 'LINK READY')

    async def poll(self, vector):
        self.wire.expected.append(vector)
        self.assertEqual(self.batc.submit('poll'), '')
        await self.drain(self.batc)

    async def logon(self, through_cdu=False):
        self.wire.expected.append('logon_send')
        if through_cdu:
            self.cdu.scratch = 'XQAA'
            self.session.key(1)
            self.session.key(7)
            self.session.key(11)
            self.assertEqual(self.wire.expected, ['logon_send'])
            self.session.render()
            self.session.key(11)
        else:
            self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        self.assertEqual(self.atc.state, 'LOGON RELAYED')

    async def test_mixed_dialogue_review_and_contact(self):
        await self.connect(through_cdu=True)
        await self.logon(through_cdu=True)
        await self.poll('poll_wrong_logon_reference')
        await self.poll('poll_wrong_authority')
        self.assertFalse(self.atc.active)
        await self.poll('poll_logon')
        self.assertTrue(self.atc.active)
        self.assertIsNone(self.atc.prepare_request('SPEED', '250'))
        self.wire.expected.append('altitude_send')
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ALTITUDE', 'FL370')))
        await self.drain(self.batc)
        await self.poll('poll_batch')
        await self.poll('poll_batch')
        self.assertEqual(self.atc.duplicates, 2)
        message = self.atc.dialogues[94]
        self.assertFalse(self.atc.respond(message, 'WILCO'))
        self.cdu.atc.open(message)
        self.session.render()
        self.session.key(11)
        self.session.render()
        self.wire.expected.append('reply_send')
        self.session.key(11)
        await self.drain(self.batc)
        self.assertEqual(message.status, 'RELAYED')
        await self.poll('poll_contact')
        self.assertIsNone(self.atc.handoff)
        self.assertEqual(self.atc.current_authority, 'XQAA')
        self.assertIn('WILCO', self.atc.response_choices(self.atc.dialogues[96]))
        await self.poll('poll_type_telex')
        self.assertEqual(self.session.link.history, [])

        self.assertEqual(self.session.link.submit('connect', 'LAB742'), '')
        await self.drain(self.session.link)
        self.session.link.last_request = 0
        self.assertEqual(self.session.link.submit_telex('XQVA', 'COMPANY MESSAGE', 'aoc', lambda: None), '')
        await self.drain(self.session.link)
        self.assertEqual(self.hoppie_calls[-1], ('FIXTURE', 'LAB742', 'telex', 'XQVA', 'COMPANY MESSAGE'))
        self.session.link.receive([('XQAA', 'cpdlc', '/data2/98//WU/CONTACT XQBB 123.450')])
        self.assertEqual(len(self.session.link.dispatcher.held), 1)
        self.assertNotIn(98, self.atc.dialogues)
        self.assertEqual(self.session.link.submit('disconnect'), '')
        self.assertTrue(self.atc.active)

    async def test_captured_handover_requires_target_acceptance_and_retires_source(self):
        await self.connect()
        self.atc.next_min = 2
        self.wire.expected.append('direct_clearance_logon')
        self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        await self.poll('direct_clearance_logon_reply')
        source_session = self.atc.session_id
        self.wire.expected.append('direct_clearance_request')
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ROUTE', 'POROT')))
        await self.drain(self.batc)
        await self.poll('direct_clearance_correlated')
        old_request = self.atc.requests[3]
        draft = self.atc.prepare_request('ALTITUDE', 'FL350')
        self.assertIsNotNone(draft)

        await self.poll('handover_contact_captured')
        contact = self.atc.dialogues[181]
        self.assertIsNone(self.atc.handoff)
        self.assertTrue(self.atc.can_submit_request(draft))
        await self.poll('handover_untrusted')
        await self.poll('handover_wrong_attribute')
        self.assertIsNone(self.atc.handoff)
        await self.poll('handover_captured')
        self.assertEqual(self.atc.messages[-1].status, 'TRANSFER')
        await self.poll('handover_captured')
        self.assertEqual(self.atc.duplicates, 1)
        self.assertEqual(self.atc.current_authority, 'XQAA')
        self.assertEqual(self.atc.next_authority, 'XQBB')
        self.assertFalse(self.atc.submit_request(draft))
        self.assertEqual(self.atc.next_min, 4)

        self.session.select(1)
        self.cdu.atc.go('LOGON')
        self.session.key(8)
        self.assertEqual(self.atc.next_min, 4)
        rows = text_rows(json.loads(self.session.render())['Data'])
        self.assertIn('TUNED>', rows[4])
        self.assertIn('XQBB', rows[8])
        self.wire.expected.append('handover_logon_captured')
        self.session.key(8)
        await self.drain(self.batc)
        self.assertEqual(self.atc.current_authority, '')
        self.assertEqual(self.atc.state, 'LOGON RELAYED')
        self.assertEqual(self.atc.next_authority, 'XQBB')
        self.assertIn(old_request, self.atc.archive)
        self.assertEqual(old_request.status, 'ANSWERED')
        self.assertIn(contact, self.atc.archive)
        self.assertEqual(contact.status, 'STALE')
        self.assertEqual(self.atc.session_stations[source_session], 'XQAA')
        self.assertFalse(self.atc.respond(contact, 'WILCO'))

        await self.poll('handover_uncorrelated_target')
        self.assertEqual(self.atc.current_authority, '')
        self.assertFalse(self.atc.request_ready)
        await self.poll('handover_acceptance_captured')
        self.assertEqual(self.atc.current_authority, 'XQBB')
        self.assertEqual(self.atc.next_authority, '')
        self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
        self.assertEqual(self.atc.handoff.outcome, 'TRANSFER COMPLETE')
        self.assertEqual(self.atc.messages[-1].body, 'CURRENT ATC UNIT XQBB ANCHORAGE CONTROL')
        await self.poll('handover_old_authority_late')
        self.assertNotIn(191, self.atc.dialogues)
        self.assertFalse(self.atc.submit_request(draft))
        self.wire.expected.append('handover_new_request')
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ALTITUDE', 'FL350')))
        await self.drain(self.batc)
        self.assertEqual(self.atc.requests[5].status, 'PENDING')

    async def test_cancelling_batc_handover_requires_source_reconciliation(self):
        await self.connect()
        await self.logon()
        await self.poll('poll_logon')
        await self.poll('poll_management_handover')
        self.assertTrue(self.atc.cancel_handoff())
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertEqual(self.atc.current_authority, '')
        self.assertFalse(self.atc.request_ready)
        self.assertFalse(self.atc.confirm_handoff_tuned())
        self.assertEqual(self.atc.next_min, 2)

    async def test_transport_failure_is_uncertain_and_requires_reconciliation(self):
        await self.connect()
        self.wire.expected.append('send_http_failure')
        self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        self.assertTrue(self.atc.uncertain)
        self.assertFalse(self.atc.connect('XQAA', 'LAB742'))
        self.assertFalse(self.atc.request_ready)
        self.assertEqual(self.hoppie_calls, [])

    async def test_captured_direct_clearance_with_blank_mrn(self):
        # Reconstruct the poll envelope from the redacted Player.log queue fields.
        await self.connect()
        self.atc.next_min = 2  # MIN 1 was the ignored logon in the capture.
        self.wire.expected.append('direct_clearance_logon')
        self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        await self.poll('direct_clearance_logon_reply')
        self.wire.expected.append('direct_clearance_request')
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ROUTE', 'POROT')))
        await self.drain(self.batc)
        request = self.atc.requests[3]
        for vector in ('direct_clearance_before_logon', 'direct_clearance_uncorrelated', 'direct_clearance_other_fix'):
            await self.poll(vector)
            self.assertEqual(request.status, 'PENDING')
            self.assertEqual(self.atc.messages[-1].status, 'INFO')

        await self.poll('direct_clearance_correlated')
        reply = self.atc.messages[-1]
        self.assertEqual((request.status, reply.status), ('ANSWERED', 'CLEARED'))
        self.assertEqual(self.atc.wire_history[reply.ident], (57, None, 'NE', 'CLEARED DIRECT TO POROT'))
        self.assertIs(self.atc.related_message(reply), request)
        self.assertIs(self.atc.related_message(request), reply)
        self.assertFalse(reply.response_required)
        self.assertEqual(self.atc.response_choices(reply), ())
        self.assertTrue(self.atc.request_ready)
        self.assertTrue(self.atc.can_end)
        await self.poll('direct_clearance_correlated')
        self.assertEqual(self.atc.duplicates, 1)
        self.assertIs(self.atc.messages[-1], reply)
        self.wire.expected.append('direct_clearance_repeat_request')
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ROUTE', 'POROT')))
        await self.drain(self.batc)
        await self.poll('direct_clearance_late')
        self.assertEqual(self.atc.requests[4].status, 'PENDING')
        await self.poll('direct_clearance_competing')
        self.assertEqual(request.status, 'CONFLICT')
        self.assertEqual(self.atc.requests[4].status, 'STALE')
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')

    async def test_captured_contact_after_an_ignored_logon_keeps_authority(self):
        await self.connect()
        await self.logon()
        self.atc.connection_reset()
        self.assertTrue(self.atc.confirm_peer_closed())
        self.wire.expected.append('direct_clearance_logon')
        self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        await self.poll('direct_clearance_logon_reply')
        session_id = self.atc.session_id
        self.wire.expected.append('direct_clearance_request')
        self.assertTrue(self.atc.submit_request(self.atc.prepare_request('ROUTE', 'POROT')))
        await self.drain(self.batc)
        await self.poll('direct_clearance_correlated')
        self.assertEqual(self.atc.requests[3].status, 'ANSWERED')

        await self.poll('contact_before_acceptance')
        self.assertEqual(self.atc.messages[-1].status, 'UNSUPPORTED')
        self.session.select(1)
        for vector, min_id, label, response in (
            ('contact_same_unit_captured', 76, 'FREQ CHANGE', 'contact_same_unit_wilco'),
            ('contact_other_unit', 77, 'OTHER ATS UNIT', 'contact_other_unit_wilco'),
        ):
            await self.poll(vector)
            message = self.atc.dialogues[min_id]
            self.assertEqual(self.atc.wire_history[message.ident][:3], (min_id, None, 'WU'))
            self.assertEqual(self.atc.response_choices(message), ('WILCO', 'UNABLE'))
            self.assertFalse(self.atc.respond(message, 'WILCO'))
            self.cdu.atc.open(message)
            self.session.render()
            self.session.key(11)
            self.assertEqual(self.cdu.atc.screen, 'VERIFY RESPONSE')
            frame = text_rows(json.loads(self.session.render())['Data'])
            self.assertIn(label, frame[8])
            self.wire.expected.append(response)
            self.session.key(11)
            await self.drain(self.batc)
            self.assertEqual(message.status, 'RELAYED')
            self.assertEqual(self.atc.state, 'LOGON ACCEPTED')
            self.assertEqual(self.atc.session_id, session_id)
            self.assertEqual(self.atc.current_authority, 'XQAA')
            self.assertEqual(self.atc.next_authority, '')

    async def test_unreferenced_contact_stays_inert_on_return_to_accepted_unit(self):
        await self.connect()
        await self.logon()
        await self.poll('poll_logon')
        self.atc.connection_reset()
        self.assertTrue(self.atc.confirm_peer_closed())
        self.wire.expected.append('direct_clearance_logon')
        self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        await self.poll('direct_clearance_logon_reply')
        await self.poll('contact_same_unit_captured')
        self.assertEqual(self.atc.messages[-1].status, 'UNSUPPORTED')
        self.assertFalse(self.atc.messages[-1].response_required)

    async def test_direct_to_and_manual_close_on_747(self):
        session = self.make_session(Providers(atc='beyondatc'), presentation=BOEING_747)
        session.cdu.set_field('flight', 'LAB742')
        link = session.batc_link
        atc = session.cdu.atc.service
        clock = iter(range(100, 10000, 5))
        link.loop_time = lambda: next(clock)
        task = asyncio.create_task(session.run_links())
        try:
            session.select(1)
            session.cdu.atc.go('LOGON')
            self.wire.expected.extend(('probe', 'poll_idle'))
            session.key(5)
            await self.drain(link)
            self.wire.expected.extend(('logon_send', 'poll_logon'))
            self.assertTrue(atc.connect('XQAA', 'LAB742'))
            await self.drain(link)
            self.assertEqual(link.submit('poll'), '')
            await self.drain(link)
            atc.next_min = 4  # Continue the numbered wire fixture.
            self.wire.expected.extend(('direct_send', 'poll_direct_denied', 'end_send'))
            self.assertTrue(atc.submit_request(atc.prepare_request('ROUTE', 'ZYLAB')))
            await self.drain(link)
            self.assertEqual(link.submit('poll'), '')
            await self.drain(link)
            self.assertEqual(atc.requests[4].status, 'UNABLE')
            self.assertTrue(atc.disconnect())
            await self.drain(link)
            self.assertEqual(atc.state, 'END RELAYED')
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await session.close()

    async def test_weather_without_connection_and_direction_selection(self):
        self.cdu.set_field('origin', 'XQZZ')
        self.wire.expected.append('metar')
        self.assertTrue(self.cdu.act('weather', 'metar', 'XQZZ'))
        await self.cdu.selected_weather.task
        self.assertEqual(self.cdu.messages()[0]['weather']['provider'], 'BEYONDATC')
        self.assertEqual(self.cdu.messages()[0]['weather']['reported_time'], '201200Z')
        self.wire.expected.append('atis')
        self.assertTrue(self.cdu.act('atis', self.cdu.atis.request(self.cdu)))
        await self.cdu.selected_weather.task
        self.assertEqual(self.cdu.selected_weather.atis.outcome.status, 'ATIS RECEIVED')
        self.cdu.atis.report_type = 'ARRIVAL'
        self.wire.expected.append('atis')
        self.assertTrue(self.cdu.act('atis', self.cdu.atis.request(self.cdu)))
        await self.cdu.selected_weather.task
        self.assertEqual(self.cdu.messages()[0]['weather']['type'], 'COMBINED')
        self.wire.expected.append('metar_wrong_station')
        self.assertTrue(self.cdu.act('weather', 'metar', 'XQZZ'))
        await self.cdu.selected_weather.task
        self.assertEqual(self.cdu.notice, 'MALFORMED')
        self.assertEqual(len(self.cdu.messages()), 3)
        self.assertFalse(self.cdu.act('weather', 'taf', 'XQZZ'))
        self.assertEqual(self.hoppie_calls, [])
        self.assertEqual(self.batc.active, '')

    async def test_station_probe_rejects_unknown_station_without_transmitting(self):
        await self.connect()
        self.wire.station_available = False
        self.wire.expected.append('logon_send')
        self.assertTrue(self.atc.connect('XQAA', 'LAB742'))
        await self.drain(self.batc)
        self.assertEqual(self.wire.expected.pop(), 'logon_send')
        self.assertEqual(self.atc.state, 'LOGON REJECTED')
        self.assertEqual(self.atc.error, 'STATION UNAVAILABLE')
        self.assertFalse(any(query.get('type') == 'cpdlc' for _, query in self.wire.calls))
        self.cdu.set_field('origin', 'XQAA')
        self.assertFalse(self.atc.can_logon('XQAA', 'LAB742'))

    async def test_unsolicited_altitude_reply_and_service_end(self):
        await self.connect()
        await self.logon()
        await self.poll('poll_logon')
        await self.poll(uplink('XQAA', 93, '', 'WU', 'DESCEND TO AND MAINTAIN FL240'))
        msg = self.atc.dialogues[93]
        self.assertEqual(self.atc.response_choices(msg), ('WILCO', 'UNABLE'))
        self.assertFalse(self.atc.respond(msg, 'WILCO'))
        self.atc.mark_read(msg)
        self.wire.expected.append(acars_vector('cpdlc', 'XQAA', '/data2/2/93/N/WILCO'))
        self.assertTrue(self.atc.respond(msg, 'WILCO'))
        await self.drain(self.batc)
        await self.poll(uplink('XQAA', 94, '', 'NE', 'END SERVICE'))
        self.assertEqual(self.atc.state, 'PEER CLOSED')
        self.assertFalse(self.atc.request_ready)

    def set_departure(self):
        self.cdu.set_field('origin', 'XQAA')
        self.cdu.set_field('destination', 'XQZZ')
        return DepartureRequest('LAB742', 'XQAA', 'XQZZ', 'B763', 'G7', 'Q')

    async def test_cdu_conventional_pdc_review_and_confirmation(self):
        request = self.set_departure()
        self.wire.station = request.origin
        await self.connect()
        self.cdu.flight_pages.adopted = FlightPlan({'aircraft': request.aircraft})
        self.session.select(1)
        self.session.key(3)
        self.assertEqual(self.cdu.atc.departure.aircraft, 'B763')
        for layout in (self.cdu.atc.layout, BOEING_747.atc):
            self.cdu.atc.layout = layout
            self.assertIn('DEPARTURE CLEARANCE', text_rows(json.loads(self.session.render())['Data'])[0])
        self.cdu.scratch = request.stand
        self.session.key(2)
        self.cdu.scratch = request.atis
        self.session.key(3)
        self.session.key(11)
        self.session.key(11)
        self.assertIsNone(self.atc.pdc)
        self.session.render()
        self.wire.expected.append(acars_vector('telex', request.origin, request.packet))
        self.session.key(11)
        await self.drain(self.batc)
        self.assertEqual(self.atc.pdc.status, 'WAIT CLEARANCE')
        await self.poll(uplink(request.origin, 501, '9', 'WU',
                               'CLRD TO @XQZZ@ RWY @24@ EXPECT VECTORS AFTER DEP CLB @5000FT@ '
                               'SQUAWK @3456@. ATIS Q WHEN RDY CALL 126.75 IF UNABLE REVERT TO VOICE'))
        message = self.atc.pdc.message
        self.assertIsNotNone(message)
        self.assertFalse(self.atc.respond(message, 'WILCO'))
        self.session.key(7)
        for index in range(len(self.cdu.atc.body_pages())):
            self.session.render()
            if index + 1 < len(self.cdu.atc.body_pages()):
                self.session.key(29)
        self.session.key(11)
        self.assertEqual(self.cdu.atc.screen, 'VERIFY RESPONSE')
        self.session.render()
        self.wire.expected.append(acars_vector('cpdlc', request.origin, '/data2/1/501/N/WILCO'))
        self.session.key(11)
        await self.drain(self.batc)
        self.assertEqual(self.atc.pdc.status, 'WAIT CONFIRM')
        await self.poll(uplink(request.origin, 502, '80', 'NE',
                               'FSM 1311 270326 XQAA LAB742 CDA RECEIVED CLEARANCE CONFIRMED'))
        self.assertEqual(self.atc.pdc.status, 'WAIT CONFIRM')
        await self.poll(uplink(request.origin, 503, '1', 'NE',
                               'FSM 1312 270326 XQAA LAB742 CDA RECEIVED CLEARANCE CONFIRMED'))
        self.assertEqual(self.atc.pdc.status, 'CONFIRMED')
        self.assertFalse(self.atc.active)

    async def test_kusa_auto_dcl_unable_and_voice_fallback(self):
        request = self.set_departure()
        self.wire.station = request.origin
        await self.connect()
        self.wire.expected.append(acars_vector('cpdlc', 'KUSA', '/data2/1//Y/REQUEST LOGON'))
        self.assertTrue(self.atc.connect('KUSA', 'LAB742'))
        await self.drain(self.batc)
        await self.poll(uplink('KUSA', 32, '1', 'NE', 'LOGON ACCEPTED'))
        await self.poll(uplink(request.origin, 91, '', 'WU',
                               'PRE DEPARTURE CLEARANCE CLEARED TO @XQZZ@ AIRPORT @FIKIX3@ '
                               'THEN AS FILED MAINTAIN @6000@FT EXPECT FL@320@ 10 MIN AFT DP. '
                               'DPFREQ @121.925@ SQUAWK @4132@'))
        message = self.atc.pdc.message
        self.atc.mark_read(message)
        self.wire.expected.append(acars_vector('cpdlc', request.origin, '/data2/2/91/N/UNABLE'))
        self.assertTrue(self.atc.respond(message, 'UNABLE'))
        await self.drain(self.batc)
        await self.poll(uplink(request.origin, 92, '2', 'NE', 'REVERT TO VOICE'))
        self.assertEqual(self.atc.pdc.status, 'VOICE ADVISED')
        self.assertEqual(self.atc.current_authority, 'KUSA')
        self.assertFalse(any(query.get('type') == 'telex' for _, query in self.wire.calls))

    async def test_pdc_rejection_releases_local_departure_dialogue(self):
        request = self.set_departure()
        self.wire.station = request.origin
        await self.connect()
        self.wire.expected.append(acars_vector('telex', request.origin, request.packet))
        self.assertTrue(self.atc.start_pdc(request))
        await self.drain(self.batc)
        await self.poll(uplink(request.origin, 510, '', 'NE',
                               'FSM 1350 270326 XQAA LAB742 RCD REJECTED - INVALID AC TYPE'))
        self.assertEqual(self.atc.pdc.status, 'REJECTED / USE VOICE')
        self.assertFalse(self.atc.locked)

    def test_sid_and_vector_recognition(self):
        for text in ('CLRD TO XQZZ RWY 24L DEP FIX2 INIT CLB 5000FT SQUAWK 3456',
                     'CLR TO XQZZ RWY 24L DEP FIX2 CLB 5000FT DPFREQ 123.95 SQUAWK 3456',
                     'CLR TO XQZZ RWY 24L EXPECT VECTORS AFTER DEP CLB 5000FT DPFREQ 123.95 SQUAWK 3456'):
            self.assertEqual(clearance_destination(text, False), 'XQZZ')

    def test_provider_poll_interval_and_backoff(self):
        link = BeyondATCLink(lambda: None, self.wire, poll_seconds=7)
        with patch('opencmu.services.beyondatc.monotonic', return_value=100):
            link.schedule_poll()
            self.assertEqual(link.next_poll, 107)
            link.poll_failures = 2
            link.schedule_poll()
            self.assertEqual(link.next_poll, 128)
        self.assertEqual(self.batc.poll_seconds, 5)

    async def test_beyondatc_weather_statuses_and_airport_scope(self):
        self.set_departure()
        before = len(self.wire.calls)
        self.assertFalse(self.cdu.act('weather', 'metar', 'XQYY'))
        self.assertEqual(self.cdu.notice, 'AIRPORT UNAVAILABLE')
        self.assertEqual(len(self.wire.calls), before)
        for status, notice in ((204, 'NO DATA'), (400, 'INVALID AIRPORT'), (404, 'AIRPORT UNAVAILABLE')):
            self.wire.expected.append({'path': '/acars/metar/XQAA', 'query': {},
                                       'status': status, 'response': ''})
            self.assertTrue(self.cdu.act('weather', 'metar', 'XQAA'))
            await self.cdu.selected_weather.task
            self.assertEqual(self.cdu.notice, notice)
        self.assertEqual(self.cdu.messages(), [])

    async def test_documented_logoff_inbound_is_terminal_without_reply(self):
        await self.connect()
        await self.logon()
        await self.poll('poll_logon')
        await self.poll(uplink('XQAA', 95, '', 'NE', 'LOGOFF'))
        self.assertEqual(self.atc.state, 'PEER CLOSED')
        self.assertEqual(self.atc.messages[-1].status, 'INFO')
        self.assertFalse(self.atc.messages[-1].response_required)

    async def test_weather_only_and_disabled_roles(self):
        session = self.make_session(Providers(atc='off', aoc='off', metar='beyondatc', datis='off', taf='off'))
        self.assertIsNone(session.batc_link)
        self.assertFalse(session.cdu.atc.service.connect('DEMO', 'LAB742'))
        self.assertEqual(session.link.submit('connect', 'LAB742'), 'HOPPIE DISABLED')
        self.assertEqual(session.link.submit_telex('XQVA', 'MESSAGE', 'aoc', lambda: None), 'AOC DISABLED')
        session.cdu.set_field('flight', 'LAB742')
        self.wire.expected.append('metar')
        self.assertTrue(session.cdu.act('weather', 'metar', 'XQZZ'))
        await session.cdu.selected_weather.task
        self.assertEqual(session.cdu.messages()[0]['weather']['provider'], 'BEYONDATC')

    def test_http_exchange_uses_loopback_without_redirect(self):
        with patch('opencmu.services.beyondatc.HTTPConnection') as factory:
            connection = factory.return_value
            connection.getresponse.return_value.__enter__.return_value.status = 302
            self.assertEqual(http_get('/acars/atis/XQZZ', {}), (302, ''))
            factory.assert_called_once_with('localhost', 57698, timeout=10)
            connection.request.assert_called_once_with('GET', '/acars/atis/XQZZ', headers={'Accept': 'text/plain'})
            connection.close.assert_called_once()

    def test_invalid_explicit_choices_fail_closed_by_role(self):
        providers = Providers.load({'communications': {
            'atc': 'invalid', 'weather': {'metar': 'beyondatc', 'taf': 'beyondatc'}}})
        self.assertEqual(providers, Providers(atc='off', metar='beyondatc', taf='off'))
