"""Virtual airline data shared by flight initialization and the private flight log."""
from dataclasses import dataclass
from typing import Protocol

from .simbrief import FlightPlan


@dataclass(frozen=True, slots=True)
class BookingIdentity:
    provider: str
    server: str
    pilot: str
    requested_at: int | float
    registration: str = ''
    asset_id: str = ''
    sector_id: str = ''
    release: str = ''
    manifest: tuple[str, ...] = ()

    @property
    def key(self):
        return self.provider, self.server, self.pilot, self.requested_at

    def __post_init__(self):
        for value in (self.provider, self.server, self.pilot, self.registration,
                      self.asset_id, self.sector_id, self.release):
            if not isinstance(value, str) or len(value) > 300 or any(ord(ch) < 32 for ch in value):
                raise ValueError('Invalid VA booking identity')
        if (not self.provider or not self.server or not self.pilot
                or type(self.requested_at) not in (int, float) or not 0 < self.requested_at < 2**53):
            raise ValueError('Invalid VA booking identity')
        if (not isinstance(self.manifest, tuple) or len(self.manifest) > 128
                or any(not isinstance(item, str) or not item or len(item) > 64
                       or not item.isascii() or not item.isprintable() for item in self.manifest)):
            raise ValueError('Invalid VA manifest identity')


@dataclass(frozen=True, slots=True)
class Booking:
    identity: BookingIdentity
    flight_number: str
    origin: str
    destination: str
    aircraft: str
    plan: FlightPlan | None
    cargo: str
    weight: str
    preference: str


class ReportingProvider(Protocol):
    """Capabilities exposed by a VA provider in this candidate."""

    booking: Booking | None
    status: str
    filing_block: str

    def messages(self, identity: BookingIdentity) -> list[dict]: ...
    def disconnect(self): ...
    async def close(self): ...
