"""One local DEMO periodic contract. No packets, callbacks, disk or network."""
from dataclasses import dataclass
from time import monotonic

from .position import Position
from .telemetry.model import State


@dataclass(frozen=True)
class Sample:
    contract: int
    utc_seconds: float
    latitude_deg: float
    longitude_deg: float
    pressure_altitude_ft: float


class PeriodicLab:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.serial = 0
        self.reset()

    def reset(self):
        self.state = 'OFF'
        self.owner = self.deadline = self.last = None
        self.interval = self.count = 0

    def offer(self, owner, interval=10):
        if (self.state != 'OFF' or not owner or type(interval) is not int
                or not 5 <= interval <= 3600):
            return False
        self.serial += 1
        self.owner, self.interval = owner, interval
        self.state = 'PENDING'
        return True

    def accept(self, owner, serial, position):
        if (owner != self.owner or serial != self.serial or self.state not in ('PENDING', 'SUSPENDED')
                or not self.sample(position)):
            return False
        self.state = 'ACTIVE'
        self.deadline = position.now + self.interval
        return True

    def cancel(self, owner, serial):
        if self.owner is None or self.owner != owner or self.serial != serial:
            return False
        self.reset()
        return True

    def sample(self, position):
        if position.state != State.CONNECTED or not position.read('aircraft_id').value:
            return None
        values = [position.read(field).value for field in
                  ('utc_seconds', 'latitude_deg', 'longitude_deg', 'pressure_altitude_ft')]
        if None not in values:
            return Sample(self.serial, *values)

    def tick(self, owner, snapshot):
        if self.state == 'OFF':
            return False
        if owner != self.owner:
            self.reset()
            return True
        if self.state != 'ACTIVE':
            return False
        now = self.clock()
        sample = self.sample(Position(snapshot, now))
        if sample is None:
            self.state, self.deadline = 'SUSPENDED', None
            return True
        if now < self.deadline:
            return False
        # Coalesce delayed callbacks. Never generate a backlog of reports.
        self.last = sample
        self.count += 1
        self.deadline = now + self.interval
        return True
