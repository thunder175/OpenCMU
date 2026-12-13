"""Immutable, unit-normalized snapshots shared by simulator providers."""
from dataclasses import dataclass, field, replace
from enum import StrEnum
from time import monotonic
from types import MappingProxyType
from typing import Mapping, Protocol


class Quality(StrEnum):
    VALID = 'VALID'
    UNSUPPORTED = 'UNSUPPORTED'
    MISSING = 'MISSING'
    INVALID = 'INVALID'
    STALE = 'STALE'
    UNAVAILABLE = 'UNAVAILABLE'


class State(StrEnum):
    DISABLED = 'DISABLED'
    UNAVAILABLE = 'UNAVAILABLE'
    CONNECTING = 'CONNECTING'
    CONNECTED = 'CONNECTED'
    DISCONNECTED = 'DISCONNECTED'
    CHANGED = 'CONTEXT CHANGED'
    PAUSED = 'PAUSED'
    REPLAY = 'REPLAY'
    STALE = 'STALE'


# Normalized field names define the provider contract. See TELEMETRY_ICD.md.
TEXT = ('aircraft_id', 'icao_type')
FLAGS = ('on_ground', 'paused', 'replay', 'beacon_on')
BOUNDS = {
    'latitude_deg': (-90, 90),
    'longitude_deg': (-180, 180),
    'altitude_msl_ft': (-2000, 150000),
    'ground_speed_kt': (0, 3000),
    'true_airspeed_kt': (0, 3000),
    'mach': (0, 10),
    'parking_brake': (0, 1),
    'fuel_kg': (0, 1_000_000),
    'gross_weight_kg': (1, 2_000_000),
    'oat_c': (-120, 80),
    'wind_from_true_deg': (0, 360),
    'wind_speed_kt': (0, 400),
    'utc_seconds': (0, 86400),
    'flight_clock': (0, 1e9),
    'uptime': (0, 1e9),
    'vertical_speed_fpm': (-50000, 50000),
    'indicated_airspeed_kt': (0, 1500),
    'pressure_altitude_ft': (-4000, 150000),
    'simulation_rate': (0, 128),
    'raw_vertical_speed_fpm': (-50000, 50000),
    'normal_g': (-30, 30),
    'agl_ft': (-100, 150000),
}
ENGINE_ARRAYS = ('engine_running', 'engine_fuel_flow_kgph', 'engine_n1_pct', 'engine_n2_pct')
FIELDS = (*TEXT, *BOUNDS, *FLAGS, 'engine_count', *ENGINE_ARRAYS)
MAX_ENGINES = 16
FRESH_SECONDS = 4.0


@dataclass(frozen=True, slots=True)
class Reading:
    quality: Quality
    value: str | float | int | bool | tuple | None = None


UNSUPPORTED = Reading(Quality.UNSUPPORTED)
MISSING = Reading(Quality.MISSING)
INVALID = Reading(Quality.INVALID)
STALE = Reading(Quality.STALE)
NO_VALUES = MappingProxyType(dict.fromkeys(FIELDS, Reading(Quality.UNAVAILABLE)))


@dataclass(frozen=True, slots=True)
class Snapshot:
    simulator: str
    provider: str
    mapping: str
    state: State
    generation: int = 0
    sampled_at: float | None = None
    readings: Mapping[str, Reading] = field(default_factory=lambda: NO_VALUES)
    error: str = ''

    def value(self, field):
        return self.readings[field].value

    def age(self, now=None):
        if self.sampled_at is not None:
            return max(0.0, (monotonic() if now is None else now) - self.sampled_at)

    @property
    def supported_count(self):
        return sum(reading.quality not in (Quality.UNSUPPORTED, Quality.UNAVAILABLE)
                   for reading in self.readings.values())

    @property
    def unavailable_count(self):
        return sum(reading.quality != Quality.VALID for reading in self.readings.values())


class TelemetryProvider(Protocol):
    def snapshot(self) -> Snapshot: ...


def number(value, lower, upper):
    # Bounds exclude NaN and infinities and avoid coercing strings or booleans.
    return type(value) in (float, int) and lower <= value <= upper


def checked(field, value, engine_count):
    if field in TEXT:
        if isinstance(value, str) and value.isprintable() and 0 < len(value) <= 256:
            return value
    elif field in FLAGS:
        if type(value) is bool:
            return value
    elif field == 'engine_count':
        if type(value) is int and 0 <= value <= MAX_ENGINES:
            return value
    elif field in ENGINE_ARRAYS:
        if isinstance(value, (list, tuple)) and engine_count is not None and len(value) == engine_count:
            if field == 'engine_running' and all(type(member) is bool for member in value):
                return tuple(value)
            if field != 'engine_running':
                upper = 100000 if field == 'engine_fuel_flow_kgph' else 160
                if all(number(member, 0, upper) for member in value):
                    return tuple(value)
    elif number(value, *BOUNDS[field]) and not (field == 'utc_seconds' and value == 86400):
        return value % 360 if field == 'wind_from_true_deg' else value
    return None


class NullTelemetry:
    def __init__(self, state=State.DISABLED, error=''):
        self._snapshot = Snapshot('NONE', 'NONE', 'NONE', state, error=error)

    def snapshot(self):
        return self._snapshot


class TelemetryStore:
    """One latest sample, replaced wholesale on a generation boundary."""

    def __init__(self, simulator, provider, mapping, *, clock=monotonic):
        self.clock = clock
        self._current = Snapshot(simulator, provider, mapping, State.UNAVAILABLE)

    @property
    def generation(self):
        return self._current.generation

    def reset(self, state, *, error='', new_context=False):
        self._current = replace(self._current, state=state, sampled_at=None, readings=NO_VALUES,
                                generation=self._current.generation + int(new_context), error=error)

    def publish(self, values, supported, sampled_at, *, mapping=None, error=''):
        engine_count = checked('engine_count', values.get('engine_count'), None)
        readings = {}
        for field in FIELDS:
            if field not in supported:
                reading = UNSUPPORTED
            elif field not in values or (field in ENGINE_ARRAYS and engine_count is None):
                reading = MISSING
            else:
                value = checked(field, values[field], engine_count)
                reading = Reading(Quality.VALID, value) if value is not None else INVALID
            readings[field] = reading
        state = (State.REPLAY if readings['replay'].value else
                 State.PAUSED if readings['paused'].value else State.CONNECTED)
        self._current = replace(self._current, state=state, sampled_at=sampled_at,
                                readings=MappingProxyType(readings), mapping=mapping or self._current.mapping,
                                error=error)

    def _stale(self, error):
        readings = {name: STALE if item.quality == Quality.VALID else item
                    for name, item in self._current.readings.items()}
        return replace(self._current, state=State.STALE, readings=MappingProxyType(readings), error=error)

    def mark_stale(self, error):
        self._current = self._stale(error)

    def snapshot(self):
        current = self._current
        age = current.age(self.clock())
        if current.state != State.STALE and age is not None and age >= FRESH_SECONDS:
            return self._stale('NO NATIVE UPDATES')
        return current
