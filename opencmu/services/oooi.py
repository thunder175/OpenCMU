"""Shared gate-to-gate flight records and OOOI lifecycle."""
from dataclasses import dataclass, field
from enum import StrEnum
import re
from uuid import uuid4

DAY = 86400
EVENTS = ('OUT', 'OFF', 'ON', 'IN')


class Phase(StrEnum):
    IDLE = 'NO ACTIVE FLIGHT'
    PREFLIGHT = 'PREDEPARTURE'
    TAXI_OUT = 'OUT CAPTURED'
    AIRBORNE = 'AIRBORNE'
    TAXI_IN = 'LANDED / TAXI IN'
    AT_GATE = 'IN CAPTURED'
    COMPLETE = 'FLIGHT COMPLETE'


PHASES = (Phase.PREFLIGHT, Phase.TAXI_OUT, Phase.AIRBORNE, Phase.TAXI_IN, Phase.AT_GATE)


def utc_text(seconds, *, precise=False):
    if seconds is None:
        return '----'
    hours, remainder = divmod(int(seconds) % DAY, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:02d}{minutes:02d}{seconds:02d}Z' if precise else f'{hours:02d}{minutes:02d}Z'


@dataclass(frozen=True, slots=True)
class Event:
    at: float
    confirmed: float | None
    method: str
    provider: str
    fuel_kg: float | None = None
    position: tuple[float, float] | None = None
    landing: dict | None = None


@dataclass(slots=True)
class FlightRecord:
    identifier: str
    flight: str
    origin: str
    destination: str
    aircraft: str = ''
    events: dict[str, Event] = field(default_factory=dict)
    reports: dict[str, str] = field(default_factory=dict)
    complete: bool = False

    @property
    def phase(self):
        return Phase.COMPLETE if self.complete else PHASES[len(self.events)]

    def elapsed(self, first, last):
        if first in self.events and last in self.events:
            return self.events[last].at - self.events[first].at

    def fuel_used(self, first, last):
        if first in self.events and last in self.events:
            before, after = self.events[first].fuel_kg, self.events[last].fuel_kg
            if before is not None and after is not None:
                return before - after


class Lifecycle:
    def __init__(self, changed=None):
        self.record = None
        self.changed = changed or (lambda: None)

    @property
    def phase(self):
        return self.record.phase if self.record else Phase.IDLE

    def start(self, flight, origin, destination):
        if self.record and not self.record.complete:
            raise ValueError('FINISH CURRENT LEG')
        if not re.fullmatch(r'[A-Z0-9]{2,12}', flight or ''):
            raise ValueError('ENTER FLIGHT NUMBER')
        if not all(re.fullmatch(r'[A-Z0-9]{4}', airport or '') for airport in (origin, destination)):
            raise ValueError('ENTER ORIGIN AND DEST')
        self.record = FlightRecord(uuid4().hex, flight, origin, destination)
        self.changed()

    def capture(self, name, event, *, correction=False):
        record = self.record
        if record is None or (record.complete and not correction) or name not in EVENTS:
            raise ValueError('NO ACTIVE EVENT')
        index = EVENTS.index(name)
        if correction:
            if name not in record.events:
                raise ValueError('EVENT NOT CAPTURED')
        elif index != len(record.events):
            raise ValueError('EVENT OUT OF ORDER')
        previous = record.events.get(EVENTS[index - 1]) if index else None
        following = record.events.get(EVENTS[index + 1]) if index < len(EVENTS) - 1 else None
        if (previous and event.at < previous.at) or (following and event.at > following.at):
            raise ValueError('TIME OUT OF SEQUENCE')
        record.events[name] = event
        self.changed()

    def finish(self):
        if self.phase != Phase.AT_GATE:
            raise ValueError('IN NOT CAPTURED')
        self.record.complete = True
        self.changed()
