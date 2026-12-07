"""Shared D-ATIS request and weather-history presentation."""
from ..services.weather.models import AIRPORT, POLICIES, TYPES, Request, Settings, parse_utc, utcnow


def next_value(current, choices):
    return choices[(choices.index(current) + 1) % len(choices)]


def outcome_for(c, airport):
    weather = getattr(c.link, 'weather', None)
    if weather and weather.last_request and weather.last_request.airport == airport:
        return weather.outcome
    return None


class AtisPage:
    def reset(self):
        self.policy = self.report_type = None
        self.historical = False

    def __init__(self):
        self.reset()

    @staticmethod
    def airport(c):
        return c.fields['atis'] or c.fields['origin']

    def options(self, c):
        service = getattr(c.link, 'weather', None)
        settings = service.settings if service else Settings()
        return self.policy or settings.policy, self.report_type or settings.report_type

    def key(self, c, code):
        if code == 1:
            c.field('atis', AIRPORT.fullmatch, 4)
        elif code == 7:
            self.policy = next_value(self.options(c)[0], POLICIES)
        elif code == 2:
            self.report_type = next_value(self.options(c)[1], TYPES)
        elif code == 8:
            self.historical = not self.historical
        elif code == 10:
            airport = self.airport(c)
            outcome = outcome_for(c, airport)
            if outcome and not outcome.reports and outcome.status != 'ATIS PENDING':
                c.fields['metar'] = airport
                c.go('METAR')
        elif code == 11:
            airport = self.airport(c)
            if not AIRPORT.fullmatch(airport):
                c.notice = 'ENTER AIRPORT'
            elif getattr(c.link, 'weather', None) is None:
                c.notice = 'ATIS UNAVAILABLE'
            else:
                c.act('atis', Request(airport, *self.options(c), self.historical))

    def render(self, c, f):
        airport = self.airport(c)
        outcome = outcome_for(c, airport)
        source, kind = self.options(c)
        f.pair(1, 'AIRPORT', 'WX SOURCE', size=1)
        f.pair(2, airport or '[    ]', source + '>')
        f.pair(3, 'REPORT TYPE', 'AGE MODE', size=1)
        f.pair(4, '<' + kind, 'HISTORICAL>' if self.historical else 'CURRENT>')
        f.put(5, 'UPDATE MODE', size=1)
        f.put(6, 'SINGLE REPORT')
        if outcome:
            f.put(7, outcome.status, size=1)
            if not outcome.reports and outcome.status != 'ATIS PENDING':
                f.pair(8, '', 'METAR>')
            if outcome.attempts:
                name, state = outcome.attempts[0]
                if state != 'OK':
                    f.put(9, f'{name} {state}'[:24], size=1)
        if c.link.active and not c.link.busy and AIRPORT.fullmatch(airport):
            f.pair(10, '', 'SEND*')
        elif not c.link.active and not outcome:
            f.center(9, 'CONNECT LINK FIRST', size=1)


def weather_metadata(record):
    meta = record.get('weather')
    return meta if isinstance(meta, dict) and meta.get('product') == 'ATIS' else None


def weather_review(meta, *, now=None):
    issued = parse_utc(meta.get('issued_at'))
    received = parse_utc(meta.get('received_at'))
    retrieved = parse_utc(meta.get('retrieved_at'))
    updated = parse_utc(meta.get('source_updated_at'))
    current = (now or utcnow)()
    age = (current - issued).total_seconds() / 60 if issued and issued <= current else None
    settings = Settings.load(meta)
    lines = []
    if meta.get('synthetic'):
        lines.append('OFFLINE WEATHER FIXTURE')
    elif meta.get('real_world'):
        lines.append('REAL WX - SIM REFERENCE')
    if meta.get('historical'):
        lines.append('HISTORICAL REFERENCE')
    if age is None:
        lines.append('AGE UNVERIFIED')
    elif age > settings.warning_minutes:
        lines.append(f'STALE - {int(age)} MIN')
    if issued:
        lines.append(issued.strftime('ISSUED %d%b %H%MZ').upper())
    elif meta.get('reported_time'):
        lines.append('TIME ' + str(meta['reported_time'])[:6] + ' - NO DATE')
    if received:
        lines.append(received.strftime('SOURCE RX %d%b %H%MZ').upper())
    if updated:
        lines.append(updated.strftime('SOURCE UPD %d%b %H%MZ').upper())
    if retrieved:
        lines.append(retrieved.strftime('RETRIEVED %d%b %H%MZ').upper())
    if meta.get('code'):
        lines.append('INFORMATION ' + str(meta['code'])[:1])
    attempts = meta.get('attempts')
    if isinstance(attempts, dict):
        status = attempts.get('VATSIM')
        if status and status not in ('OK', 'NO DATA') and meta.get('provider') != 'VATSIM':
            lines.append(('VATSIM ' + status)[:24])
    return lines + ['']
