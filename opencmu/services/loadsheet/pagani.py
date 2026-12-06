"""Independent reader for the PAC Load Control TELEX format."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re

from .models import ParseResult, Sheet

NUMBER = r'-?[0-9]{1,9}(?:\.[0-9]{1,4})?'
HEADER = re.compile(
    r'^LOADSHEET FINAL ([0-9]{4}Z) EDNO ([0-9]{1,9}) '
    r'([A-Z0-9]{1,8})/([0-9]{2}[A-Z]{3}) ([A-Z]{4}) ([A-Z]{4}) (.*?)\bCREW (.*?) '
    r'(?=ZFW\b)'
)
TAGS = re.compile(r'(?<!\S)(CG LIMITS|WEIGHTS IN|MACZFW|MACTOW|UNDERLOAD|PAYLOAD|ZFW|TOF|TOW|TIF|LAW|TRIM|SUPY|DG|LMC)(?=\s|$)')
CG = re.compile(r'\s+(OUTSIDE LIMITS|NEAR AFT LIMIT|WITHIN LIMITS)$')


MONTHS = {name: index for index, name in enumerate(
    'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split(), 1
)}
MAX_ISSUE_AGE = timedelta(hours=24)
FUTURE_TOLERANCE = timedelta(minutes=15)


def issue_timestamp(date, issue, received_at, issues):
    day, month = int(date[:2]), MONTHS.get(date[2:])
    hour, minute = int(issue[:2]), int(issue[2:4])
    if hour > 23 or minute > 59:
        issues.append('INVALID ISSUE TIME')
    try:
        datetime(2000, month or 0, day)
    except ValueError:
        issues.append('INVALID ISSUE DATE')
    if issues or received_at is None:
        return None
    # PAC omits the year. Use the nearest valid occurrence around reception.
    received_at = received_at.astimezone(timezone.utc)
    candidates = []
    for year in range(received_at.year - 4, received_at.year + 5):
        try:
            candidates.append(datetime(year, month, day, hour, minute, tzinfo=timezone.utc))
        except ValueError:
            continue
    return min(candidates, key=lambda candidate: abs(received_at - candidate))


def parse(body: str, *, received_at: datetime | None = None) -> ParseResult:
    flat = ' '.join(body.split())
    if flat.startswith('PAC LOAD CONTROL NO PAC FLIGHT FOUND FOR THIS CALLSIGN.'):
        return ParseResult('NO PAC FLIGHT FOUND')
    if not flat.startswith('LOADSHEET FINAL '):
        return ParseResult('UNSUPPORTED FORMAT')
    header = HEADER.match(flat)
    if not header:
        return ParseResult('INCOMPLETE', issues=('IDENTIFICATION',))
    issue, edno, flight, date, origin, destination, aircraft_id, crew = header.groups()
    aircraft_id = aircraft_id.strip()
    # Only use an unambiguous ICAO-shaped type and single registration for matching.
    ident = re.fullmatch(r'([A-Z][A-Z0-9]{1,3}) ([A-Z0-9]+(?:-[A-Z0-9]+)?)', aircraft_id)
    aircraft = registration = ''
    if ident and any(ch.isdigit() for ch in ident[1]):
        if '-' in ident[2] or any(ch.isdigit() for ch in ident[2]):
            aircraft, registration = ident.groups()
    numbers, reported, seen, issues = {}, {'CREW': crew}, set(), []
    issued = issue_timestamp(date, issue, received_at, issues)
    warnings = ()
    if issued is not None:
        age = received_at - issued
        if age > MAX_ISSUE_AGE or age < -FUTURE_TOLERANCE:
            warnings = ('CHECK ISSUE AGE',)
    if int(edno) < 1:
        issues.append('INVALID EDITION')
    trailer = '-- PAC LOAD CONTROL --'
    if not flat.endswith(trailer):
        issues.append('PAC SIGNATURE MISSING')
    sections = flat[header.end():].removesuffix(trailer).strip()
    units = ''

    def numeric(key, value):
        if re.fullmatch(r'-+|NONE', value):
            return
        if re.fullmatch(NUMBER, value) and (not value.startswith('-') or key == 'UNDERLOAD'):
            numbers[key] = Decimal(value)
        else:
            issues.append(key)

    tags = list(TAGS.finditer(sections))
    payload_units = ''
    for i, match in enumerate(tags):
        tag = match.group()
        value = sections[match.end():tags[i+1].start() if i+1 < len(tags) else None].strip()
        if tag in seen:
            issues.append(f'DUPLICATE {tag}')
            continue
        seen.add(tag)
        if tag in ('ZFW', 'TOW', 'LAW'):
            mass, _, maximum = value.partition(' MAX ')
            numeric(tag, mass)
            if maximum:
                numeric('MAX ' + tag, maximum)
        elif tag in ('TOF', 'TIF', 'UNDERLOAD', 'MACZFW', 'MACTOW', 'SUPY'):
            numeric(tag, value)
        elif tag == 'PAYLOAD':
            mass, _, payload_units = value.partition(' ')
            numeric(tag, mass)
        elif tag == 'WEIGHTS IN':
            units = value if value in ('LB', 'KG') else ''
        elif tag == 'CG LIMITS':
            status = CG.search(value)
            reported[tag] = value[:status.start()] if status else value
            if status:
                reported['CG STATUS'] = status.group(1)
        else:
            reported[tag] = value
            if tag == 'DG':
                if value.endswith('SEE NOTOC'):
                    reported['NOTOC'] = 'SEE NOTOC'
                elif value.endswith('NOTOC NIL'):
                    reported['NOTOC'] = 'NIL'

    if not units or ('PAYLOAD' in numbers and payload_units != units):
        issues.append('WEIGHT UNITS')
        units = ''
    issues.extend(key for key in ('ZFW', 'TOF', 'TOW', 'TIF', 'LAW', 'PAYLOAD') if key not in numbers and key not in issues)
    sheet = Sheet(issue, int(edno), flight, date, origin, destination, aircraft, registration, aircraft_id, units, numbers, reported)
    return ParseResult('INCOMPLETE' if issues else 'RECOGNIZED', sheet, tuple(issues), warnings)
