"""Journal lifecycle, isolation and protocol integration with offline fixtures."""
import asyncio
import errno
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from opencmu.services.comms_journal import CommsJournal, CURRENT, FILE_LIMIT, PENDING_LIMIT, PREVIOUS
from opencmu.services.hoppie import Link, ProtocolError
from opencmu.services.live_atc import LiveATC
from tests.test_hardware_reliability import MockSocket, connected, hardware_status, mobiflight, running


async def wait_until(predicate):
    async with asyncio.timeout(3):
        while not predicate():
            await asyncio.sleep(.002)


def records(path):
    # A sudden stop can leave a partial line only at the end.
    return [json.loads(line) for line in path.read_bytes().splitlines(keepends=True) if line.endswith(b'\n')]


class JournalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.logs = self.root / 'logs'

    def start(self, journal=None):
        journal = journal or CommsJournal(self.root)
        journal.start('offline-test')
        self.addAsyncCleanup(journal.close)
        return journal

    async def test_startup_rotation_and_ownership(self):
        self.logs.mkdir()
        (self.logs / CURRENT).write_text('{"source":"current"}\n')
        (self.logs / PREVIOUS).write_text('{"source":"previous"}\n')
        first = self.start()
        await wait_until(lambda: first.status == 'ACTIVE')
        self.assertEqual(records(self.logs / PREVIOUS), [{'source': 'current'}])
        current = self.logs / CURRENT
        first.emit('acars', 'message', body='FIRST')
        competing = self.start()
        await wait_until(lambda: competing.status == 'IN USE')
        first.emit('acars', 'message', body='SECOND')
        await first.close()
        rows = records(current)
        self.assertEqual([row['event'] for row in rows], ['startup', 'message', 'message', 'shutdown'])
        self.assertTrue(all(row['v'] == 1 and row['utc'].endswith('+00:00') for row in rows))
        self.assertEqual([row['body'] for row in rows if 'body' in row], ['FIRST', 'SECOND'])
        restarted = self.start()
        await restarted.close()
        self.assertEqual(records(self.logs / PREVIOUS), rows)
        self.assertEqual([row['event'] for row in records(current)], ['startup', 'shutdown'])

    async def test_failed_rotation_preserves_both_runs(self):
        self.logs.mkdir()
        current, previous = self.logs / CURRENT, self.logs / PREVIOUS
        current.write_bytes(b'current\n')
        previous.write_bytes(b'previous\n')
        with patch.object(Path, 'replace', side_effect=OSError('rotation denied')):
            journal = self.start()
            await wait_until(lambda: journal.status == 'WRITE FAILED')
        self.assertEqual(current.read_bytes(), b'current\n')
        self.assertEqual(previous.read_bytes(), b'previous\n')

    async def test_abnormal_exit_releases_lock_and_preserves_complete_lines(self):
        crash = '''
import asyncio
import os
import sys
from pathlib import Path
from opencmu.services.comms_journal import CommsJournal, CURRENT

async def main():
    journal = CommsJournal(Path(sys.argv[1]))
    journal.start('abnormal-test')
    journal.emit('cpdlc', 'message', direction='TX', body='REQUEST LOGON')
    async with asyncio.timeout(3):
        while journal.pending_bytes:
            await asyncio.sleep(.002)
    with (journal.directory / CURRENT).open('ab', buffering=0) as stream:
        stream.write(b'{"partial":')
    os._exit(0)

asyncio.run(main())
'''
        await asyncio.to_thread(subprocess.run, [sys.executable, '-c', crash, str(self.root)],
                                check=True, timeout=5)
        current = self.logs / CURRENT
        before = current.read_bytes()
        self.assertTrue(before.endswith(b'{"partial":'))
        self.assertEqual([row['event'] for row in records(current)], ['startup', 'message'])

        calls = []
        link = Link(lambda: None, root=self.root, journal_root=self.root,
                    exchange=lambda *args: calls.append(args), credential='FIXTURE')
        link.mode = 'live'
        atc = LiveATC(link)
        async with running(link.run()):
            await wait_until(lambda: link.journal.status == 'ACTIVE')
            self.assertEqual(atc.state, 'OFF')
            self.assertFalse(atc.messages)
            self.assertTrue(link.actions.empty())
        self.assertEqual(calls, [])
        self.assertEqual((self.logs / PREVIOUS).read_bytes(), before)

    async def test_per_file_and_combined_limits_stop_without_overwriting(self):
        self.logs.mkdir()
        previous = self.logs / PREVIOUS
        previous.write_bytes(b'x' * FILE_LIMIT)
        with patch('opencmu.services.comms_journal.BATCH_DELAY', 0):
            journal = self.start()
            await wait_until(lambda: journal.status == 'ACTIVE')
            for _ in range(80):
                for _ in range(12):
                    journal.emit('cpdlc', 'message', body='X' * 4096)
                await wait_until(lambda: not journal.pending_bytes)
                if journal.status == 'FILE LIMIT':
                    break
        self.assertEqual(journal.status, 'FILE LIMIT')
        current = self.logs / CURRENT
        size = current.stat().st_size
        self.assertLessEqual(size, FILE_LIMIT)
        self.assertGreater(size, FILE_LIMIT - 4096)
        self.assertLessEqual(size + previous.stat().st_size, 2 * FILE_LIMIT)
        self.assertEqual(previous.read_bytes(), b'x' * FILE_LIMIT)
        count = len(records(current))
        journal.emit('acars', 'message', body='DISCARDED AFTER CAP')
        competing = self.start()
        await wait_until(lambda: competing.status == 'IN USE')
        await journal.close()
        self.assertEqual(len(records(current)), count)
        self.assertGreater(journal.dropped, 0)

    async def test_blocked_writes_bound_pending_bytes_and_terminal_shutdown(self):
        entered, release = Event(), Event()
        original = CommsJournal._write_batches

        class Stalled(CommsJournal):
            def _write_batches(self, target):
                class Storage:
                    def write(self, data):
                        entered.set()
                        release.wait(3)
                        return target.write(data)
                original(self, Storage())

        journal = self.start(Stalled(self.root))
        await wait_until(entered.is_set)
        try:
            for _ in range(300):
                journal.emit('acars', 'message', body='X' * 8000)
            self.assertLessEqual(journal.peak_pending_bytes, PENDING_LIMIT)
            self.assertGreater(journal.pending_bytes, PENDING_LIMIT // 2)
            self.assertGreater(journal.dropped, 0)
            before = asyncio.get_running_loop().time()
            await journal.close()
            self.assertLess(asyncio.get_running_loop().time() - before, .9)
            self.assertFalse(journal._finished.is_set())
        finally:
            release.set()
        await wait_until(journal._finished.is_set)
        self.assertEqual(records(self.logs / CURRENT)[-1]['event'], 'shutdown')

    async def test_privacy_sanitizes_payloads_and_rate_limits_errors(self):
        journal = self.start()
        journal.set_credential('KNOWN CODE')
        journal.emit('cpdlc', 'message', body='MESSAGE KNOWN CODE FOR YOU', min=4, mrn=3, token='IGNORED TOKEN')
        for payload in ('https://user:WEBSECRET@example.invalid', 'Authorization: Bearer TOKSECRET',
                        '{"password":"JSONSECRET"}', 'KNOWN+CODE'):
            journal.emit('acars', 'message', body=payload)
        for error in ('unknown ERRSECRET', 'NETWORK ERROR', 'unknown ERRSECRET'):
            journal.emit('transport', 'failure', throttle=True, component='poll', error=error)
        await journal.close()
        raw = (self.logs / CURRENT).read_text()
        for secret in ('KNOWN CODE', 'KNOWN+CODE', 'WEBSECRET', 'TOKSECRET', 'JSONSECRET', 'ERRSECRET',
                       'IGNORED TOKEN', 'https://'):
            self.assertNotIn(secret, raw)
        rows = records(self.logs / CURRENT)
        self.assertEqual([row['error'] for row in rows if 'error' in row],
                         ['UNCLASSIFIED ERROR', 'NETWORK ERROR'])
        self.assertEqual([row['min'] for row in rows if 'min' in row], [4])

    async def test_disk_full_disables_writer_and_retains_ownership(self):
        original = CommsJournal._write_batches

        class Failing(CommsJournal):
            def _write_batches(self, _target):
                class Storage:
                    def write(self, _data):
                        raise OSError(errno.ENOSPC, 'fixture disk full')
                original(self, Storage())

        journal = self.start(Failing(self.root))
        await wait_until(lambda: journal.status == 'WRITE FAILED')
        self.assertEqual(journal.failures, 1)
        self.assertEqual(journal.pending_bytes, 0)
        self.assertGreater(journal.dropped, 0)
        competing = self.start()
        await wait_until(lambda: competing.status == 'IN USE')
        self.assertFalse(journal._finished.is_set())

    async def test_protocol_journal_significant_events_and_no_empty_polls(self):
        replies = []
        calls = []
        broken = False

        def exchange(_code, owner, kind, peer, body):
            calls.append((kind, peer, body))
            if kind == 'poll' and broken:
                raise ProtocolError('private ERRORDETAIL')
            return list(replies) if kind == 'poll' else []

        link = Link(lambda: None, root=self.root, journal_root=self.root,
                    exchange=exchange, credential='FAKE-AUTH')
        link.mode = 'live'
        atc = LiveATC(link)

        async def submit(action, *args):
            link.last_request = 0
            self.assertEqual(link.submit(action, *args), '')
            await wait_until(lambda: not link.busy)

        async with running(link.run()):
            await submit('connect', 'SYN123')
            await submit('poll')
            self.assertTrue(atc.connect('SIMA', 'SYN123'))
            link.last_request = 0
            await wait_until(lambda: not link.busy)
            replies[:] = [('SIMA', 'cpdlc', '/data2/10/1/NE/LOGON ACCEPTED'),
                          ('SIMA', 'cpdlc', '/data2/11/9/NE/BAD CORRELATION'),
                          ('SIMA', 'cpdlc', '/data2/12//WU/CONTINUE CLIMB')]
            await submit('poll')
            atc.mark_read(atc.messages[-1])
            self.assertTrue(atc.respond(atc.messages[-1], 'WILCO'))
            link.last_request = 0
            await wait_until(lambda: not link.busy)
            replies.clear()
            await submit('telex', 'DISPATCH', 'AOC UPDATE', 'aoc')
            broken = True
            await submit('poll')
            broken = False
            await submit('poll')
        rows = records(self.logs / CURRENT)
        self.assertEqual([row['event'] for row in rows if row['subsystem'] == 'transport'],
                         ['failure', 'recovered'])
        uplink = next(row for row in rows if row.get('body') == 'CONTINUE CLIMB')
        self.assertEqual((uplink['flight'], uplink['facility'], uplink['min']), ('SYN123', 'SIMA', 12))
        reviewed = next(row for row in rows if row['event'] == 'message_reviewed')
        self.assertEqual(reviewed['message_id'], uplink['message_id'])
        response = next(row for row in rows if row.get('body') == 'WILCO')
        self.assertEqual((response['direction'], response['mrn']), ('TX', 12))
        self.assertTrue(any(row.get('body') == 'AOC UPDATE' and row['subsystem'] == 'aoc' for row in rows))
        self.assertTrue(any(row.get('error') == 'CORRELATION' for row in rows))
        self.assertNotIn('ERRORDETAIL', (self.logs / CURRENT).read_text())
        self.assertEqual(atc.state, 'RECOVERY REQUIRED')

    async def test_unavailable_storage_does_not_block_captain_display_or_acars(self):
        self.logs.touch()  # A regular file makes the journal directory unavailable.
        state = mobiflight.DisplayState(root=self.root, captain=True)
        state.native = mobiflight.waiting_page()
        socket = MockSocket()
        device = SimpleNamespace(get_endpoint=lambda: 'fixture')
        async with running(state.link.run()):
            await wait_until(lambda: state.link.journal.status == 'WRITE FAILED')
            with patch.object(mobiflight.websockets, 'connect', return_value=connected(socket)):
                async with running(mobiflight.send_display(device, state)):
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), mobiflight.FONT)
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), state.native)
                    state.bridge_ready = True
                    self.assertEqual(hardware_status.status_value(state, 5), 10)
                    self.assertEqual(state.link.submit('connect', 'SYN123'), '')
                    await wait_until(lambda: not state.link.busy)
                    self.assertEqual(state.link.status, 'DEMO ONLINE')
                    self.assertEqual(state.link.submit('telex', 'DEMO', 'CONTINUITY'), '')
                    await wait_until(lambda: not state.link.busy)
                    self.assertTrue(state.link.history[-1]['body'].endswith('CONTINUITY'))
                    state.session.select(2)
                    state.changed.set()
                    self.assertNotEqual(await asyncio.wait_for(socket.sent.get(), 1), state.native)
                    state.session.select(0)
                    state.changed.set()
                    self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), state.native)
        self.assertEqual(state.link.journal.failures, 1)
