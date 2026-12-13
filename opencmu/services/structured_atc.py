"""Structured CPDLC request values for local fixtures and live simulation."""
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
import re


def normalize_request(kind, value, *, flight_level=False):
    """Return a normalized simulator entry or None for an invalid field."""
    if not isinstance(value, str):
        return None
    value = ' '.join(value.upper().split())
    if kind == 'ALTITUDE':
        if not flight_level:
            value = value.removesuffix(' FT') if re.fullmatch('[0-9]+ FT', value) else value
        if flight_level:
            if re.fullmatch(r'[0-9]{3}', value):
                value = 'FL' + value
            elif re.fullmatch(r'[0-9]{3}00', value):
                value = 'FL' + value[:3]
        if re.fullmatch(r'FL[0-9]{3}', value) and 180 <= int(value[2:]) <= 450:
            return value
        if not flight_level and re.fullmatch(r'[0-9]{4,5}', value) and 1000 <= int(value) <= 45000 and int(value) % 100 == 0:
            return f'{int(value)} FT'
    elif kind == 'SPEED':
        if value.startswith('.'):
            value = 'M' + value
        value = value.removesuffix(' KT')
        if re.fullmatch(r'[0-9]{3}', value) and 100 <= int(value) <= 400:
            return f'{int(value)} KT'
        if re.fullmatch(r'M\.[0-9]{2}', value) and 40 <= int(value[2:]) <= 95:
            return value
    elif kind == 'ROUTE':
        if len(value) <= 24 and re.fullmatch(r'[A-Z0-9]{2,5}(?: [A-Z0-9]{2,5})*', value):
            if all(any(char.isalpha() for char in token) for token in value.split()):
                return value
    elif kind == 'VOICE' and not value:
        return ''
    return None


class Field(Enum):
    LEVEL = 'flight level'
    SPEED = 'IAS or Mach'
    FIX = 'single fix'
    HEADING = 'degrees'
    OFFSET = 'side and distance in NM'
    NONE = 'no entry'

    def normalize(self, entry):
        if not isinstance(entry, str) or not entry.isascii() or not entry.isprintable():
            return None
        value = entry.strip().upper()
        if self is Field.LEVEL:
            return normalize_request('ALTITUDE', value, flight_level=True)
        if self is Field.SPEED:
            return normalize_request('SPEED', value)
        if self is Field.FIX:
            fix = normalize_request('ROUTE', value)
            return fix if fix and ' ' not in fix else None
        if self is Field.HEADING and re.fullmatch(r'[0-9]{1,3}', value) and int(value) <= 360:
            return value.zfill(3)
        if self is Field.OFFSET:
            match = re.fullmatch(r'([LR])([0-9]{1,3})(?:NM)?', value)
            if match and int(match[2]):
                return f'{match[1]}{int(match[2])}NM'
        if self is Field.NONE and not value:
            return ''
        return None


@dataclass(frozen=True)
class MessageElement:
    identifier: str
    family: str
    field: Field
    template: str
    evidence: str
    live: bool = False
    response_attribute: str = 'Y'
    correlation: str = 'MRN'
    compatible_elements: tuple[str, ...] = ()

    def compose(self, entry):
        value = self.field.normalize(entry)
        if value is None:
            return None
        if self.field is Field.OFFSET:
            side = 'LEFT' if value[0] == 'L' else 'RIGHT'
            value = f'{value[1:]} {side}'
        elif self.field is Field.SPEED and value.endswith(' KT'):
            value = value.removesuffix(' KT') + 'K'
        return self.template.format(value=value)


# Only explicitly authorized single elements can enter the live compiler.
_ELEMENTS = (
    MessageElement('DM6', 'ALTITUDE', Field.LEVEL, 'REQUEST {value}',
                   'Italy proxy and December 12 operator flight', live=True),
    MessageElement('DM18', 'SPEED', Field.SPEED, 'REQUEST {value}',
                   'Legacy OpenCMU IAS/Mach fixtures, peer-dependent', live=True),
    MessageElement('DM22', 'ROUTE', Field.FIX, 'REQUEST DIRECT TO {value}',
                   'FlyByWire and Italy proxy formats', live=True),
)
CATALOG = MappingProxyType({item.identifier: item for item in _ELEMENTS})
REQUEST_ELEMENTS = MappingProxyType({item.family: item for item in CATALOG.values() if item.live})
LIVE_REQUEST_KINDS = frozenset(REQUEST_ELEMENTS)


def live_request_body(kind, entry):
    """The family API deliberately excludes arbitrary IDs and combinations."""
    element = REQUEST_ELEMENTS.get(kind)
    return element.compose(entry) if element else None


@dataclass(frozen=True)
class DraftElement:
    kind: str
    entry: str

    def fixture_body(self):
        value = normalize_request(self.kind, self.entry)
        if value is None:
            return None
        label = 'VOICE CONTACT' if self.kind == 'VOICE' else self.kind
        return f'REQUEST {label} {value}'.rstrip()


@dataclass(frozen=True, eq=False)
class RequestDraft:
    session: int
    elements: tuple[DraftElement, ...]
    live: bool = False
    context: tuple = ()

    @property
    def body(self):
        if self.live:
            if len(self.elements) != 1:
                return None
            element = self.elements[0]
            return live_request_body(element.kind, element.entry)
        parts = [element.fixture_body() for element in self.elements]
        return '\n'.join(parts) if parts and all(parts) else None


@dataclass(frozen=True)
class RequestReply:
    session: int
    request_id: int
    accepted: bool
