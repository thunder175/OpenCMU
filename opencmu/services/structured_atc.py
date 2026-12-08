"""Structured CPDLC request values for local fixtures and live simulation."""
from dataclasses import dataclass
import re


def normalize_request(kind, value):
    """Return a normalized simulator entry or None for an invalid field."""
    if not isinstance(value, str):
        return None
    value = ' '.join(value.upper().split())
    if kind == 'ALTITUDE':
        if re.fullmatch(r'FL[0-9]{3}', value) and 180 <= int(value[2:]) <= 450:
            return value
        if re.fullmatch(r'[0-9]{4,5}', value) and 1000 <= int(value) <= 45000 and int(value) % 100 == 0:
            return f'{int(value)} FT'
    elif kind == 'SPEED':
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


LIVE_REQUEST_KINDS = frozenset(('ALTITUDE', 'SPEED', 'ROUTE'))


def live_request_body(kind, entry):
    """Build only the independently corroborated pilot request forms."""
    value = normalize_request(kind, entry)
    if not value:
        return None
    if kind == 'ALTITUDE' and value.startswith('FL'):
        return f'REQUEST {value}'
    if kind == 'SPEED':
        return 'REQUEST ' + (value if value.startswith('M.') else value.removesuffix(' KT') + 'K')
    if kind == 'ROUTE' and ' ' not in value:
        return f'REQUEST DIRECT TO {value}'
    return None


@dataclass(frozen=True, eq=False)
class RequestDraft:
    session: int
    kind: str
    entry: str
    live: bool = False

    @property
    def body(self):
        if self.live:
            return live_request_body(self.kind, self.entry)
        value = normalize_request(self.kind, self.entry)
        label = 'VOICE CONTACT' if self.kind == 'VOICE' else self.kind
        return f'REQUEST {label} {value}'.rstrip()


@dataclass(frozen=True)
class RequestReply:
    session: int
    request_id: int
    accepted: bool
