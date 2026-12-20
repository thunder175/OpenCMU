"""Verify the synthetic data against existing offline parsing primitives."""

import json
from pathlib import Path
import unittest
from urllib.parse import parse_qsl, urlencode

from opencmu.services.cpdlc_codec import CodecError, Packet, decode, encode
from opencmu.services.hoppie import ProtocolError, parse_response


FIXTURES = Path(__file__).parent / "fixtures" / "beyondatc"
CONNECT = "/acars/system/connect.html"


class BeyondATCFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        exchanges = json.loads((FIXTURES / "exchanges.json").read_text())
        cls.exchanges = {entry["id"]: entry for entry in exchanges}
        if len(cls.exchanges) != len(exchanges):
            raise ValueError("Duplicate fixture ID")
        cls.scenarios = json.loads((FIXTURES / "scenarios.json").read_text())

    def poll(self, fixture):
        return parse_response(self.exchanges[fixture]["response"], "poll")

    def test_scenarios_reference_known_exchanges(self):
        ids = [scenario["id"] for scenario in self.scenarios]
        self.assertEqual(len(ids), len(set(ids)))
        for scenario in self.scenarios:
            with self.subTest(scenario=scenario["id"]):
                self.assertTrue(scenario["assertions"])
                for fixture in scenario["exchanges"]:
                    self.assertIn(fixture, self.exchanges)

    def test_request_vectors(self):
        for fixture in self.exchanges.values():
            with self.subTest(fixture=fixture["id"]):
                self.assertEqual(fixture["method"], "GET")
                query = fixture["query"]
                if fixture["path"] == CONNECT:
                    self.assertEqual(set(query) - {"packet"}, {"from", "to", "type"})
                    if query["type"] == "poll":
                        self.assertEqual(query["from"], query["to"])
                        self.assertNotIn("packet", query)
                else:
                    self.assertRegex(fixture["path"], r"^/acars/(metar|atis)/[A-Z]{4}$")
                    self.assertEqual(query, {})
        logon = self.exchanges["logon_send"]
        self.assertEqual(urlencode(logon["query"]), logon["encoded_query"])
        self.assertEqual(dict(parse_qsl(logon["encoded_query"])), logon["query"])
        for fixture, expected in (
            ("logon_send", Packet(1, None, "Y", "REQUEST LOGON")),
            ("altitude_send", Packet(2, None, "Y", "REQUEST FL370")),
            ("reply_send", Packet(3, 94, "N", "WILCO")),
            ("direct_send", Packet(4, None, "Y", "REQUEST DIRECT TO ZYLAB")),
            ("end_send", Packet(5, None, "N", "LOGOFF")),
        ):
            with self.subTest(fixture=fixture):
                self.assertEqual(encode(expected), self.exchanges[fixture]["query"]["packet"])

    def test_poll_framing_and_packet_fields(self):
        self.assertEqual(self.poll("poll_idle"), [])
        acceptance, = self.poll("poll_logon")
        self.assertEqual(acceptance[:2], ("XQAA", "cpdlc"))
        self.assertEqual(decode(acceptance[2]), Packet(92, 1, "NE", "LOGON ACCEPTED"))
        clearance, information = self.poll("poll_batch")
        self.assertEqual(decode(clearance[2]), Packet(94, 2, "WU", "CLIMB TO FL370"))
        self.assertEqual(
            decode(information[2]),
            Packet(95, None, "NE", "INFORMATION A/B\nSECOND LINE {LOCAL}"),
        )

    def test_malformed_records(self):
        with self.assertRaises(ProtocolError):
            self.poll("malformed_envelope")
        (_, _, payload), = self.poll("malformed_id")
        with self.assertRaises(CodecError):
            decode(payload)
