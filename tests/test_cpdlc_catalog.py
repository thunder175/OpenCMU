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
