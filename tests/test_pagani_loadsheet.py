from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from opencmu.services.airline import AirlineProfile, Loadsheet
from opencmu.services.loadsheet.comparison import associate, compare
from opencmu.services.loadsheet.pagani import parse
from opencmu.services.simbrief import FlightPlan
from tests import test_airline

RAW = Path(__file__).with_name('fixtures').joinpath('pagani_loadsheet.txt').read_text()
FLIGHT = {'flight': 'PAC42', 'origin': 'KJFK', 'destination': 'KORD'}


class ParserTests(unittest.TestCase):
    def test_complete_and_wrapped_fields(self):
        result = parse(RAW.replace(' MAX 250000', '\n    MAX\n250000').replace('ITEMS SEE', 'ITEMS\nSEE'))
        self.assertEqual(result.status, 'RECOGNIZED')
        sheet = result.sheet
        self.assertEqual((sheet.issue, sheet.edition, sheet.date), ('1432Z', 3, '06DEC'))
        self.assertEqual((sheet.aircraft, sheet.registration), ('B763', 'N000SIM'))
        self.assertEqual(sheet.numbers['MAX ZFW'], 250000)
        self.assertEqual(sheet.numbers['SUPY'], 2)
        self.assertEqual(sheet.reported['DG'], '2 ITEMS SEE NOTOC')
        self.assertEqual(sheet.reported['CG STATUS'], 'WITHIN LIMITS')
        self.assertEqual(sheet.reported['TRIM'], '4.5U')
        self.assertEqual(sheet.units, 'LB')

    def test_optional_missing_and_invalid(self):
        self.assertEqual(parse(RAW.replace('SUPY 2\n', '').replace('TRIM 4.5U\n', '')).status, 'RECOGNIZED')
        for value in ('----', 'INVALID', '-42'):
            result = parse(RAW.replace('TOF 40000', 'TOF ' + value))
            self.assertEqual(result.status, 'INCOMPLETE')
            self.assertNotIn('TOF', result.sheet.numbers)
        self.assertEqual(parse('random TELEX').status, 'UNSUPPORTED FORMAT')
        self.assertEqual(parse('PAC LOAD CONTROL\nNO PAC FLIGHT FOUND FOR\nTHIS CALLSIGN.').status, 'NO PAC FLIGHT FOUND')

    def test_association_and_equivalent_unit_comparison(self):
        sheet = parse(RAW).sheet
        self.assertEqual(associate(sheet, {**FLIGHT, 'flight': 'PAC43'}), 'FLIGHT MISMATCH')
        self.assertEqual(associate(sheet, {**FLIGHT, 'destination': 'KLAX'}), 'FLIGHT MISMATCH')
        self.assertEqual(associate(sheet, FLIGHT, FlightPlan({'aircraft': 'B752'})), 'FLIGHT MISMATCH')
        self.assertEqual(associate(sheet, FLIGHT, FlightPlan({'registration': 'N999'})), 'FLIGHT MISMATCH')
        plan = FlightPlan({**FLIGHT, 'units': 'KGS', 'payload': '18143.6948',
                           'trip_fuel': '12700', 'block_fuel': '19500', 'est_tow': '110000'})
        reason, differences = compare(sheet, plan, FLIGHT)
        self.assertEqual(reason, '')
        values = {item.field: item for item in differences}
        self.assertEqual(values['PAYLOAD'].difference, Decimal(0))
        self.assertEqual(values['PAYLOAD'].ofp_units, 'KG')
        self.assertIn('TIF', values)
        self.assertNotIn('TOF', values)
        self.assertEqual(compare(sheet, None, FLIGHT)[0], 'NO CURRENT OFP')

    def test_issue_date_time_and_advisory_age(self):
        received = datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc)
        year_end = RAW.replace('1432Z', '2359Z').replace('06DEC', '31DEC')
        self.assertEqual(parse(year_end, received_at=received).warnings, ())
        for date in ('00DEC', '31APR', '15XYZ'):
            self.assertIn('INVALID ISSUE DATE', parse(RAW.replace('06DEC', date)).issues)
        for time in ('2400Z', '1460Z'):
            self.assertIn('INVALID ISSUE TIME', parse(RAW.replace('1432Z', time)).issues)
        self.assertEqual(parse(RAW.replace('06DEC', '29FEB')).status, 'RECOGNIZED')
        self.assertEqual(parse(RAW, received_at=received).warnings, ('CHECK ISSUE AGE',))
        future = RAW.replace('06DEC', '01JAN').replace('1432Z', '0021Z')
        self.assertEqual(parse(future, received_at=received).warnings, ('CHECK ISSUE AGE',))
        self.assertEqual(parse(future.replace('0021Z', '0020Z'), received_at=received).warnings, ())

    def test_ambiguous_aircraft_is_preserved_without_guessing(self):
        for label in ('BOEING 767 300 FREIGHTER', 'B763 FREIGHTER'):
            result = parse(RAW.replace('B763 N000SIM', label))
            self.assertEqual(result.sheet.aircraft_id, label)
            self.assertEqual((result.sheet.aircraft, result.sheet.registration), ('', ''))
            self.assertEqual(associate(result.sheet, FLIGHT, FlightPlan({'aircraft': 'B763'})), '')

    def test_generic_profile_retains_raw_confirm(self):
        service = Loadsheet(AirlineProfile('Example', 'MOCK', 'REQ', '', '', ''))
        service.status = 'REQUESTED'
        service.observe({'peer': 'MOCK', 'owner': 'TEST', 'body': RAW})
        self.assertTrue(service.confirm(service.candidate))
        self.assertIsNone(service.latest_reply_edition)


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = test_airline.AirlineTests.asyncSetUp
    stop_link = test_airline.AirlineTests.stop_link
    wait = test_airline.AirlineTests.wait

    def frame(self):
        return ''.join(cell[0] if cell else ' ' for cell in json.loads(self.cdu.render())['Data'])

    def accept_displayed(self):
        self.frame()
        for _ in range(self.cdu.pac_pages.pages(self.cdu) - 1):
            self.cdu.key(29)
            self.frame()
        self.cdu.key(11)
        self.assertIn('ACCEPT>', self.frame())
        self.cdu.key(11)

    async def begin_request(self):
        self.cdu.fields.update(FLIGHT)
        self.cdu.key(7)
        self.cdu.key(7)
        await self.wait()
        return self.link.loadsheet

    def receive_edition(self, edition, raw=RAW):
        self.link.receive([('PACLD', 'TELEX', raw.replace('EDNO 3', f'EDNO {edition}'))])

    async def test_snapshot_prevents_shift_and_rejects_evicted_selection(self):
        service = await self.begin_request()
        self.receive_edition(3)
        self.cdu.key(9)
        self.assertIn('PAC42 E3', self.frame())
        self.receive_edition(4)
        self.cdu.key(7)
        self.assertEqual(self.cdu.pac_pages.entry.result.sheet.edition, 3)
        self.cdu.back()
        self.assertIn('PAC42 E4', self.frame())
        with patch('opencmu.services.airline.MAX_EDITIONS', 2):
            self.receive_edition(5)
            self.receive_edition(6)
        self.assertEqual(len(service.editions), 2)
        self.cdu.key(7)
        self.assertEqual(self.cdu.screen, 'PAC EDITIONS')
        self.assertEqual(self.cdu.notice, 'EDITION NO LONGER LISTED')

    async def test_all_summary_pages_must_render_then_review_and_accept(self):
        service = await self.begin_request()
        self.receive_edition(3, RAW.replace('B763 N000SIM', 'BOEING 767 300 FREIGHTER MODEL 1'))
        self.cdu.key(8)
        self.assertIn('BOEING 767', self.frame())
        for _ in range(self.cdu.pac_pages.pages(self.cdu) - 1):
            self.cdu.key(29)
        self.assertNotIn('REVIEWED>', self.frame())
        self.cdu.key(11)
        self.assertIsNone(service.accepted)
        self.assertFalse(service.latest_reply_edition.reviewed)
        while self.cdu.page:
            self.cdu.key(28)
            self.frame()
        self.assertIn('REVIEWED>', self.frame())
        self.cdu.key(11)
        self.cdu.key(11)
        self.assertIsNone(service.accepted)
        self.assertIn('ACCEPT>', self.frame())
        self.cdu.key(11)
        self.assertIs(service.accepted, service.latest_reply_edition)

    async def test_conflict_before_acceptance_revokes_rendered_action(self):
        service = await self.begin_request()
        self.receive_edition(3)
        self.cdu.key(8)
        self.frame()
        for _ in range(self.cdu.pac_pages.pages(self.cdu) - 1):
            self.cdu.key(29)
            self.frame()
        self.cdu.key(11)
        self.assertIn('ACCEPT>', self.frame())
        self.receive_edition(3, RAW.replace('TOF 40000', 'TOF 41000'))
        self.cdu.key(11)
        self.assertIsNone(service.accepted)
        self.assertIn('EDITION CONFLICT', self.frame())

    async def test_independent_reply_status_and_bounded_edition_retention(self):
        service = await self.begin_request()
        self.receive_edition(3)
        self.cdu.key(8)
        self.accept_displayed()
        accepted = service.accepted
        self.cdu.back()
        self.receive_edition(4)
        self.receive_edition(5, RAW.replace('TOF 40000', 'TOF ----'))
        self.assertEqual(service.latest_valid(FLIGHT, None).result.sheet.edition, 4)
        self.assertIn('EDNO 5', service.latest_received['body'])
        self.assertEqual(service.reply_status, 'INCOMPLETE')
        self.assertIn('LATEST VALID E4', self.frame())
        self.receive_edition(4, RAW.replace('TOF 40000', 'TOF 41000'))
        self.assertEqual(service.reply_status, 'EDITION CONFLICT')
        self.assertIs(service.latest_valid(FLIGHT, None), accepted)
        self.receive_edition(6, RAW.replace('KORD', 'KLAX'))
        self.assertIs(service.latest_valid(FLIGHT, None), accepted)
        self.link.receive([('PACLD', 'TELEX', 'PAC LOAD CONTROL NO PAC FLIGHT FOUND FOR THIS CALLSIGN.')])
        self.assertEqual(service.reply_status, 'NO PAC FLIGHT FOUND')
        self.assertIsNone(service.latest_reply_edition)
        self.assertIs(service.accepted, accepted)
        with patch('opencmu.services.airline.MAX_EDITIONS', 4):
            for edition in range(7, 12):
                self.receive_edition(edition)
        self.assertEqual(len(service.editions), 4)
        self.assertIn(accepted, service.editions.values())
        self.assertEqual(service.conflicts, set())
        self.assertEqual(service.latest_valid(FLIGHT, None).result.sheet.edition, 11)
        self.assertTrue(any('EDNO 4' in row['body'] for row in self.link.history))

    async def test_no_flight_found_and_wrong_flight_cannot_be_accepted(self):
        self.cdu.fields.update(FLIGHT)
        self.cdu.key(7); self.cdu.key(7)
        await self.wait()
        service = self.link.loadsheet
        self.link.receive([('PACLD', 'TELEX', 'PAC LOAD CONTROL\nNO PAC FLIGHT FOUND FOR\nTHIS CALLSIGN.')])
        self.assertEqual(service.status, 'NO PAC FLIGHT FOUND')
        self.assertFalse(service.confirm(service.candidate))
        self.link.receive([('PACLD', 'TELEX', RAW.replace('PAC42/', 'PAC99/'))])
        self.cdu.key(8)
        self.cdu.key(11)
        self.cdu.key(11)
        self.assertIsNone(service.accepted)
        chars = ''.join(cell[0] if cell else ' ' for cell in json.loads(self.cdu.render())['Data'])
        self.assertIn('FLIGHT MISMATCH', chars)
        self.link.clear_connection()
        self.assertEqual(self.link.submit('connect', 'PAC99'), '')
        await self.wait()
        self.assertEqual(service.status, 'IDLE')
        self.assertEqual(self.link.visible('PAC99'), [])
    async def test_structured_review_editions_and_reconnect(self):
        self.cdu.fields.update(FLIGHT)
        self.cdu.key(7); self.cdu.key(7)
        await self.wait()
        service = self.link.loadsheet
        self.link.receive([('PACLD', 'TELEX', RAW)])
        first = service.latest_valid(FLIGHT, None)
        self.assertEqual(first.source.raw, RAW)
        self.assertEqual(self.link.history[-1]['body'], RAW)
        self.cdu.key(8)
        self.assertEqual(self.cdu.screen, 'PAC LOADSHEET SUMMARY')
        first_frame = json.loads(self.cdu.render())['Data']
        self.cdu.key(29)
        self.assertNotEqual(first_frame, json.loads(self.cdu.render())['Data'])
        self.cdu.key(28)
        self.accept_displayed()
        self.assertIs(service.accepted, first)
        self.link.receive([('PACLD', 'TELEX', RAW), ('PACLD', 'TELEX', RAW.replace('200000', '203000'))])
        self.assertEqual(service.reply_status, 'EDITION CONFLICT')
        self.assertIn(first, service.conflicts)
        self.assertIs(service.accepted, first)
        self.link.receive([('PACLD', 'TELEX', RAW.replace('EDNO 3', 'EDNO 5'))])
        self.assertEqual(service.latest_valid(FLIGHT, None).result.sheet.edition, 5)
        self.assertIs(service.accepted, first)
        self.cdu.back()
        self.cdu.key(9)
        self.assertEqual(self.cdu.screen, 'PAC EDITIONS')
        self.frame()
        self.cdu.key(7)
        self.accept_displayed()
        self.assertEqual(service.accepted.result.sheet.edition, 5)
        self.session.flight.stale = True
        self.cdu.go('PAC OFP COMPARISON')
        self.assertEqual(self.cdu.pac_pages.rows(self.cdu), ['OFP STALE - READOPT'])
        self.link.clear_connection()
        self.assertIsNone(service.accepted)
        self.assertEqual(service.editions, {})
        self.assertTrue(any(row['body'] == RAW for row in self.link.visible('PAC42')))
        self.assertEqual(self.cdu.pac_pages.rows(self.cdu), ['USE ACARS INBOX'])
