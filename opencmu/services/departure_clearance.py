"""Independent simulator departure-clearance data and message recognition."""
from dataclasses import dataclass
import re

from .atc_interface import Message
from .cpdlc_codec import Packet


@dataclass(frozen=True)
class DepartureRequest:
    flight: str
    origin: str
    destination: str
    aircraft: str = ''
    stand: str = ''
    atis: str = ''

    @property
    def packet(self):
        if not (re.fullmatch('[A-Z0-9]{1,8}', self.flight)
                and re.fullmatch('[A-Z]{4}', self.origin)
                and re.fullmatch('[A-Z]{4}', self.destination)
                and self.origin != self.destination
                and re.fullmatch('[A-Z0-9]{2,4}', self.aircraft)
                and re.fullmatch('[A-Z0-9-]{0,8}', self.stand)
                and re.fullmatch('[A-Z]', self.atis)):
            return ''
        stand = ' STAND ' + self.stand if self.stand else ''
        return (f'REQUEST PREDEP CLEARANCE {self.flight} {self.aircraft} TO {self.destination}'
                f' AT {self.origin}{stand} ATIS {self.atis}')


# Match the clearance essentials while preserving the entire bulletin for review.
AIRPORT_CLEARANCE = re.compile(
    r'CLR(?:D)? TO ([A-Z]{4}) RWY (?:0[1-9]|[12][0-9]|3[0-6])[LCR]? '
    r'(?:DEP [A-Z0-9]+ (?:INIT )?CLB|EXPECT VECTORS AFTER DEP CLB) '
    r'[0-9]{3,5} ?FT (?:DPFREQ [0-9]{3}\.[0-9]{2,3} )?SQUAWK [0-7]{4}\b')
CENTER_CLEARANCE = re.compile(
    r'PRE DEPARTURE CLEARANCE CLEARED TO ([A-Z]{4}) AIRPORT '
    r'(?:[A-Z0-9]+ THEN AS FILED|EXPECT (?:RADAR )?VECTORS(?: AFTER DEP)?) '
    r'MAINTAIN [0-9]{3,5} ?FT\b.*\bDPFREQ [0-9]{3}\.[0-9]{2,3} SQUAWK [0-7]{4}\b')
FSM = re.compile(r'FSM [0-9]{4}Z? [0-9]{6} ([A-Z]{4}) ([A-Z0-9]{1,8}) (.+)')


def clearance_destination(text, automatic):
    match = (CENTER_CLEARANCE.match(text) if automatic else None) or AIRPORT_CLEARANCE.match(text)
    return match[1] if match else ''


@dataclass
class DepartureDialogue:
    request: DepartureRequest
    automatic: bool
    epoch: object
    session: int
    status: str
    deadline: float | None = None
    message: Message | None = None
    packet: Packet | None = None
    peer: str = ''
    acknowledgement: int | None = None

    @property
    def pending(self):
        return self.status in ('PDC SENDING', 'WAIT CLEARANCE', 'REVIEW CLEARANCE', 'ACK SENDING',
                               'WAIT CONFIRM', 'WAIT VOICE')
