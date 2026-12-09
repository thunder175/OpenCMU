"""One atomically replaced flight record per private OpenCMU profile."""
import asyncio
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import tempfile

from .comms_journal import JournalOwned, exclusive_owner
from .oooi import EVENTS, Event, FlightRecord
from .telemetry.model import number

MAX_BYTES = 16 * 1024
REPORT_STATES = ('PENDING', 'SENDING', 'RELAYED', 'REJECTED', 'UNCERTAIN', 'SUPPRESSED', 'CANCELLED', 'INHIBITED')


def decode(raw):
    data = json.loads(raw)
    if data.pop('version') != 1:
        raise ValueError('Unknown flight record')
    record = FlightRecord(**data)
    if (not re.fullmatch('[0-9a-f]{32}', record.identifier)
            or not re.fullmatch('[A-Z0-9]{2,12}', record.flight)
            or any(not re.fullmatch('[A-Z0-9]{4}', item) for item in (record.origin, record.destination))
            or not re.fullmatch(r'[A-Z0-9]{0,8}', record.report_recipient)
            or not re.fullmatch(r'[A-Z0-9]{0,8}', record.ofp_flight)
            or not isinstance(record.aircraft, str) or len(record.aircraft) > 256
            or type(record.complete) is not bool or not isinstance(record.events, dict)
            or set(record.events) != set(EVENTS[:len(record.events)])
            or not isinstance(record.reports, dict)
            or any(key not in EVENTS or value not in REPORT_STATES for key, value in record.reports.items())):
        raise ValueError('Invalid flight record')
    events = {}
    for name in EVENTS[:len(record.events)]:
        event = Event(**record.events[name])
        if (not number(event.at, -86400, 1e9)
                or event.confirmed is not None and not number(event.confirmed, event.at, 1e9)
                or event.method not in ('AUTO', 'MAN', 'CORR')
                or not isinstance(event.provider, str) or len(event.provider) > 80
                or event.fuel_kg is not None and not number(event.fuel_kg, 0, 1e6)):
            raise ValueError('Invalid event')
        if event.landing is not None:
            if (name != 'ON' or not isinstance(event.landing, dict)
                    or set(event.landing) != {'descent_fpm', 'observed_peak_g'}
                    or any(event.landing[key] is not None and not number(event.landing[key], -bound, bound)
                           for key, bound in (('descent_fpm', 50000), ('observed_peak_g', 30)))):
                raise ValueError('Invalid landing observation')
        if event.position is not None:
            lat, lon = event.position
            if not number(lat, -90, 90) or not number(lon, -180, 180):
                raise ValueError('Invalid position')
            event = Event(event.at, event.confirmed, event.method, event.provider, event.fuel_kg,
                          (lat, lon), event.landing)
        if events and event.at < next(reversed(events.values())).at:
            raise ValueError('Invalid event order')
        events[name] = event
    record.events = events
    for name, state in record.reports.items():
        if state == 'SENDING':
            record.reports[name] = 'UNCERTAIN'
        elif state == 'PENDING':
            record.reports[name] = 'SUPPRESSED'
    return record


class FlightStore:
    def __init__(self, root, wake=lambda: None):
        self.path = Path(root) / 'current_flight.json'
        self.wake = wake
        self.status = 'ACTIVE'
        self.owner = self.pending = self.task = self.record = None
        self.write_count = 0
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            owner = exclusive_owner(self.path.with_suffix('.lock'))
            owner.__enter__()
            self.owner = owner
        except JournalOwned:
            self.status = 'RECORD IN USE'
        except OSError:
            self.status = 'STORAGE UNAVAILABLE'
        if self.owner:
            try:
                with self.path.open('rb') as stream:
                    raw = stream.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError('Flight record too large')
                self.record = decode(raw)
            except FileNotFoundError:
                pass
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.status = 'CHECK FLIGHT RECORD'

    def update(self, record):
        if not self.owner or self.status == 'CHECK FLIGHT RECORD':
            return
        self.pending = json.dumps({'version': 1, **asdict(record)}, ensure_ascii=True).encode()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._write_pending()
            return
        if self.task is None or self.task.done():
            self.task = loop.create_task(self._save())

    def _write(self, wire):
        temp = None
        if len(wire) > MAX_BYTES:
            raise OSError('Flight record too large')
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(wire)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def _result(self, status):
        if status == 'ACTIVE':
            self.write_count += 1
        if self.status != status:
            self.status = status
            self.wake()

    def _write_pending(self):
        wire, self.pending = self.pending, None
        try:
            self._write(wire)
        except OSError:
            self._result('SAVE FAILED')
        else:
            self._result('ACTIVE')

    async def _save(self):
        while self.pending is not None:
            wire, self.pending = self.pending, None
            try:
                await asyncio.to_thread(self._write, wire)
            except OSError:
                self._result('SAVE FAILED')
            else:
                self._result('ACTIVE')

    async def flush(self):
        if self.task is not None:
            await asyncio.shield(self.task)
        return self.owner is not None and self.status == 'ACTIVE'

    async def close(self):
        await self.flush()
        if self.owner is not None:
            self.owner.__exit__(None, None, None)
            self.owner = None
