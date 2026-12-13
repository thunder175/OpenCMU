import json
from pathlib import Path
import tempfile
import unittest

from opencmu.core.session import Session
from opencmu.services.cpdlc_lab import ProtocolLabATC
from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC
from opencmu.services.mock_atc import MockNetworkATC
from opencmu.services.structured_atc import RequestReply, normalize_request
from opencmu.services.virtual_atc import VirtualATC


def row(frame, number):
    cells = json.loads(frame)['Data']
    return ''.join(cell[0] if cell else ' ' for cell in cells[number * 24:(number + 1) * 24])


class StructuredRequestTests(unittest.TestCase):
    def test_entry_limits_and_normalization(self):
        examples = {
            'ALTITUDE': {'FL180': 'FL180', 'fl450': 'FL450', '1000': '1000 FT',
                         '45000': '45000 FT', 'FL179': None, 'FL451': None,
                         '1250': None, '500': None, '45100': None, '+1000': None},
            'SPEED': {'100': '100 KT', '400': '400 KT', 'm.40': 'M.40', 'M.95': 'M.95',
                      '99': None, '401': None, 'M.39': None, 'M.96': None, 'M0.80': None},
            'ROUTE': {'  dct   ABC J60 XYZ ': 'DCT ABC J60 XYZ', 'AB': 'AB',
                      'LONGER XYZ': None, 'AB/CD': None, '123': None, 'A': None,
                      'AB123 CD123 EF123 GH123 IJ123': None},
            'VOICE': {'': '', '123': None},
        }
        for kind, inputs in examples.items():
            for value, expected in inputs.items():
                with self.subTest(kind=kind, value=value):
                    self.assertEqual(normalize_request(kind, value), expected)

    def test_session_bound_correlation_replay_and_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'atc.json'
            service = VirtualATC(path, structured_requests=True)
            service.connect('DEMO', 'TEST1')
            altitude = service.prepare_request('ALTITUDE', 'FL300')
            self.assertTrue(service.submit_request(altitude))
            outgoing = service.messages[-1]
            self.assertFalse(service.submit_request(altitude))
            self.assertFalse(service.submit_request(service.prepare_request('ALTITUDE', 'fl300')))
            voice = service.prepare_request('VOICE', '')
            self.assertTrue(service.submit_request(voice))
            pending = service.messages[-1]
            self.assertEqual(outgoing.request_ref, outgoing.ident)
            self.assertFalse(service.receive_request_reply(RequestReply(2, outgoing.ident, True)))
            self.assertFalse(service.receive_request_reply(RequestReply(1, 1, True)))  # logon message
            self.assertFalse(service.receive_request_reply(RequestReply(1, outgoing.ident, 1)))
            reply = RequestReply(1, outgoing.ident, True)
            self.assertTrue(service.receive_request_reply(reply))
            self.assertFalse(service.receive_request_reply(reply))
            self.assertFalse(service.receive_request_reply(RequestReply(1, outgoing.ident, False)))
            self.assertEqual(outgoing.status, 'ACCEPTED')
            self.assertEqual(service.messages[-1].request_ref, outgoing.ident)
            self.assertTrue(service.messages[-1].unread)
            self.assertEqual(pending.status, 'PENDING')
            restored = VirtualATC(path)
            self.assertFalse(restored.storage_error)
            result = {m.ident: m for m in restored.archive}
            self.assertEqual(result[outgoing.ident].status, 'ACCEPTED')
            self.assertEqual(result[service.messages[-1].ident].request_ref, outgoing.ident)
            self.assertEqual(result[pending.ident].status, 'CLOSED')

    def test_cancel_and_session_loss_revoke_requests(self):
        service = VirtualATC(structured_requests=True)
        service.connect('DEMO', 'TEST1')
        cancelled = service.prepare_request('ROUTE', 'DCT ABC')
        service.cancel_request(cancelled)
        self.assertFalse(service.submit_request(cancelled))
        self.assertEqual(len(service.messages), 1)
        service.submit_request(service.prepare_request('VOICE', ''))
        pending = service.messages[-1]
        unsent = service.prepare_request('SPEED', '250')
        service.disconnect()
        self.assertEqual(pending.status, 'CLOSED')
        service.connect('DEMO', 'TEST2')
        self.assertFalse(service.submit_request(unsent))
        self.assertFalse(service.receive_request_reply(RequestReply(1, pending.ident, False)))
        self.assertEqual(len(service.messages), 1)

    def test_mock_and_lab_are_fixture_only(self):
        mock = MockNetworkATC(structured_requests=True)
        mock.connect('DEMO', 'TEST1')
        draft = mock.prepare_request('ALTITUDE', 'FL180')
        mock.toggle_link()
        self.assertFalse(mock.submit_request(draft))
        mock.toggle_link()
        self.assertTrue(mock.submit_request(draft))
        outgoing = mock.messages[-1]
        mock.server.end(mock.remote_session)
        self.assertFalse(mock.receive_request_reply(RequestReply(mock.session_id, outgoing.ident, True)))
        self.assertEqual(mock.server.requests, {})

        lab = ProtocolLabATC(structured_requests=True)
        lab.connect('DEMO', 'TEST1')
        lab.accept(True)
        preexisting_wire = list(lab.wire)
        self.assertTrue(lab.submit_request(lab.prepare_request('SPEED', 'M.80')))
        reply = RequestReply(lab.session_id, lab.messages[-1].ident, False)
        self.assertTrue(lab.receive_request_reply(reply))
        self.assertEqual(lab.messages[-2].status, 'REJECTED')
        self.assertEqual(lab.messages[-1].request_ref, reply.request_id)
        self.assertEqual(lab.wire, preexisting_wire)
        draft = lab.prepare_request('VOICE', '')
        lab.disconnect()
        self.assertFalse(lab.submit_request(draft))
        lab.finish()
        lab.connect('KUSA', 'TEST2')
        lab.accept(True)
        self.assertIsNone(lab.prepare_request('VOICE', ''))

    def test_fixture_profile_does_not_expose_live_structured_requests(self):
        with tempfile.TemporaryDirectory() as folder:
            link = Link(lambda: None, root=Path(folder))
            link.mode, link.active, link.status = 'live', 'TEST1', 'CONNECTED'
            service = LiveATC(link, validation_peers=('OCMUT1',))
            service.active = True
            service.flight, service.station, service.state = 'TEST1', 'OCMUT1', 'LOGON ACCEPTED'
            session = Session(lambda: None, link=link, atc_service=service, structured_requests=True)
            session.select(1)
            self.assertEqual(session.cdu.atc.screen, 'INDEX')
            self.assertNotIn('<REQUEST', row(session.render(), 4))
            session.key(2)
            self.assertEqual(session.cdu.atc.screen, 'INDEX')
            self.assertIsNone(service.prepare_request('VOICE', ''))
            self.assertTrue(link.actions.empty())
            self.assertNotIsInstance(service, VirtualATC)

    def test_page_workflow_and_clean_headings(self):
        service = VirtualATC(structured_requests=True)
        service.connect('DEMO', 'TEST1')
        service.mark_read(service.messages[0])
        session = Session(lambda: None, atc_service=service)
        session.select(1)
        cdu, pages = session.cdu, session.cdu.atc

        session.key(2)
        self.assertEqual(row(session.render(), 0).strip(), 'ATC REQUEST')
        session.key(1)
        self.assertEqual(row(session.render(), 0).strip(), 'ATC ALTITUDE REQUEST')
        cdu.scratch = 'FL999'
        session.key(1)
        self.assertEqual(cdu.notice, 'INVALID ENTRY')
        session.key(12)
        self.assertEqual(pages.screen, 'ALTITUDE REQUEST')
        self.assertEqual(len(service.messages), 1)
        cdu.scratch = 'FL320'
        session.key(1)
        session.key(12)
        self.assertEqual(row(session.render(), 0).strip(), 'VERIFY ATC REQUEST')
        session.key(6)
        session.key(11)
        self.assertEqual(len(service.messages), 1)

        session.key(4)
        cdu.scratch = 'DCT ABC'
        session.key(1)
        session.key(12)
        self.assertIn('SEND>', row(session.render(), 10))
        session.key(11)
        self.assertEqual(pages.screen, 'LOG')
        session.key(11)
        self.assertEqual(len(service.messages), 2)
        frame = session.render()
        self.assertEqual(row(frame, 0).split(), ['ATC', 'LOG', '1/1'])
        session.key(7)
        self.assertEqual(row(session.render(), 0).split()[1:], ['ATC', 'DOWNLINK', '1/1'])
        self.assertIn('SIM REJECT>', row(session.render(), 10))
        session.key(11)
        session.key(11)
        self.assertEqual(pages.selected.status, 'REJECTED')
        self.assertEqual(len(service.messages), 3)
        self.assertIn('SIM REQ 2', row(session.render(), 1))

    def test_entry_and_verification_cannot_cross_sessions(self):
        service = VirtualATC(structured_requests=True)
        service.connect('DEMO', 'TEST1')
        service.mark_read(service.messages[0])
        session = Session(lambda: None, atc_service=service)
        session.select(1)
        session.key(2)
        session.key(7)
        session.key(11)
        self.assertEqual(session.cdu.atc.screen, 'VERIFY REQUEST')
        service.disconnect()
        service.connect('DEMO', 'TEST2')
        self.assertNotIn('SEND>', row(session.render(), 10))
        session.key(11)
        self.assertEqual(len(service.messages), 1)
        session.key(7)
        service.disconnect()
        service.connect('DEMO', 'TEST3')
        session.key(11)
        self.assertEqual(session.cdu.notice, 'REQUEST SESSION CHANGED')
        self.assertEqual(len(service.messages), 1)
