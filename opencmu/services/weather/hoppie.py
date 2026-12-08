"""VATSIM ATIS through OpenCMU's existing serialized Hoppie inforeq transport."""
import re
import urllib.error

from ..hoppie import ProtocolError, TransmissionCancelled
from .models import AIRPORT, MAX_STATIONS, MAX_TEXT, STATION_ID, Report, Result, Station, clock_hint, parse_utc, utcnow

from .wire import NO_DATA

STALE = re.compile(r'(?:THIS )?ATIS (?:IS )?(?:STALE|EXPIRED)[.!]?')
LIST_NOTICE = re.compile(
    r'^(?:(?:THERE (?:ARE|IS) )?(?:MULTIPLE|MORE THAN ONE) (?:MATCHING )?(?:VATSIM )?'
    r'(?:ATIS|STATIONS?|MATCHES)\b|(?:PLEASE )?SPECIFY\b|STATIONS?:|STATION LIST:)'
)
CODES = frozenset((
    'ALFA ALPHA BRAVO CHARLIE DELTA ECHO FOXTROT GOLF HOTEL INDIA JULIET JULIETT KILO LIMA MIKE '
    'NOVEMBER OSCAR PAPA QUEBEC ROMEO SIERRA TANGO UNIFORM VICTOR WHISKEY XRAY X-RAY YANKEE ZULU'
).split())
AIRPORT_HEAD = re.compile(r'^(?:(?P<airport>[A-Z]{4}) )?'
                          r'(?:(?P<kind>ARRIVAL|DEPARTURE|ARR|DEP|COMBINED) )?(?:D-)?ATIS\b[ .:/-]*')
DIRECTIONAL_HEAD = re.compile(r'^(?P<airport>[A-Z]{3,4}) (?P<kind>ARRIVAL|DEPARTURE|ARR|DEP) '
                              r'(?=INFO(?:RMATION)?\b)')
NAMED_HEAD = re.compile(r'^THIS IS [A-Z0-9 -]{2,48}? (?:AIRPORT )?'
                        r'(?:(?P<kind>ARRIVAL|DEPARTURE|ARR|DEP|COMBINED) )?'
                        r'(?:ATIS )?(?=INFO(?:RMATION)?\b)')
NAMED_ATIS = re.compile(r'^[A-Z0-9 -]{2,48}? ATIS (?=INFO(?:RMATION)?\b)')
TYPED_HEAD = re.compile(r'^(?P<airport>[A-Z]{4}) (?=INFO(?:RMATION)?\b)')
CODE = re.compile(r'^(?:INFO(?:RMATION)?[ .:/-]+)?([A-Z]+(?:-[A-Z]+)?)\b')
STAMP = re.compile(r'^(?:AT (?:TIME )?)?(\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?Z|\d{4}Z)\b')

BULLETIN_BODY = re.compile(r'\b(?:WIND|VISIBILITY|QNH|ALTIMETER|CAVOK|\d{5}(?:G\d{2})?KT)\b'
                           r'|\b(?:LANDING|DEPARTING|ARRIVALS|DEPARTURES) (?:ON |USE )?(?:RWY|RUNWAY)\b')


def station_listing(flat, airport):
    """Parse a list-shaped reply, never scan a bulletin for replacement stations."""
    parts = [part.rstrip('.?!') for part in re.split(r'[\s,;|{}\[\]()<>]+', flat) if part]
    tokens = [part for part in parts if '_' in part]
    literal = bool(tokens) and len(tokens) == len(parts) and all(STATION_ID.fullmatch(part) for part in parts)
    if not (LIST_NOTICE.match(flat) or literal):
        return None
    if not tokens or any(not STATION_ID.fullmatch(token) or token[:4] != airport for token in tokens):
        return Result('MALFORMED')
    stations = tuple(dict.fromkeys(Station(token) for token in tokens))
    if len(stations) > MAX_STATIONS:
        return Result('MALFORMED')
    return Result('AMBIGUOUS', stations=stations)


def parsed_report(text, airport, retrieved, selected=None):
    flat = ' '.join(text.upper().replace('@', ' ').split())
    absent = NO_DATA.fullmatch(flat)
    if absent:
        return Result('MALFORMED' if absent['airport'] and absent['airport'] != airport else 'NO DATA')
    if STALE.fullmatch(flat):
        return Result('STALE')
    if not flat or len(text) > MAX_TEXT or any(ord(c) < 32 and c not in '\r\n\t' for c in text):
        return Result('MALFORMED')
    if re.fullmatch(r'(?:ERROR[: ]+)?(?:INVALID LOGON(?: CODE)?|AUTHENTICATION FAILED|NOT AUTHORIZED)[.!]?', flat):
        return Result('AUTH FAILED')
    first = flat.split(maxsplit=1)[0].rstrip(':')
    explicit = Station(first) if STATION_ID.fullmatch(first) else None
    # A leading station identifies a bulletin only if there is a bulletin after it.
    station_head = explicit and flat[len(first):].lstrip(': ').strip()
    listing = station_listing(flat, airport)
    if listing is not None:
        return listing
    if explicit and (explicit.airport != airport or (selected and explicit != selected)):
        return Result('MALFORMED')
    bulletin = station_head if explicit else flat
    heading = (AIRPORT_HEAD.match(bulletin) or DIRECTIONAL_HEAD.match(bulletin) or NAMED_HEAD.match(bulletin)
               or TYPED_HEAD.match(bulletin) or NAMED_ATIS.match(bulletin))
    if not (heading or station_head):
        return Result('MALFORMED')
    fields = heading.groupdict() if heading else {}
    named_icao = re.match(r'^THIS IS ([A-Z]{4}) (?:ATIS )?INFO(?:RMATION)?\b', bulletin)
    explicit_airport = fields.get('airport') or (named_icao[1] if named_icao else None)
    # Accept a three-letter heading only for an exact K-prefixed ICAO suffix.
    if explicit_airport and airport not in (explicit_airport, 'K' + explicit_airport):
        return Result('MALFORMED')
    tail = bulletin[heading.end():] if heading else bulletin
    code_match = CODE.match(tail)
    code = code_match[1] if code_match else ''
    if len(code) == 1 or code in CODES:
        tail = tail[code_match.end():].lstrip(' .,:/-')
        code = code[0]
    else:
        code = ''
    time = STAMP.match(tail)
    stamp = time[1] if time else ''
    issued = parse_utc(stamp)
    hint = clock_hint(stamp)
    if stamp and not (issued or hint):
        return Result('MALFORMED')
    tail = tail[time.end():] if time else tail
    if not tail.strip(' .:/-') or not (code or time or BULLETIN_BODY.search(tail)):
        return Result('MALFORMED')
    identified = explicit or selected
    station_kind = identified.kind if identified else 'UNSPECIFIED'
    explicit_kind = fields.get('kind')
    kind = {'ARR': 'ARRIVAL', 'DEP': 'DEPARTURE'}.get(explicit_kind, explicit_kind) or station_kind
    if station_kind != 'UNSPECIFIED' and kind not in (station_kind, 'COMBINED'):
        return Result('MALFORMED')
    return Result('OK', (Report(
        'VATSIM', airport, kind, text, retrieved, issued_at=issued,
        reported_time=hint, code=code,
        station=identified.ident if identified and not identified.selector_only else '',
        selector=selected.selector if selected else airport,
    ),))


class HoppieATIS:
    name = 'VATSIM'
    real_world = False

    def __init__(self, request, *, clock=utcnow, diagnostics=None):
        self.request = request
        self.clock = clock
        self.diagnostics = diagnostics

    def covers(self, airport):
        return bool(AIRPORT.fullmatch(airport))

    async def fetch(self, airport, *, guard=None):
        return await self._fetch(airport, None, guard)

    async def fetch_station(self, airport, station, *, guard=None):
        if not isinstance(station, Station) or station.airport != airport:
            return Result('MALFORMED')
        return await self._fetch(airport, station, guard)

    async def _fetch(self, airport, station, guard):
        if not self.covers(airport):
            return Result('MALFORMED')
        selector = station.selector if station else airport
        trace = self.diagnostics
        if trace:
            trace.emit('request', provider=self.name, airport=airport, selector=selector, product='ATIS')
        try:
            rows = await self.request('inforeq', 'SERVER', 'vatatis ' + selector, guard=guard)
        except TransmissionCancelled:
            return Result('CANCELLED')
        except TimeoutError:
            return Result('TIMEOUT')
        except urllib.error.HTTPError as error:
            return Result({401: 'AUTH FAILED', 403: 'AUTH FAILED', 429: 'RATE LIMITED'}.get(
                error.code, 'PROVIDER ERROR'))
        except ProtocolError as error:
            if trace:
                trace.emit('wire-reject', airport=airport, provider=self.name, selector=selector,
                           shape=getattr(error, 'weather_shape', ''),
                           reason=str(error) if str(error) in (
                               'MALFORMED ATIS ENVELOPE', 'MALFORMED ATIS ENCODING',
                               'EMPTY INFO RESPONSE', 'RESPONSE TOO LARGE', 'WEATHER AUTH FAILED',
                           ) else 'PROVIDER ERROR')
            if str(error) in ('SET HOPPIE CODE', 'CALLSIGN IN USE', 'WEATHER AUTH FAILED', 'HOPPIE AUTH FAILED'):
                return Result('AUTH FAILED')
            if str(error) in ('EMPTY INFO RESPONSE', 'RESPONSE TOO LARGE', 'MALFORMED ATIS ENVELOPE', 'MALFORMED ATIS ENCODING'):
                return Result('MALFORMED')
            return Result('PROVIDER ERROR')
        except OSError as error:
            return Result('TIMEOUT' if isinstance(getattr(error, 'reason', None), TimeoutError)
                          else 'PROVIDER ERROR')
        if trace:
            trace.emit('wire-response', airport=airport, provider=self.name, selector=selector,
                       shape=getattr(rows, 'weather_shape', None))
        if (not isinstance(rows, (list, tuple)) or not rows or len(rows) > MAX_STATIONS
                or any(not isinstance(row, (list, tuple)) or len(row) != 3
                       or row[1] != 'INFO' or not isinstance(row[2], str) or len(row[2]) > MAX_TEXT for row in rows)):
            return Result('MALFORMED')
        if len(rows) > 1:
            result = station_listing(' '.join(row[2].upper() for row in rows), airport) or Result('MALFORMED')
        else:
            result = parsed_report(rows[0][2], airport, self.clock(), station)
        if trace:
            trace.emit('normalized', airport=airport, provider=self.name, selector=selector,
                       status=result.status, types=[report.kind for report in result.reports],
                       stations=[item.ident for item in result.stations],
                       reason='UNRECOGNIZED OR MISMATCHED BULLETIN OR LIST' if result.status == 'MALFORMED' else None)
        return result
