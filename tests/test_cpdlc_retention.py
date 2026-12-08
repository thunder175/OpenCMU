"""Long-running live CPDLC bookkeeping with a fully synthetic transport."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from opencmu.services.hoppie import Link
from opencmu.services.live_atc import LiveATC, PRUNE_INTERVAL, REVIEWED_HISTORY
from tools.build_page_atlas import no_exchange


class RetentionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.link = Link(lambda: None, root=Path(folder.name), exchange=no_exchange)
        self.link.mode, self.link.active, self.link.status = 'live', 'AFTEST', 'CONNECTED'
        self.atc = LiveATC(self.link)
        self.start('SIMA')

    def start(self, station):
        self.assertTrue(self.atc.connect(station, 'AFTEST'))
        self.relay()
        self.assertTrue(self.receive(f'/data2/1/{self.atc.logon_id}/NE/LOGON ACCEPTED'))
        self.atc.mark_read(self.atc.messages[-1])

    def relay(self):
        action, (_, _, done, guard) = self.link.actions.get_nowait()
        self.assertEqual(action, 'cpdlc')
        self.assertTrue(guard())
        done(True)
        self.link.busy = False

    def receive(self, packet, station=None):
        return self.atc.receive('AFTEST', station or self.atc.station, packet)

    def end(self):
        self.assertTrue(self.atc.disconnect())
        self.relay()

    def test_reviewed_history_is_bounded_without_losing_unread_or_dialogues(self):
        self.assertTrue(self.receive('/data2/2//NE/REVIEW LATER'))
        unread = self.atc.messages[-1]
        self.assertTrue(self.receive('/data2/3//WU/ACTIVE DIALOGUE'))
        pending = self.atc.pending[0]
        self.atc.mark_read(pending)
        first = '/data2/4//NE/REVIEWED INFORMATION 4'
        for minimum in range(4, 3 + 3 * REVIEWED_HISTORY):
            self.assertTrue(self.receive(f'/data2/{minimum}//NE/REVIEWED INFORMATION {minimum}'))
            self.atc.mark_read(self.atc.messages[-1])

        self.assertLessEqual(len(self.atc.messages), REVIEWED_HISTORY + PRUNE_INTERVAL + 2)
        self.assertIn(unread, self.atc.unread)
        self.assertEqual(self.atc.pending, [pending])
        self.assertNotIn('REVIEWED INFORMATION 4', [message.body for message in self.atc.messages])
        self.assertTrue(self.receive(first))
        self.assertEqual(self.atc.duplicates, 1)
        self.assertTrue(self.atc.respond(pending, 'WILCO'))
        self.relay()

        self.end()
        self.start('SIMB')
        self.assertIn(unread, self.atc.archive)
        self.assertIn(unread, self.atc.unread)
        self.atc.mark_read(unread)
        self.assertNotIn(unread, self.atc.unread)
        self.assertFalse(self.atc.can_respond_to(pending))
        self.end()
        self.start('SIMA')
        self.assertFalse(self.receive(first))
        self.assertTrue(self.receive('/data2/4//NE/NEW CONTENT UNDER AN OLD MIN'))

    def test_replay_limits_preserve_correlation_and_leave_acars_connected(self):
        with patch('opencmu.services.live_atc.SESSION_REPLAY_LIMIT', 2):
            original = '/data2/2//WU/FIRST'
            self.assertTrue(self.receive(original))
            self.assertTrue(self.receive(original))
            self.assertEqual(self.atc.duplicates, 1)
            self.assertFalse(self.receive('/data2/3//WU/NEXT'))
        self.assertEqual(self.atc.state, 'RECOVERY REQUIRED')
        self.assertEqual(self.link.active, 'AFTEST')
        self.assertTrue(self.atc.confirm_peer_closed())
        self.start('SIMA')
        self.assertFalse(self.receive(original))
        with patch('opencmu.services.live_atc.LAUNCH_REPLAY_LIMIT', 1):
            self.assertFalse(self.receive('/data2/3//WU/NEXT'))
        self.assertEqual(self.atc.error, 'UPLINK LIMIT - CHECK ATC')
        self.assertTrue(self.link.actions.empty())
