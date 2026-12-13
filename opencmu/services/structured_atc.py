"""Structured CPDLC request values for local fixtures and live simulation."""
from dataclasses import dataclass
import re


def normalize_request(kind, value, *, flight_level=False):
    """Return a normalized simulator entry or None for an invalid field."""
    if not isinstance(value, str):
        return None
    value = ' '.join(value.upper().split())
    if kind == 'ALTITUDE':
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


@dataclass(frozen=True)
class MessageElement:
    identifier: str
    family: str
    input_field: str
    template: str
    response_attribute: str
    correlation: str
    evidence: str
    status: str = 'LIVE'
    compatible_elements: tuple[str, ...] = ()

    def compose(self, entry):
        value = normalize_request(self.family, entry, flight_level=self.family == 'ALTITUDE')
        if not value or self.family == 'ROUTE' and ' ' in value:
            return None
        if self.family == 'SPEED' and value.endswith(' KT'):
            value = value.removesuffix(' KT') + 'K'
        return self.template.format(value=value)


REQUEST_ELEMENTS = {
    element.family: element for element in (
        MessageElement('DM6', 'ALTITUDE', 'flight level', 'REQUEST {value}', 'Y', 'MRN',
                       'FlyByWire, Italy proxy and December 12 operator flight'),
        MessageElement('DM18', 'SPEED', 'knots or Mach', 'REQUEST {value}', 'Y', 'MRN',
                       'FlyByWire and Italy proxy formats, offline verification'),
        MessageElement('DM22', 'ROUTE', 'single direct-to fix', 'REQUEST DIRECT TO {value}', 'Y', 'MRN',
                       'FlyByWire and Italy proxy formats, offline verification'),
    )
}
LIVE_REQUEST_KINDS = frozenset(REQUEST_ELEMENTS)


def live_request_body(kind, entry):
    """Build only individually verified simulator request elements."""
    element = REQUEST_ELEMENTS.get(kind)
    return element.compose(entry) if element else None


@dataclass(frozen=True)
class DraftElement:
    kind: str
    entry: str

    def fixture_body(self):
        value = normalize_request(self.kind, self.entry)
        label = 'VOICE CONTACT' if self.kind == 'VOICE' else self.kind
        return f'REQUEST {label} {value}'.rstrip()


@dataclass(frozen=True, eq=False)
class RequestDraft:
    session: int
    elements: tuple[DraftElement, ...]
    live: bool = False

    @property
    def body(self):
        if self.live:
            if len(self.elements) != 1:
                return None
            element = self.elements[0]
            return live_request_body(element.kind, element.entry)
        return '\n'.join(element.fixture_body() for element in self.elements)


@dataclass(frozen=True)
class RequestReply:
    session: int
    request_id: int
    accepted: bool
