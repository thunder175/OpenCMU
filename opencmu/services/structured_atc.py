"""Structured request values and replies for in-process simulation fixtures."""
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


@dataclass(frozen=True, eq=False)
class RequestDraft:
    session: int
    kind: str
    entry: str

    @property
    def body(self):
        value = normalize_request(self.kind, self.entry)
        label = 'VOICE CONTACT' if self.kind == 'VOICE' else self.kind
        return f'REQUEST {label} {value}'.rstrip()


@dataclass(frozen=True)
class RequestReply:
    session: int
    request_id: int
    accepted: bool
