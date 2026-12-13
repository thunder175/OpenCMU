"""Golden live bodies and isolated synthetic expansions."""
import re
import unittest

from opencmu.services.cpdlc_codec import Packet, encode
from opencmu.services.structured_atc import (
    CATALOG, LIVE_REQUEST_KINDS, REQUEST_ELEMENTS, DraftElement, RequestDraft,
    live_request_body,
)


class CatalogTests(unittest.TestCase):
    def test_golden_packets(self):
        self.assertEqual(LIVE_REQUEST_KINDS, {'ALTITUDE', 'SPEED', 'ROUTE'})
        for identifier, family, entry, expected in (
            ('DM6', 'ALTITUDE', '35000', '/data2/12//Y/REQUEST FL350'),
            ('DM18', 'SPEED', '250', '/data2/12//Y/REQUEST 250K'),
            ('DM18', 'SPEED', '.78', '/data2/12//Y/REQUEST M.78'),
            ('DM22', 'ROUTE', 'artip', '/data2/12//Y/REQUEST DIRECT TO ARTIP'),
        ):
            with self.subTest(identifier=identifier, entry=entry):
                spec = CATALOG[identifier]
                self.assertIs(REQUEST_ELEMENTS[family], spec)
                value = spec.field.normalize(entry)
                self.assertEqual(spec.field.normalize(value), value)
                draft = RequestDraft(1, (DraftElement(family, value),), live=True)
                self.assertEqual(encode(Packet(12, None, spec.response_attribute, draft.body)), expected)
                self.assertIsNone(live_request_body(identifier, entry))

    def test_vatsys_speed_token_boundary(self):
        # Narrow offline grammar probe for a1afde2, not a controller emulator.
        ias = re.compile(r'[0-9]{2,3}(?:\s?KTS?)?')
        self.assertFalse(ias.fullmatch(live_request_body('SPEED', '250').split()[1]))
        for token in ('250KT', '250 KTS'):
            self.assertTrue(ias.fullmatch(token))

    def test_fixture_boundaries_and_composition(self):
        from opencmu.services.virtual_atc import VirtualATC

        service = VirtualATC(structured_requests=True)
        service.connect('DEMO', 'TEST1')
        for identifier, value, expected in (
            ('DM8', '350', 'REQUEST CRUISE CLIMB TO FL350'),
            ('DM9', '38000', 'REQUEST CLIMB TO FL380'),
            ('DM10', 'FL260', 'REQUEST DESCENT TO FL260'),
            ('DM70', '9', 'REQUEST HEADING 009'),
            ('DM15', 'l020', 'REQUEST OFFSET 20NM LEFT OF ROUTE'),
            ('DM27', 'R5NM', 'REQUEST WEATHER DEVIATION UP TO 5NM RIGHT OF ROUTE'),
        ):
            with self.subTest(identifier=identifier):
                draft = service.prepare_fixture(identifier, value)
                self.assertEqual(draft.body, expected)
                self.assertIsNone(RequestDraft(1, draft.elements, live=True).body)
                self.assertIsNone(live_request_body(identifier, value))
        for identifier, value in (('DM70', '361'), ('DM70', '1T'), ('DM70', '-1'),
                                  ('DM9', 'FL179'), ('DM15', 'L0'), ('DM27', '15'),
                                  ('DM65', ''), ('DM18', '250'), ('DM10', '350\n')):
            self.assertIsNone(service.prepare_fixture(identifier, value))
        draft = service.prepare_fixture('DM9', '380', 'DM65')
        self.assertEqual(draft.body, 'REQUEST CLIMB TO FL380\nDUE TO WEATHER')
        self.assertIsNone(service.prepare_fixture('DM10', '350', 'DM65'))
        self.assertFalse(service.submit_request(draft))
        self.assertIsNone(service.prepare_fixture('DM9', '350', 'DM66'))
        self.assertIsNone(RequestDraft(1, draft.elements[::-1]).body)
        self.assertIsNone(RequestDraft(1, draft.elements * 2).body)

    def test_offset_distance_and_direction_are_shared_by_both_forms(self):
        for identifier in ('DM15', 'DM27'):
            element = CATALOG[identifier]
            for side in 'LR':
                for distance in range(1, 100):
                    value = f'{side}{distance}NM'
                    self.assertEqual(element.field.normalize(f'{side.lower()}{distance}'), value)
                    self.assertEqual(element.field.normalize(value), value)
                    self.assertIn(f'{distance}NM', element.compose(value))
            for invalid in ('', '0', '1', '99NM', 'R', 'L00', 'R000NM', 'L100', 'R999NM',
                            'L1000', 'LR5', '5L', 'R-2', 'R+1', 'L1.2', 'L 9', 'L5KM',
                            'L5NMNM', 'L５', 'R5\n', None):
                with self.subTest(identifier=identifier, invalid=invalid):
                    self.assertIsNone(element.compose(invalid))
