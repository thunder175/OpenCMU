"""Supported Hoppie handoff command and local transfer state."""
from dataclasses import dataclass
import re

HANDOFF_TIMEOUT = 360
HANDOVER = re.compile(r'HANDOVER[ \t]+(?:@([A-Z]{4})@?|([A-Z]{4}))')


def handoff_destination(body):
    """Read a bare or Hoppie-tagged facility from the complete command."""
    match = HANDOVER.fullmatch(body.strip().upper())
    return (match[1] or match[2]) if match else None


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
