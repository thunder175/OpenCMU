"""VATSIM ATIS through OpenCMU's existing Hoppie inforeq transport."""
import re
import urllib.error

from ..hoppie import ProtocolError, TransmissionCancelled
from .models import MAX_TEXT, Report, Result, clock_hint, parse_utc, utcnow

NOT_FOUND = re.compile(r'(?:NO (?:VATSIM )?ATIS(?: (?:AVAILABLE|FOUND|INFORMATION FOUND))?)(?: FOR [A-Z]{4})?[.!]?')
STATION_LIST = re.compile(r'\b[A-Z]{4}_(?:[AD]_)?ATIS\b')
# Explicit heading forms used for normalization. Body indicators such as ARR RWY
# do not establish the report's type. Date-free HHMMZ is retained as a hint only.
HEADER = re.compile(r'^(?:(?P<airport>[A-Z]{4})[ _]+)?'
                    r'(?:(?P<kind>ARRIVAL|DEPARTURE|COMBINED)[ _]+)?'
                    r'(?:D-)?ATIS\b(?:\s+(?:INFO(?:RMATION)?\s+)?(?P<code>[A-Z])\b)?'
                    r'[ .:]*(?P<stamp>\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?Z|\d{4}Z)?',
                    re.IGNORECASE)


class HoppieATIS:
    name = 'VATSIM'
    real_world = False

    def __init__(self, request, *, clock=utcnow):
        self.request = request
        self.clock = clock

    def covers(self, airport):
        return True  # VATSIM coverage is dynamic.

    async def fetch(self, airport, *, guard=None):
        try:
            rows = await self.request('inforeq', 'SERVER', 'vatatis ' + airport, guard=guard)
        except TransmissionCancelled:
            return Result('CANCELLED')
        except TimeoutError:
            return Result('TIMEOUT')
        except urllib.error.HTTPError as error:
            return Result('AUTH FAILED' if error.code in (401, 403) else 'PROVIDER ERROR')
        except ProtocolError as error:
            if str(error) in ('SET HOPPIE CODE', 'CALLSIGN IN USE', 'WEATHER AUTH FAILED'):
                return Result('AUTH FAILED')
            if str(error) in ('EMPTY INFO RESPONSE', 'RESPONSE TOO LARGE'):
                return Result('MALFORMED')
            return Result('PROVIDER ERROR')
        except OSError as error:
            return Result('TIMEOUT' if isinstance(getattr(error, 'reason', None), TimeoutError)
                          else 'PROVIDER ERROR')
        if (not isinstance(rows, (list, tuple)) or len(rows) != 1
                or not isinstance(rows[0], (list, tuple)) or len(rows[0]) != 3
                or rows[0][1] != 'INFO' or not isinstance(rows[0][2], str)):
            return Result('AMBIGUOUS' if isinstance(rows, (list, tuple)) and len(rows) > 1 else 'MALFORMED')
        text = rows[0][2]
        flat = ' '.join(text.upper().split())
        if NOT_FOUND.fullmatch(flat):
            return Result('NO DATA')
        if (re.search(r'\b(?:MULTIPLE|MORE THAN ONE) (?:VATSIM )?(?:ATIS|STATIONS?)\b', flat)
                or flat.startswith(('SPECIFY ', 'STATIONS:', 'STATION LIST:'))
                or len(set(STATION_LIST.findall(flat))) > 1):
            return Result('AMBIGUOUS')
        if re.search(r'\b(?:INVALID LOGON|AUTHENTICATION FAILED|NOT AUTHORIZED)\b', flat):
            return Result('AUTH FAILED')
        if not flat or len(text) > MAX_TEXT or any(ord(c) < 32 and c not in '\r\n\t' for c in text):
            return Result('MALFORMED')
        explicit = re.match(r'^([A-Z]{4})_([AD])_ATIS\b', flat)
        heading_text = (f'{explicit[1]} {"ARRIVAL" if explicit[2] == "A" else "DEPARTURE"} ATIS'
                        + flat[explicit.end():]) if explicit else flat
        heading = HEADER.match(heading_text)
        if not heading or heading.end() == len(heading_text) or (heading['airport'] and heading['airport'] != airport):
            return Result('MALFORMED')
        stamp = heading['stamp']
        return Result('OK', (Report('VATSIM', airport, heading['kind'] or 'UNSPECIFIED',
                                    text, self.clock(), issued_at=parse_utc(stamp),
                                    reported_time=clock_hint(stamp), code=heading['code'] or ''),))
