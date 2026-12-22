"""Local Boeing report observations. No transport or route inference."""
from dataclasses import dataclass
from enum import StrEnum
import re

from .structured_atc import Field
from .telemetry.model import FRESH_SECONDS, Quality, Snapshot, State, checked


class Source(StrEnum):
    OBSERVED = 'OBS'
    DERIVED = 'CALC'
    MANUAL = 'MAN'
    UNAVAILABLE = 'N/A'
    PREDICTED = 'PRED'


class WaypointKind(StrEnum):
    NAMED = 'NAMED'
    GEOGRAPHIC = 'GEOGRAPHIC'


# Explicit hemispheres, degrees and optional minutes with at most one decimal.
_LAT = r'([0-9]{2})([0-9]{2}(?:\.[0-9])?)?'
_LON = r'([0-9]{3})([0-9]{2}(?:\.[0-9])?)?'
_SUFFIX = re.compile(_LAT + '([NS])' + _LON + '([EW])')
_PREFIX = re.compile('([NS])' + _LAT + '([EW])' + _LON)


def _axis(degrees, minutes, hemisphere, limit):
    # Integer tenths avoid rounding a point over the pole or date line.
    whole, _, fraction = (minutes or '00').partition('.')
    tenths = int(whole) * 10 + int(fraction or 0)
    if tenths >= 600 or int(degrees) * 600 + tenths > limit * 600:
        return None
    suffix = f'{whole}.{fraction}' if tenths % 10 else whole if tenths else ''
    return degrees + suffix + hemisphere


@dataclass(frozen=True)
class Waypoint:
    kind: WaypointKind
    text: str

    @classmethod
    def parse(cls, text):
        if not isinstance(text, str) or not text.isascii() or not text.isprintable():
            return None
        text = text.strip().upper()
        if match := _SUFFIX.fullmatch(text):
            lat, lm, ns, lon, om, ew = match.groups()
        elif match := _PREFIX.fullmatch(text):
            ns, lat, lm, ew, lon, om = match.groups()
        else:
            # Reserve numeric-leading shorthand and partial axes for rejection.
            if (re.fullmatch('[A-Z][A-Z0-9]{1,4}', text)
                    and not re.match('[NSEW][0-9]', text)):
                return cls(WaypointKind.NAMED, text)
            return None
        northing = _axis(lat, lm, ns, 90)
        easting = _axis(lon, om, ew, 180)
        if northing and easting:
            return cls(WaypointKind.GEOGRAPHIC, northing + easting)
        return None


@dataclass(frozen=True)
class Value:
    value: str | float | None = None
    source: Source = Source.UNAVAILABLE
    quality: Quality = Quality.UNAVAILABLE
    predicted: bool = False
    waypoint_kind: WaypointKind | None = None
    provenance: tuple = ()


EMPTY = Value()


@dataclass(frozen=True)
class Position:
    snapshot: Snapshot
    now: float
    route: object = None

    @property
    def context(self):
        s = self.snapshot
        return s.simulator, s.provider, s.mapping, s.generation, s.value('aircraft_id')

    @property
    def state(self):
        s = self.snapshot
        if s.state != State.CONNECTED:
            return s.state
        if s.sampled_at is None or not 0 <= self.now - s.sampled_at < FRESH_SECONDS:
            return State.STALE
        if s.value('paused') is not False or s.value('replay') is not False:
            return State.UNAVAILABLE
        return State.CONNECTED

    def read(self, name):
        r = self.snapshot.readings.get(name)
        if not r:
            return EMPTY  # Includes assigned/selected level, heading, track and route.
        if r.quality != Quality.VALID:
            return Value(quality=r.quality)
        if self.state != State.CONNECTED:
            return Value(quality=Quality.STALE) if self.state == State.STALE else EMPTY
        value = checked(name, r.value, None)
        if value is None:
            return Value(quality=Quality.INVALID)
        return Value(value, Source.OBSERVED, Quality.VALID)

    def defaults(self, current_altitude):
        result = {}

        def put(name, text):
            if value := normalize(name, text):
                result[name] = Value(value, Source.DERIVED, Quality.VALID)

        altitude = self.read('pressure_altitude_ft').value
        if current_altitude and altitude is not None:
            put('alt', f'FL{round(altitude / 100):03}')
        speed = self.read('indicated_airspeed_kt').value
        if speed is not None:
            put('speed', str(round(speed)))
        temp = self.read('oat_c').value
        if temp is not None:
            put('temp', str(round(temp)))
        direction = self.read('wind_from_true_deg').value
        wind = self.read('wind_speed_kt').value
        if direction is not None and wind is not None:
            put('wind', f'{round(direction) % 360:03}/{round(wind)}')
        if self.route is not None and self.state == State.CONNECTED:
            result.update(self.route.defaults(current_altitude, self.now))
        return result

    @property
    def route_context(self):
        if self.route is not None and self.state == State.CONNECTED:
            return self.route.report_context(self.now)


# Time to inspect a frozen local draft. Input health still uses FRESH_SECONDS.
REVIEW_SECONDS = 90

# Local exercise requirements only. ETA and DEST are crew predictions.
WAYPOINTS = ('last', 'to', 'next')
REQUIRED = ('last', 'ata', 'alt', 'speed', 'to', 'eta', 'next')
FIELDS = (*REQUIRED, 'dest', 'temp', 'wind')


def normalize(name, text):
    if not isinstance(text, str) or not text.isascii() or not text.isprintable():
        return None
    text = text.strip().upper()
    if name in WAYPOINTS:
        point = Waypoint.parse(text)
        return point.text if point else None
    if name in ('ata', 'eta', 'dest') and re.fullmatch(r'(?:[01][0-9]|2[0-3])[0-5][0-9]Z?', text):
        return text[:4] + 'Z'
    if name == 'speed':
        return Field.SPEED.normalize(text)
    if name == 'alt':
        return Field.LEVEL.normalize(text)
    if name == 'temp' and re.fullmatch(r'[+-]?[0-9]{1,3}', text) and -120 <= int(text) <= 80:
        return str(int(text))
    if name == 'wind' and re.fullmatch(r'[0-9]{3}/[0-9]{1,3}', text):
        direction, speed = map(int, text.split('/'))
        if direction <= 360 and speed <= 400:
            return f'{direction % 360:03}/{speed:03}'
    return None


@dataclass(frozen=True)
class Report:
    context: tuple
    current_altitude: bool
    entries: tuple[tuple[str, Value], ...]
    sampled_at: float | None
    frozen_at: float
    route_context: tuple | None = None

    @property
    def complete(self):
        return dict(self.entries).keys() >= set(REQUIRED)

    def valid(self, position, context):
        if self.context != context or not self.complete:
            return False
        if not 0 <= position.now - self.frozen_at < REVIEW_SECONDS:
            return False
        if self.route_context is not None and self.route_context != position.route_context:
            return False
        if self.sampled_at is None:
            return True
        if position.state != State.CONNECTED or position.snapshot.sampled_at < self.sampled_at:
            return False
        defaults = position.defaults(self.current_altitude)
        return all(name in defaults and (not value.provenance or defaults[name].provenance)
                   for name, value in self.entries if value.source in (Source.DERIVED, Source.PREDICTED))

    def summary(self):
        alt = 'CURRENT ALT' if self.current_altitude else 'LAST ALT'
        return 'LOCAL POS REPORT DEMO ' + ' '.join(
            f'{alt if key == "alt" else key.upper()} {item.value} {item.source}'
            for key, item in self.entries)


def compose(position, context, current_altitude, manual):
    values = position.defaults(current_altitude)
    # A crew replacement of the waypoint cannot inherit another point's
    # observed history or prediction. The crew may enter those fields too.
    for point, associated in (('last', ('ata',) if current_altitude else ('ata', 'alt')),
                              ('to', ('eta',))):
        if point in manual and (point not in values or manual[point] != values[point].value):
            for name in associated:
                if name in values and values[name].provenance:
                    del values[name]
    for name, text in manual.items():
        if name in WAYPOINTS:
            point = Waypoint.parse(text)
            if point is None:
                raise ValueError('Invalid position waypoint')
            values[name] = Value(point.text, Source.MANUAL, Quality.VALID, waypoint_kind=point.kind)
            continue
        value = normalize(name, text)
        if value is None:
            raise ValueError('Invalid position field')
        values[name] = Value(value, Source.MANUAL, Quality.VALID, predicted=name in ('eta', 'dest'))
    sampled = any(v.source in (Source.DERIVED, Source.PREDICTED) for v in values.values())
    return Report(context, current_altitude, tuple((k, values[k]) for k in FIELDS if k in values),
                  position.snapshot.sampled_at if sampled else None, position.now,
                  position.route_context if any(v.provenance for v in values.values()) else None)
