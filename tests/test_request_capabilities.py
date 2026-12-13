"""Keep local review, simulated delivery and protocol evidence distinct."""
import json
import tempfile
import unittest
from unittest.mock import patch

from opencmu.core.session import Session
from opencmu.profiles.registry import PROFILES
from opencmu.services.atc_interface import RequestCapabilities
from opencmu.services.cpdlc_lab import ProtocolLabATC
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from opencmu.services.mock_atc import MockNetworkATC
from opencmu.services.virtual_atc import VirtualATC
from tools.build_page_atlas import no_exchange, text_rows


class TransportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def start(self, service, profile):
        self.assertTrue(service.connect('DEMO', 'TEST1'))
        if service.capabilities.protocol_dialogue:
            service.accept(True)
        for message in service.messages:
            service.mark_read(message)
        app = Session(lambda: None, root=self.root, exchange=no_exchange,
                      atc_service=service, presentation=profile)
        app.select(1)
        return app

    @staticmethod
    def rows(app):
        return text_rows(json.loads(app.render())['Data'])

    def test_only_local_structured_service_accepts_expansion(self):
        for profile in PROFILES.values():
            for factory in (MockNetworkATC, ProtocolLabATC):
                with self.subTest(profile=profile.identifier, service=factory.__name__):
                    service = factory(structured_requests=True)
                    app = self.start(service, profile)
                    caps = service.capabilities
                    self.assertEqual(caps.simulated_remote, factory is MockNetworkATC)
                    self.assertEqual(caps.protocol_dialogue, factory is ProtocolLabATC)
                    before = list(service.messages)
                    wire = list(getattr(service, 'wire', []))
                    for code in (8, 10):
                        app.key(code)
                        self.assertEqual(app.cdu.atc.screen, 'INDEX')
                    self.assertNotIn('EXPECT>', self.rows(app)[4])
                    self.assertNotIn('REPORT>', self.rows(app)[8])
                    self.assertFalse(service.inject_report('DM32'))
                    for identifier, value in (('DM9', '350'), ('DM70', '090'), ('DM15', 'L2'),
                                              ('DM27', 'R10'), ('DM51', ''), ('DM34', '280')):
                        self.assertIsNone(service.prepare_fixture(identifier, value))
                    app.key(2)
                    app.key(3)
                    self.assertIn('OFFSET INOP', self.rows(app)[4])
                    app.key(12)
                    app.key(6)
                    app.key(1)
                    app.key(2)
                    app.key(10)
                    self.assertIsNone(app.cdu.atc.element_id)
                    self.assertEqual(service.messages, before)
                    app.cdu.scratch = 'FL350'
                    app.key(1)
                    self.assertIn('VERIFY>', self.rows(app)[10])
                    app.key(12)
                    self.assertEqual(app.cdu.atc.screen, 'ALTITUDE REQUEST')
                    app.key(11)
                    self.assertIn('LOCAL RECORD ONLY', self.rows(app)[4])
                    app.key(11)
                    self.assertEqual(service.messages[-1].body, 'REQUEST ALTITUDE FL350')
                    if caps.simulated_remote:
                        self.assertFalse(service.server.requests)
                    else:
                        self.assertEqual(service.wire, wire)

    def test_capability_revocation_at_submission(self):
        service = VirtualATC(structured_requests=True)
        app = self.start(service, next(iter(PROFILES.values())))
        app.key(8)
        app.key(8)
        app.key(12)
        draft = app.cdu.atc.request_draft
        self.assertIn('SEND>', self.rows(app)[10])
        service.capabilities = RequestCapabilities(local_structured=True)
        self.assertNotIn('SEND>', self.rows(app)[10])
        self.assertFalse(service.submit_request(draft))
        with patch.object(service, 'submit_request') as submit:
            app.key(11)
            submit.assert_not_called()

    def test_unstructured_and_validation_services_fail_closed(self):
        service = VirtualATC()
        app = self.start(service, next(iter(PROFILES.values())))
        for code in (2, 8, 10):
            app.key(code)
            self.assertEqual(app.cdu.atc.screen, 'INDEX')
        self.assertIsNone(service.prepare_fixture('DM9', '380'))
        self.assertFalse(service.inject_report('DM32'))
        link = Link(lambda: None, root=self.root, exchange=no_exchange)
        link.mode = 'live'
        validation = LiveATC(link, validation_peers=('OCMUT1',))
        self.assertEqual(validation.capabilities, RequestCapabilities(protocol_dialogue=True))
        self.assertIsNone(validation.prepare_request('ALTITUDE', 'FL380'))
        live = LiveATC(link)
        self.assertEqual(live.capabilities, RequestCapabilities(live_transmission=True))
        self.assertIsNone(live.prepare_request('DM9', '380'))
        self.assertTrue(link.actions.empty())

    def test_link_loss_disables_entry_and_review(self):
        for factory in (MockNetworkATC, ProtocolLabATC):
            service = factory(structured_requests=True)
            app = self.start(service, next(iter(PROFILES.values())))

            def toggle():
                if service.capabilities.simulated_remote:
                    service.toggle_link()
                else:
                    service.online = not service.online

            app.key(2)
            app.key(1)
            app.cdu.scratch = 'FL310'
            app.key(1)
            toggle()
            self.assertNotIn('VERIFY>', ''.join(self.rows(app)))
            app.key(11)
            self.assertIsNone(app.cdu.atc.request_draft)
            toggle()
            app.key(11)
            self.assertIn('SEND>', self.rows(app)[10])
            toggle()
            self.assertNotIn('SEND>', self.rows(app)[10])
            with patch.object(service, 'submit_request') as submit:
                app.key(11)
                submit.assert_not_called()
