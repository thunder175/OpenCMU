"""Read-only, evidence-gated aircraft route adapters. No inferred waypoint passages."""
from dataclasses import dataclass
from math import isfinite

from .xplane_mapping import NativeField, native_text
from ..services.native_route import (
    Observation, Origin, Owner, RouteHistory, RouteSnapshot, WaypointEvent, Waypoint)


POINTS = frozenset(('active', 'previous', 'following'))
PREDICTIONS = frozenset(('active_eta', 'destination_eta'))
COUNTERS = frozenset(('occurrence', 'previous_occurrence', 'event_sequence'))
CONTROLS = frozenset(('build', 'revision', 'execution', 'discontinuity', 'cause')) | COUNTERS
QUANTITIES = frozenset(('altitude', 'fuel'))
ROLES = POINTS | PREDICTIONS | CONTROLS | QUANTITIES | {'destination', 'crossing'}
REQUIRED = frozenset(('build', 'revision', 'execution'))


@dataclass(frozen=True)
class Binding:
    role: str
    ref: NativeField
    unit: str
    evidence: str
    labels: tuple = ()

    def __post_init__(self):
        if (self.role not in ROLES or not self.ref.name or not self.evidence.strip()
                or self.ref.wire_type not in ('data', 'int', 'float', 'double')
                or self.ref.scale != 1 or self.ref.fallback or self.ref.first_index):
            raise ValueError('explicit verified scalar binding required')
        expected = {'altitude': ('ft pressure', 'ft MSL'), 'fuel': ('kg', 'lb'),
                    'discontinuity': ('bool',)}.get(self.role, ('text',))
        if self.role in POINTS:
            expected = ('fix',)
        elif self.role in PREDICTIONS | {'crossing'}:
            expected = ('s UTC',)
        elif self.role in COUNTERS:
            expected = ('index',)
        if self.unit not in expected:
            raise ValueError('unverified units')

    def decode(self, value):
        if self.ref.wire_type == 'data':
            value = native_text(value)
            if not value or len(value) > 80:
                raise ValueError('invalid native text')
        elif type(value) not in (int, float) or not isfinite(value):
            raise ValueError('invalid native scalar')
        if self.labels:
            value = dict(self.labels)[value]
        if self.role in POINTS:
            value = Waypoint.parse(value)
            if value is None:
                raise ValueError('invalid native waypoint')
        elif self.role in PREDICTIONS | {'crossing'}:
            if type(value) not in (int, float) or not 0 <= value < 86400:
                raise ValueError('invalid UTC prediction/observation')
        elif self.role in COUNTERS:
            if type(value) not in (int, float) or value < 0 or int(value) != value:
                raise ValueError('invalid route sequence')
            value = int(value)
        elif self.role == 'discontinuity':
            if value not in (0, 1) or type(value) not in (int, bool):
                raise ValueError('invalid route continuity')
            value = bool(value)
        elif self.role == 'execution':
            if value not in ('active', 'modified', 'unknown'):
                raise ValueError('invalid execution state')
        elif self.role == 'cause':
            if value not in ('passage', 'direct-to', 'manual', 'discontinuity'):
                raise ValueError('unknown sequencing cause')
        elif self.role in QUANTITIES:
            if type(value) not in (int, float) or not isfinite(value) or (
                    self.role == 'fuel' and value < 0):
                raise ValueError('invalid historical quantity')
        elif not isinstance(value, str) or not value.strip():
            raise ValueError('invalid route identity')
        return value


@dataclass(frozen=True)
class VerifiedContract:
    aircraft: str
    aircraft_path: str
    build: str
    bindings: tuple[Binding, ...]
    max_age: float
    coherence_evidence: str
    passage_evidence: str = ''
    fuel_definition: str = ''

    def __post_init__(self):
        roles = {item.role for item in self.bindings}
        if (self.aircraft not in ADAPTERS or not self.aircraft_path or not self.build
                or self.build.lower() == 'unknown' or not self.coherence_evidence.strip()
                or not isfinite(self.max_age) or not 0 < self.max_age <= 30
                or not REQUIRED <= roles or len(roles) != len(self.bindings)
                or len({item.ref.name for item in self.bindings}) != len(self.bindings)):
            raise ValueError('incomplete installed-aircraft contract')
        if roles & {'crossing', 'cause', 'event_sequence', 'altitude', 'fuel'}:
            if (not {'previous', 'previous_occurrence', 'event_sequence', 'cause'} <= roles
                    or not self.passage_evidence.strip()):
                raise ValueError('independently verified sequencing evidence required')
        if roles & QUANTITIES and 'crossing' not in roles:
            raise ValueError('historical quantities require observed passage UTC')
        if 'fuel' in roles and self.fuel_definition not in ('calculated', 'totalizer'):
            raise ValueError('verified historical Boeing fuel definition required')

    @property
    def specs(self):
        return {item.ref.name: item.ref for item in self.bindings}


class AircraftRouteAdapter:
    aircraft = ''

    def __init__(self, contract, history):
        if contract.aircraft != self.aircraft:
            raise ValueError('aircraft adapter mismatch')
        self.contract, self.history = contract, history
        self._baseline = False
        self._event_sequence = None

    def interrupt(self, now):
        self.history.interrupt(now)
        self._baseline = False
        self._event_sequence = None

    def ingest(self, raw, now):
        """Only a complete, installation-verified coherent packet can publish.

        Independent GETs and generic sparse caches do not establish an atomic
        aircraft sample. No cached values acquire a new sampling timestamp.
        """
        contract = self.contract
        if not set(raw).intersection(contract.specs):
            return False
        owner = self.history.owner
        if owner is None:
            return False
        try:
            build_binding = next(item for item in contract.bindings if item.role == 'build')
            if build_binding.ref.name in raw and build_binding.decode(raw[build_binding.ref.name]) != contract.build:
                self.history.bind(None)
                raise ValueError('installed build changed')
            values = {item.role: item.decode(raw[item.ref.name]) for item in contract.bindings}
            def observation(role):
                if role not in values:
                    return None
                binding = next(item for item in contract.bindings if item.role == role)
                origin = Origin.PREDICTED if role in PREDICTIONS else Origin.OBSERVED
                return Observation(values[role], binding.unit, origin, binding.ref.name, now, now,
                                   (binding.evidence,))
            snapshot = RouteSnapshot(
                owner, values['revision'], values['execution'], now,
                active=observation('active'), previous=observation('previous'),
                following=observation('following'), destination=observation('destination'),
                active_eta=observation('active_eta'), destination_eta=observation('destination_eta'),
                discontinuity=values.get('discontinuity', False), occurrence=values.get('occurrence'),
                previous_occurrence=values.get('previous_occurrence'))
            previous = self.history.snapshot
            # A gap needs a new baseline; a frozen review cannot survive recovery.
            continuous = (self._baseline and previous is not None
                          and 0 < now - previous.received < contract.max_age
                          and previous.revision == snapshot.revision
                          and previous.execution == snapshot.execution == 'active')
            if not continuous and self._baseline:
                self.interrupt(previous.received if previous is not None else now)
            accepted = (self.history.publish(snapshot) if not self.history.interrupted
                        else self.history.recover(snapshot))
            if not accepted:
                return False
            sequence = values.get('event_sequence')
            if continuous and sequence is not None and sequence != self._event_sequence:
                if self._event_sequence is None or sequence != self._event_sequence + 1:
                    self.interrupt(now)
                    return False  # A skipped/reset sequence is not a passage.
                cause = values['cause']
                crossing = observation('crossing') if cause == 'passage' else None
                event = WaypointEvent(
                    owner, snapshot.revision, sequence, values['previous_occurrence'],
                    values['previous'], cause, contract.passage_evidence, crossing,
                    observation('altitude') if crossing else None,
                    observation('fuel') if crossing else None)
                if not self.history.record(event, now, contract.max_age):
                    self.interrupt(now)
                    return False
            self._baseline = snapshot.execution == 'active'
            self._event_sequence = sequence
            return True
        except (ValueError, KeyError, TypeError, OverflowError):
            self.interrupt(now)
            return False


class FlightFactor757(AircraftRouteAdapter):
    aircraft = 'FF757'


class FlightFactor767(AircraftRouteAdapter):
    aircraft = 'FF767'


class Sparky747(AircraftRouteAdapter):
    aircraft = 'Sparky747'


ADAPTERS = {adapter.aircraft: adapter for adapter in (FlightFactor757, FlightFactor767, Sparky747)}

# Intentionally empty: catalogue names/source-only ND strings are not installed
# evidence. Add contracts here only after the installation worksheet is reviewed.
VERIFIED_INSTALLATIONS = ()


class NativeRoutes:
    """One route history per telemetry owner. No polling, persistence or sends."""
    def __init__(self, contracts=VERIFIED_INSTALLATIONS):
        self.contracts = tuple(contracts)
        self.history = RouteHistory()
        self.adapter = None
        self.leg = None
        self.context = None

    @property
    def specs(self):
        return {name: spec for contract in self.contracts for name, spec in contract.specs.items()}

    def bind_leg(self, leg):
        if leg != self.leg:
            self.leg = leg
            self.context = None
            self.adapter = None
            self.history.bind(None)

    def interrupt(self, now):
        if self.adapter:
            self.adapter.interrupt(now)

    def reset(self):
        self.history.bind(None)
        self.adapter = None
        self.context = None

    def ingest(self, raw, aircraft_path, generation, now):
        if not self.leg:
            return False
        matches = [contract for contract in self.contracts if contract.aircraft_path == aircraft_path]
        if len(matches) != 1:
            self.history.bind(None)
            self.adapter = None
            self.context = None
            return False
        contract = matches[0]
        context = (contract, aircraft_path, generation, self.leg)
        if self.context != context:
            self.history.bind(Owner(contract.build, aircraft_path, generation, self.leg))
            self.adapter = ADAPTERS[contract.aircraft](contract, self.history)
            self.context = context
        accepted = self.adapter.ingest(raw, now)
        if self.history.owner is None:
            self.adapter = None
            self.context = None
        return accepted

    def view(self, now):
        if self.adapter:
            return self.history.current(now, self.adapter.contract.max_age)

    def report_context(self, now):
        snapshot = self.view(now)
        if snapshot:
            return (snapshot.owner, snapshot.revision, snapshot.occurrence,
                    snapshot.previous_occurrence, self.history.continuity,
                    tuple(getattr(snapshot, name).value if getattr(snapshot, name) else None
                          for name in ('active', 'previous', 'following', 'destination')),
                    snapshot.discontinuity)

    def defaults(self, current_altitude, now):
        from ..services.position import Value, Source, normalize
        from ..services.telemetry.model import Quality

        snapshot = self.view(now)
        if snapshot is None:
            return {}
        max_age = self.adapter.contract.max_age
        result = {}

        def put(name, text, observation, *, predicted=False):
            normalized = normalize(name, text)
            if normalized:
                result[name] = Value(normalized, Source.PREDICTED if predicted else Source.DERIVED,
                                     Quality.VALID, predicted=predicted,
                                     waypoint_kind=observation.value.kind if isinstance(
                                         observation.value, Waypoint) else None,
                                     provenance=(observation,))

        def utc(value):
            seconds = int(value)
            return f'{seconds // 3600:02}{seconds // 60 % 60:02}Z'

        for role, name in (('active', 'to'), ('previous', 'last'), ('following', 'next')):
            field = snapshot.fresh_field(role, now, max_age)
            if field:
                put(name, field.value.text, field)
        for role, name in (('active_eta', 'eta'), ('destination_eta', 'dest')):
            field = snapshot.fresh_field(role, now, max_age)
            if field:
                put(name, utc(field.value), field, predicted=True)
        previous = snapshot.fresh_field('previous', now, max_age)
        if previous and snapshot.previous_occurrence is not None:
            event = next((event for event in reversed(self.history.events)
                          if event.revision == snapshot.revision
                          and event.occurrence == snapshot.previous_occurrence
                          and event.waypoint == previous.value), None)
            if event and event.cause == 'passage' and event.crossing:
                put('ata', utc(event.crossing.value), event.crossing)
                # The Boeing LAST ALT field is pressure altitude. Geometric MSL
                # remains in history; converting it to a flight level is unsafe.
                if not current_altitude and event.altitude and event.altitude.unit == 'ft pressure':
                    put('alt', f'FL{round(event.altitude.value / 100):03}', event.altitude)
        return result
