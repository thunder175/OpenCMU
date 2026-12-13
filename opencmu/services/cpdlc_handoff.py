"""Supported Hoppie handoff command and local transfer state."""
from dataclasses import dataclass
import re

HANDOFF_TIMEOUT = 360
FACILITY_ID = r'[A-Z0-9]{4}'
HANDOVER = re.compile(rf'HANDOVER[ \t]+(?:@({FACILITY_ID})@?|({FACILITY_ID}))')


def valid_facility(value):
    return isinstance(value, str) and value != 'DEMO' and re.fullmatch(FACILITY_ID, value) is not None


def handoff_destination(body):
    """Read a bare or Hoppie-tagged facility from the complete command."""
    if not isinstance(body, str) or not body.isascii():
        return None
    match = HANDOVER.fullmatch(body.strip().upper())
    target = (match[1] or match[2]) if match else None
    return target if valid_facility(target) else None


@dataclass
class Handoff:
    source: str
    target: str
    deadline: float
    phase: str = 'DRAINING'
    outcome: str = ''
    source_released: bool = False

    @property
    def pending(self):
        return not self.outcome
