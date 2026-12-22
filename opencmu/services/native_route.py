"""Aircraft-independent route observations. Times are monotonic unless marked UTC."""
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

from .position import Waypoint
from .telemetry.model import Quality


class Origin(StrEnum):
    OBSERVED = 'observed'
    DERIVED = 'derived'
    PREDICTED = 'predicted'
    MANUAL = 'manual'
    UNAVAILABLE = 'unavailable'


@dataclass(frozen=True)
class Observation:
    value: str | float | Waypoint | None
    unit: str
    origin: Origin
    source: str
    sampled: float
    received: float
    inputs: tuple[str, ...] = ()
    quality: Quality = Quality.VALID

    def __post_init__(self):
        if not self.source or not self.unit or not isinstance(self.origin, Origin):
            raise ValueError('missing source metadata')
        if not all(map(isfinite, (self.sampled, self.received))) or self.sampled > self.received:
            raise ValueError('invalid observation time')
        if not isinstance(self.quality, Quality) or (self.quality == Quality.VALID) != (self.value is not None):
            raise ValueError('unusable observations must omit the value')
        if (self.value is None) != (self.origin == Origin.UNAVAILABLE):
            raise ValueError('missing value requires unavailable origin')
        if self.origin == Origin.DERIVED and not self.inputs:
            raise ValueError('derived value requires input sources')
        if isinstance(self.value, float) and not isfinite(self.value):
            raise ValueError('nonfinite observation')


@dataclass(frozen=True)
class Owner:
    aircraft_build: str
    instance: str
    generation: int
    leg: str

    def __post_init__(self):
        if not all((self.aircraft_build, self.instance, self.leg)) or self.generation < 0:
            raise ValueError('incomplete route owner')


@dataclass(frozen=True)
class RouteSnapshot:
    owner: Owner
    revision: str
    execution: str
    received: float
    active: Observation | None = None
    following: Observation | None = None
    destination: Observation | None = None
    active_eta: Observation | None = None
    destination_eta: Observation | None = None
    discontinuity: bool = False
    occurrence: int | None = None
    previous: Observation | None = None
    previous_occurrence: int | None = None

    def fresh_field(self, name, now, max_age):
        if name not in ('active', 'previous', 'following', 'destination', 'active_eta', 'destination_eta'):
            raise KeyError(name)
        field = getattr(self, name)
        if (self.execution == 'active' and field and field.value is not None
                and 0 <= now - self.received < max_age and 0 <= now - field.sampled < max_age):
            return field

    def __post_init__(self):
        if not self.revision or any(value is not None and (type(value) is not int or value < 0)
                                    for value in (self.occurrence, self.previous_occurrence)):
            raise ValueError('invalid route revision or occurrence')
        if self.execution not in ('active', 'modified', 'unknown') or not isfinite(self.received):
            raise ValueError('invalid snapshot')
        if self.discontinuity and self.following and self.following.value is not None:
            raise ValueError('following leg across discontinuity')
        if self.destination and self.destination.value is not None and not isinstance(self.destination.value, str):
            raise ValueError('destination identifier required')
        for point in (self.active, self.previous, self.following):
            if point and point.value is not None and not isinstance(point.value, Waypoint):
                raise ValueError('typed waypoint required')
        for eta, target in ((self.active_eta, self.active), (self.destination_eta, self.destination)):
            if eta and eta.value is not None:
                if not target or target.value is None or eta.origin != Origin.PREDICTED:
                    raise ValueError('prediction requires target')
                check_utc(eta)
        for field in (self.active, self.previous, self.following, self.destination, self.active_eta, self.destination_eta):
            if field and field.received > self.received:
                raise ValueError('future observation')


def check_utc(field):
    if field.unit != 's UTC' or type(field.value) not in (int, float) or not 0 <= field.value < 86400:
        raise ValueError('invalid UTC seconds of day')


@dataclass(frozen=True)
class WaypointEvent:
    owner: Owner
    revision: str
    sequence: int
    occurrence: int
    waypoint: Waypoint
    cause: str
    evidence: str
    crossing: Observation | None = None
    altitude: Observation | None = None
    fuel: Observation | None = None

    def __post_init__(self):
        if self.sequence < 0 or self.occurrence < 0 or not self.revision:
            raise ValueError('invalid event identity')
        if self.cause not in ('passage', 'direct-to', 'manual', 'discontinuity') or not self.evidence:
            raise ValueError('explicit event evidence required')
        if not isinstance(self.waypoint, Waypoint):
            raise ValueError('event waypoint required')
        if self.cause == 'passage' and not self.crossing:
            raise ValueError('passage requires observed crossing time')
        if self.crossing:
            check_utc(self.crossing)
            if self.cause != 'passage' or self.crossing.origin != Origin.OBSERVED:
                raise ValueError('observed passage required')
        for field, units in ((self.altitude, ('ft pressure', 'ft MSL')), (self.fuel, ('kg', 'lb'))):
            if field and field is self.fuel and type(field.value) in (float, int) and field.value < 0:
                raise ValueError('negative historical fuel')
            if field and (not self.crossing or field.sampled != self.crossing.sampled
                          or field.origin != Origin.OBSERVED or field.unit not in units
                          or type(field.value) not in (float, int)):
                raise ValueError('historical quantity requires a passage-aligned observation')


class RouteHistory:
    """One owner, explicit binding on lifecycle changes and monotonic event sequence per leg."""
    def __init__(self):
        self.bind(None)

    def bind(self, owner):
        if owner is not None and owner == getattr(self, 'owner', None):
            return
        self.continuity = getattr(self, 'continuity', 0) + 1
        self._occurrence_revision = None
        self._occurrence = -1
        self._interrupted = False
        self._recovered_at = float("-inf")
        self.owner = owner
        self.snapshot = None
        self._last_received = float("-inf")
        self._events = deque(maxlen=32)
        self._sequence = -1

    @property
    def events(self):
        return tuple(self._events)

    def interrupt(self, at=None):
        if at is not None:
            if not isfinite(at):
                raise ValueError('invalid continuity timestamp')
            self._last_received = max(self._last_received, at)
        self._interrupted = True
        self.continuity += 1
        self.snapshot = None

    @property
    def interrupted(self):
        return self._interrupted

    def recover(self, snapshot):
        """Accept an adapter-confirmed coherent baseline after an interruption."""
        if (not self._interrupted or snapshot.execution != 'active'
                or snapshot.owner != self.owner or snapshot.received <= self._last_received):
            return False
        for field in (snapshot.active, snapshot.previous, snapshot.following, snapshot.destination,
                      snapshot.active_eta, snapshot.destination_eta):
            if field and field.value is not None and field.sampled <= self._last_received:
                return False
        self._interrupted = False
        self._recovered_at = snapshot.received
        return self.publish(snapshot)

    def publish(self, snapshot):
        if self._interrupted or self.owner is None or snapshot.owner != self.owner:
            return False
        if snapshot.received <= self._last_received:
            return False
        self._last_received = snapshot.received
        self.snapshot = snapshot
        return True

    def current(self, now, max_age):
        snapshot = self.snapshot
        if snapshot and snapshot.execution == 'active' and 0 <= now - snapshot.received < max_age:
            return snapshot

    def record(self, event, now, max_age):
        snapshot = self.current(now, max_age)
        if (not snapshot or event.owner != self.owner or event.revision != snapshot.revision
                or event.sequence <= self._sequence):
            return False
        if any(field and field.received > now for field in (event.crossing, event.altitude, event.fuel)):
            return False
        if event.crossing and not (0 <= now - event.crossing.sampled < max_age
                                   and 0 <= now - event.crossing.received < max_age):
            return False
        if event.crossing and event.crossing.sampled < self._recovered_at:
            return False
        if event.revision == self._occurrence_revision and event.occurrence <= self._occurrence:
            return False
        if any((prior.revision, prior.occurrence) == (event.revision, event.occurrence)
               for prior in self._events):
            return False
        self._occurrence_revision = event.revision
        self._occurrence = event.occurrence
        self._events.append(event)
        self._sequence = event.sequence
        return True
