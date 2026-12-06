"""Value objects for simulator loadsheet review."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Mapping, Protocol


@dataclass(frozen=True)
class Sheet:
    issue: str
    edition: int
    callsign: str
    date: str
    origin: str
    destination: str
    aircraft: str
    registration: str
    aircraft_id: str
    units: str
    numbers: Mapping[str, Decimal]
    reported: Mapping[str, str]


@dataclass(frozen=True)
class ParseResult:
    status: str
    sheet: Sheet | None = None
    issues: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class Parser(Protocol):
    def __call__(self, body: str, *, received_at: datetime | None = None) -> ParseResult: ...


@dataclass(frozen=True)
class SourceMessage:
    station: str
    owner: str
    raw: str

    @classmethod
    def from_record(cls, record):
        return cls(record['peer'], record['owner'], record['body'])
