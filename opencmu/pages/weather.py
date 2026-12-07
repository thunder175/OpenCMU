"""Shared D-ATIS request and weather-history presentation."""
from ..services.weather.models import AIRPORT, NAMED_POLICIES, POLICIES, TYPES, Request, Settings, parse_utc, utcnow


def next_value(current, choices):
    return choices[(choices.index(current) + 1) % len(choices)]


ATIS_STATIONS = 'ATIS STATIONS'
ATIS_SOURCES = 'ATIS SOURCES'
STATIONS_PER_PAGE = 5
SOURCES_PER_PAGE = 3
TYPE_LABELS = {'DEPARTURE': 'DEP', 'ARRIVAL': 'ARR', 'BOTH': 'BOTH'}


def outcome_for(c, request):
    weather = getattr(c.link, 'weather', None)
    if (weather and request is not None and weather.last_request == request
            and c.link.request_is_current(weather.request_context)):
        return weather.outcome
    return None


class AtisPage:
    def reset(self):
        self.policy = self.report_type = None
        self.historical = False
        self.station_snapshot = ()

    def __init__(self):
        self.reset()

    @staticmethod
    def airport(c):
        return c.fields['atis'] or c.fields['origin']

    @staticmethod
    def latest(c):
        return next((record for record in c.messages() if record['direction'] == 'RX' and weather_metadata(record)),
                    None)

    def options(self, c):
        service = getattr(c.link, 'weather', None)
        settings = service.settings if service else Settings()
        return self.policy or settings.policy, self.report_type or settings.report_type

    def request(self, c):
        airport = self.airport(c)
        if AIRPORT.fullmatch(airport):
            return Request(airport, *self.options(c), self.historical)
        return None

    def station_page_count(self, c):
        outcome = outcome_for(c, self.request(c))
        return max(1, (len(outcome.stations) + STATIONS_PER_PAGE - 1)//STATIONS_PER_PAGE) if outcome else 1

    def station_key(self, c, code):
        if code in (28, 29):
            c.page = max(0, min(self.station_page_count(c)-1, c.page + (1 if code == 29 else -1)))
            self.station_snapshot = ()
            return
        if not 7 <= code <= 11 or not self.station_snapshot:
            return
        request = self.request(c)
        outcome = outcome_for(c, request)
        old_context, old_request, old_page, stations = self.station_snapshot
        if (not outcome or old_context != c.link.weather.request_context
                or old_request != request or old_page != c.page):
            c.notice = 'STATION LIST CHANGED'
            return
        index = code - 7
        if index < len(stations) and c.act('atis', request, stations[index]):
            c.back()

    def render_stations(self, c, f):
        request = self.request(c)
        outcome = outcome_for(c, request)
        count = self.station_page_count(c)
        c.page = min(c.page, count-1)
        f.heading('VATSIM ATIS STATIONS', f'{c.page+1}/{count}')
        if not outcome or not outcome.stations:
            self.station_snapshot = ()
            f.center(6, 'REQUEST STATIONS AGAIN', size=1)
            return
        start = c.page * STATIONS_PER_PAGE
        visible = outcome.stations[start:start+STATIONS_PER_PAGE]
        self.station_snapshot = c.link.weather.request_context, request, c.page, visible
        for row, station in enumerate(visible, 1):
            lab = {'ARRIVAL': 'ARR', 'DEPARTURE': 'DEP', 'UNSPECIFIED': 'TYPE ?'}[station.kind]
            f.pair(2*row, lab, station.ident + '>')

    def source_page_count(self, c):
        outcome = outcome_for(c, self.request(c))
        count = len(outcome.attempts) if outcome else 0
        provider_pages = max(1, (count + SOURCES_PER_PAGE - 1) // SOURCES_PER_PAGE)
        return provider_pages + bool(outcome and outcome.selector_attempts)

    def source_key(self, c, code):
        c.page = max(0, min(self.source_page_count(c)-1, c.page + (1 if code == 29 else -1)))

    def render_sources(self, c, f):
        outcome = outcome_for(c, self.request(c))
        if not outcome or not outcome.attempts:
            f.center(6, 'REQUEST ATIS FIRST', size=1)
            return
        count = self.source_page_count(c)
        c.page = min(c.page, count-1)
        if count > 1:
            f.heading(ATIS_SOURCES, f'{c.page+1}/{count}')
        if outcome.selector_attempts and c.page == count-1:
            f.put(1, 'VATSIM SELECTORS', size=1)
            for index, (selector, status) in enumerate(outcome.selector_attempts):
                f.pair(2*index+2, selector, status)
            return
        start = c.page * SOURCES_PER_PAGE
        for index, (provider, status) in enumerate(outcome.attempts[start:start+SOURCES_PER_PAGE]):
            row = 3*index + 1
            f.put(row, provider, size=1)
            f.put(row+1, status)
            if provider in outcome.unknown_coverage:
                f.put(row+2, 'COVERAGE UNKNOWN', size=1)

    def key(self, c, code):
        if code == 1:
            c.field('atis', AIRPORT.fullmatch, 4)
        elif code == 7:
            self.policy = next_value(self.options(c)[0], POLICIES)
            if self.policy not in NAMED_POLICIES:
                self.historical = False
        elif code == 2:
            self.report_type = next_value(self.options(c)[1], TYPES)
        elif code == 8 and self.options(c)[0] in NAMED_POLICIES:
            self.historical = not self.historical
        elif code == 9 and (outcome := outcome_for(c, self.request(c))) and outcome.attempts:
            c.go(ATIS_SOURCES)
        elif code in (4, 10):
            airport = self.airport(c)
            outcome = outcome_for(c, self.request(c))
            if outcome and outcome.stations and code == 10:
                self.station_snapshot = ()
                c.go(ATIS_STATIONS)
            elif outcome and (code == 10 or outcome.stations) and not outcome.reports and outcome.status != 'ATIS PENDING':
                c.fields['metar'] = airport
                c.go('METAR')
        elif code == 11:
            airport = self.airport(c)
            if not AIRPORT.fullmatch(airport):
                c.notice = 'ENTER AIRPORT'
            elif getattr(c.link, 'weather', None) is None:
                c.notice = 'ATIS UNAVAILABLE'
            else:
                c.act('atis', self.request(c))

    def render(self, c, f):
        airport = self.airport(c)
        outcome = outcome_for(c, self.request(c))
        source, kind = self.options(c)
        f.pair(1, 'AIRPORT', 'WX SOURCE', size=1)
        f.pair(2, airport or '[    ]', source + '>')
        f.put(3, 'D-ATIS TYPE', size=1)
        history = ('HISTORICAL>' if self.historical else 'HISTORY>') if source in NAMED_POLICIES else ''
        f.pair(4, '<' + TYPE_LABELS[kind], history)
        f.put(5, 'UPDATE TYPE', size=1)
        f.pair(6, 'SINGLE REPORT', 'SOURCES>' if outcome and outcome.attempts else '')
        if outcome:
            f.put(7, outcome.status, size=1)
            if outcome.stations:
                f.pair(8, '<METAR' if not outcome.reports else '', 'STATIONS>')
            elif not outcome.reports and outcome.status != 'ATIS PENDING':
                f.pair(8, '', 'METAR>')
            if outcome.attempts:
                if outcome.status != 'AGE UNVERIFIED' and any(report.issued_at is None for report in outcome.reports):
                    f.put(9, 'AGE UNVERIFIED', size=1)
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
    if meta.get('selector') and not meta.get('station') and meta['selector'] != meta.get('airport'):
        lines.append('QUERY ' + meta['selector'])
    if meta.get('code'):
        lines.append('INFORMATION ' + str(meta['code'])[:1])
    attempts = meta.get('attempts')
    if isinstance(attempts, dict):
        status = attempts.get('VATSIM')
        if status and status not in ('OK', 'NO DATA') and meta.get('provider') != 'VATSIM':
            lines.extend(['VATSIM STATUS', status])
    selectors = meta.get('selector_attempts')
    if isinstance(selectors, dict) and selectors:
        lines.append('VATSIM SELECTORS')
        lines.extend(f'{selector} {status}' for selector, status in selectors.items())
    return lines + ['']
