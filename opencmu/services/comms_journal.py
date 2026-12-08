"""Bounded, process-owned local engineering journal for simulation communications."""
import asyncio
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from threading import Condition, Thread
from time import monotonic
from urllib.parse import quote, quote_plus

FILE_LIMIT = 1024 * 1024
PENDING_LIMIT = 64 * 1024
BODY_LIMIT = 2048
BATCH_BYTES = 16 * 1024
BATCH_DELAY = .25
SHUTDOWN_RESERVE = 256
SHUTDOWN_TIMEOUT = .5
COUNTER_LIMIT = 999_999
CURRENT = 'comms_current.jsonl'
PREVIOUS = 'comms_previous.jsonl'

TEXT_FIELDS = frozenset(('component', 'flight', 'facility', 'target', 'direction', 'outcome', 'previous'))
ID_FIELDS = frozenset(('session', 'message_id', 'min', 'mrn'))
SAFE_ERRORS = frozenset((
    'CALLSIGN IN USE', 'HOPPIE AUTH FAILED', 'WEATHER AUTH FAILED', 'SET HOPPIE CODE',
    'SERVER REJECTED', 'NETWORK ERROR', 'TLS VERIFY ERROR', 'UNEXPECTED RESPONSE',
    'UNEXPECTED POLL FORMAT', 'INCOMPLETE RESPONSE', 'RESPONSE TOO LARGE', 'REDIRECT BLOCKED',
    'INVALID CALLSIGN', 'CHECK CONFIG FILE', 'INVALID AIRPORT', 'LOADSHEET NOT CONFIGURED',
    'DELIVERY UNKNOWN', 'INVALID PACKET', 'CORRELATION', 'MIN CONFLICT', 'REPLAY',
    'ACQUISITION FAILED', 'NO FLIGHT LOADED', 'WEB API DISABLED', 'DISCOVERY FAILED', 'NO NATIVE UPDATES',
    'INVALID NATIVE FRAME', 'SUBSCRIPTION REJECTED', 'WEBSOCKETS UNAVAILABLE',
    'NO NATIVE DATAREFS', 'SIMULATOR UNREACHABLE',
    'UPLINK LIMIT', 'SESSION OR FACILITY', 'LOGON TIMEOUT', 'REQUEST CONFLICT',
))
PRIVATE_TEXT = re.compile(
    r'\b[a-z][a-z0-9+.-]{1,15}://|\b(?:logon[ _-]?code|api[ _-]?key|access[ _-]?token|'
    r'authentication|authorization|bearer|password|credentials|secret|token|logon)["\']?\s*[=:]|'
    r'\b(?:bearer|password|api[ _-]?key|access[ _-]?token|logon[ _-]?code)\s+\S', re.I
)


class JournalOwned(OSError):
    """The journal lock is already held by another runtime."""


class JournalCapacity(OSError):
    """Existing journal files exceed this format's retention cap."""


@contextmanager
def exclusive_owner(path):
    """Hold an OS lock that is released even after abnormal process exit."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise JournalOwned from error
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise JournalOwned from error
        yield
    finally:
        os.close(fd)


class CommsJournal:
    def __init__(self, root, *, wake=None):
        self.directory = Path(root) / 'logs'
        self.status = 'IDLE'
        self.dropped = 0
        self.failures = 0
        self.pending_bytes = 0
        self.peak_pending_bytes = 0
        self._pending = deque()
        self._condition = Condition()
        self._closing = False
        self._finished = asyncio.Event()
        self._credential = None
        self._secret_forms = ()
        self._error_times = {}
        self._wake = wake
        self._loop = None

    def set_credential(self, credential):
        """Remember representations of the current transport credential for redaction."""
        if credential and credential != self._credential:
            self._credential = credential
            self._secret_forms = tuple(sorted(
                {credential, quote(credential, safe='', errors='replace'),
                 quote_plus(credential, errors='replace')}, key=len, reverse=True))

    def start(self, component):
        if self.status != 'IDLE':
            return
        self.status = 'STARTING'
        self.emit('runtime', 'startup', component=component)
        self._loop = asyncio.get_running_loop()
        try:
            Thread(target=self._worker, name='OpenCMU journal', daemon=True).start()
        except RuntimeError:
            self._disable('WRITE FAILED')
            self._finished.set()

    def _text(self, value, limit):
        if not isinstance(value, str):
            return ''
        # Discard ambiguous authentication-bearing text before clipping fields.
        value = value[:limit * 2]
        if PRIVATE_TEXT.search(value):
            return '[REDACTED]'
        for secret in self._secret_forms:
            value = value.replace(secret, '[REDACTED]')
        return value.encode('utf-8', 'replace')[:limit].decode('utf-8', 'ignore')

    def emit(self, subsystem, event, *, throttle=False, **fields):
        if self.status not in ('STARTING', 'ACTIVE'):
            return
        error = fields.get('error')
        if error is not None and error not in SAFE_ERRORS:
            error = 'UNCLASSIFIED ERROR'
        if throttle:
            now = monotonic()
            key = subsystem, event, fields.get('component'), fields.get('outcome'), error
            if key in self._error_times and now - self._error_times[key] < 60:
                return
            if len(self._error_times) >= 32:
                self._error_times.pop(next(iter(self._error_times)))
            self._error_times[key] = now
        record = {'v': 1, 'utc': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                  'subsystem': subsystem, 'event': event}
        record.update((key, self._text(fields[key], 64)) for key in TEXT_FIELDS if key in fields)
        record.update((key, fields[key]) for key in ID_FIELDS if type(fields.get(key)) is int)
        if 'body' in fields:
            record['body'] = self._text(fields['body'], BODY_LIMIT)
        if error is not None:
            record['error'] = self._text(error, 64)
        wire = (json.dumps(record, separators=(',', ':'), ensure_ascii=False) + '\n').encode('utf-8')
        self._queue(wire, PENDING_LIMIT - SHUTDOWN_RESERVE)

    def _queue(self, wire, limit):
        with self._condition:
            if self.status not in ('STARTING', 'ACTIVE') or self._closing:
                return
            if self.pending_bytes + len(wire) > limit:
                self.dropped = min(COUNTER_LIMIT, self.dropped + 1)
                return
            self.pending_bytes += len(wire)
            self.peak_pending_bytes = max(self.pending_bytes, self.peak_pending_bytes)
            self._pending.append(wire)
            self._condition.notify()

    async def close(self):
        if self.status == 'IDLE':
            return
        if not self._closing:
            wire = (json.dumps({'v': 1, 'utc': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                                'subsystem': 'runtime', 'event': 'shutdown'}) + '\n').encode('utf-8')
            self._queue(wire, PENDING_LIMIT)
            with self._condition:
                self._closing = True
                self._condition.notify()
        try:
            await asyncio.wait_for(self._finished.wait(), SHUTDOWN_TIMEOUT)
        except TimeoutError:
            pass  # A stalled filesystem cannot hold up the terminal or simulator.

    def _disable(self, status, *, lost=0):
        with self._condition:
            self.status = status
            self.failures = min(COUNTER_LIMIT, self.failures + int(status == 'WRITE FAILED'))
            self.dropped = min(COUNTER_LIMIT, self.dropped + len(self._pending) + lost)
            self._pending.clear()
            self.pending_bytes = 0
        self._notify()

    def _notify(self):
        if self._wake is not None:
            try:
                self._loop.call_soon_threadsafe(self._wake)
            except RuntimeError:
                pass

    def _worker(self):
        try:
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            with exclusive_owner(self.directory / '.comms.lock'):
                try:
                    current = self.directory / CURRENT
                    previous = self.directory / PREVIOUS
                    for path in (current, previous):
                        if path.exists() and path.stat().st_size > FILE_LIMIT:
                            raise JournalCapacity
                    if current.exists():
                        current.replace(previous)
                    with open(current, 'xb', buffering=0, opener=self._private_open) as stream:
                        self.status = 'ACTIVE'
                        self._notify()
                        self._write_batches(stream)
                except JournalCapacity:
                    self._disable('FILE LIMIT')
                except OSError:
                    self._disable('WRITE FAILED')
                # Keep ownership after reaching the cap or suffering a write failure.
                with self._condition:
                    self._condition.wait_for(lambda: self._closing)
        except JournalOwned:
            self._disable('IN USE')
        except OSError:
            self._disable('WRITE FAILED')
        finally:
            if self.status == 'ACTIVE':
                self.status = 'CLOSED'
            try:
                self._loop.call_soon_threadsafe(self._finished.set)
            except RuntimeError:
                pass  # The event loop may have closed after the bounded shutdown wait.

    @staticmethod
    def _private_open(path, flags):
        return os.open(path, flags, 0o600)

    def _write_batches(self, stream):
        written = 0
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._pending or self._closing)
                if not self._pending:
                    return
                self._condition.wait_for(
                    lambda: self.pending_bytes >= BATCH_BYTES or self._closing, timeout=BATCH_DELAY)
                batch = []
                size = 0
                while self._pending and size < BATCH_BYTES:
                    line = self._pending.popleft()
                    if written + size + len(line) > FILE_LIMIT:
                        self._pending.appendleft(line)
                        break
                    batch.append(line)
                    size += len(line)
            if not batch:
                self._disable('FILE LIMIT')
                return
            try:
                data = memoryview(b''.join(batch))
                while data:
                    count = stream.write(data)
                    if not count:
                        raise OSError('short journal write')
                    data = data[count:]
            except OSError:
                self._disable('WRITE FAILED', lost=len(batch))
                return
            written += size
            with self._condition:
                self.pending_bytes -= size
