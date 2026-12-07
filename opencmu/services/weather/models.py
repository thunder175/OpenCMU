"""Provider-independent weather data for flight simulation."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import re

AIRPORT = re.compile(r'[A-Z]{4}')
POLICIES = ('AUTO', 'VATSIM', 'REAL')
TYPES = ('DEPARTURE', 'ARRIVAL')
TYPE_LABELS = {'DEPARTURE': 'DEP', 'ARRIVAL': 'ARR'}
LEGACY_POLICIES = {'VATSIM ONLY': 'VATSIM', 'REAL WORLD': 'REAL', 'ATIS.INFO': 'REAL',
                   'ATIS.GURU': 'REAL', 'FAA D-ATIS ONLY': 'REAL'}
OBSOLETE_SETTINGS = ('historical', 'age_mode', 'warning_minutes', 'max_auto_minutes',
                     'allow_age_unverified_real_weather')
KINDS = ('ARRIVAL', 'DEPARTURE', 'COMBINED', 'UNSPECIFIED')
MAX_TEXT = 16000
STATION_ID = re.compile(r'([A-Z]{4})_(?:([AD])(?:_ATIS)?|ATIS)')
MAX_STATIONS = 10


def bulletin_product(text):
    """Recognize legacy INFO records that predate explicit weather metadata."""
    heading = ' '.join(text[:100].upper().split())
    if re.match(r'^(?:TAF\b|[A-Z]{4} (?:\d{6}Z )?\d{4}/\d{4}\b)', heading):
        return 'TAF'
    if re.match(r'^(?:METAR\b|SPECI\b|[A-Z]{4} \d{6}Z\b)', heading):
        return 'METAR'
    if re.match(r'^(?:[A-Z]{3,4} )?(?:(?:ARRIVAL|DEPARTURE|ARR|DEP|COMBINED) )?(?:D-)?ATIS\b', heading):
        return 'ATIS'
    return ''


@dataclass(frozen=True)
class Station:
    ident: str
    selector_only: bool = field(default=False, compare=False)

    def __post_init__(self):
        match = STATION_ID.fullmatch(self.ident)
        if not match:
            raise ValueError('INVALID ATIS STATION')
        if match[2] and not self.ident.endswith('_ATIS'):
            object.__setattr__(self, 'ident', self.ident + '_ATIS')

    @property
    def airport(self):
        return self.ident[:4]

    @property
    def kind(self):
        direction = STATION_ID.fullmatch(self.ident)[2]
        return {'A': 'ARRIVAL', 'D': 'DEPARTURE'}.get(direction, 'UNSPECIFIED')

    @property
    def selector(self):
        return self.ident[:6] if self.kind != 'UNSPECIFIED' else self.ident



def utcnow():
    return datetime.now(timezone.utc)


def parse_utc(value):
    """Accept a timestamp only when it carries a date and explicit timezone."""
    if not isinstance(value, str) or not re.fullmatch(
        r'\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,9})?)?(?:Z|[+-]\d\d:\d\d)', value
    ):
        return None
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except ValueError:
        return None


def clock_hint(value):
    return value if isinstance(value, str) and re.fullmatch(r'(?:[01]\d|2[0-3]):?[0-5]\dZ?', value) else ''


@dataclass(frozen=True)
class Settings:
    policy: str = 'AUTO'
    report_type: str = 'DEPARTURE'
    real_world_fallback: bool = True

    @classmethod
    def load(cls, values):
        if not isinstance(values, dict):
            return cls()
        policy = str(values.get('policy', '')).strip().upper()
        policy = LEGACY_POLICIES.get(policy, policy)
        report_type = str(values.get('report_type', '')).strip().upper()
        report_type = {'DEP': 'DEPARTURE', 'ARR': 'ARRIVAL'}.get(report_type, report_type)
        fallback = values.get('real_world_fallback')
        return cls(policy if policy in POLICIES else 'AUTO', report_type if report_type in TYPES else 'DEPARTURE',
                   fallback if type(fallback) is bool else True)


@dataclass(frozen=True)
class Request:
    airport: str
    policy: str
    report_type: str

    def __post_init__(self):
        if not isinstance(self.airport, str) or not AIRPORT.fullmatch(self.airport):
            raise ValueError('INVALID AIRPORT')
        if self.policy not in POLICIES or self.report_type not in TYPES:
            raise ValueError('INVALID WEATHER OPTIONS')


@dataclass(frozen=True)
class Report:
    provider: str
    airport: str
    kind: str
    text: str
    retrieved_at: datetime
    issued_at: datetime | None = None
    received_at: datetime | None = None
    reported_time: str = ''
    code: str = ''
    real_world: bool = False
    product: str = 'ATIS'
    synthetic: bool = False
    source_updated_at: str | None = None
    station: str = ''
    selector: str = ''

    def age(self, now):
        if self.issued_at is None or self.issued_at > now:
            return None
        return (now - self.issued_at).total_seconds() / 60

    def metadata(self):
        return {
            'product': self.product, 'provider': self.provider, 'airport': self.airport, 'type': self.kind,
            'station': self.station, 'selector': self.selector, 'code': self.code, 'reported_time': self.reported_time, 'real_world': self.real_world,
            'issued_at': self.issued_at.isoformat() if self.issued_at else None,
            'received_at': self.received_at.isoformat() if self.received_at else None,
            'retrieved_at': self.retrieved_at.isoformat(),
            'source_updated_at': self.source_updated_at,
            'synthetic': self.synthetic,
        }


@dataclass(frozen=True)
class Result:
    status: str
    reports: tuple[Report, ...] = ()
    stations: tuple[Station, ...] = ()
