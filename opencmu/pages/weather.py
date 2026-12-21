"""Shared D-ATIS request presentation."""
from ..services.weather.models import AIRPORT, POLICIES, TYPE_LABELS, TYPES, Request, Settings


def next_value(current, choices):
    return choices[(choices.index(current) + 1) % len(choices)]


ATIS_STATIONS = 'ATIS STATIONS'
STATIONS_PER_PAGE = 5


def outcome_for(c, request):
    if c.weather_source('atis') == 'beyondatc':
        weather = c.selected_weather.atis
        if request == weather.last_request and weather.request_context == (c.fields['flight'], c.flight_revision):
            return weather.outcome
        return None
    weather = getattr(c.link, 'weather', None)
    if (weather and request is not None and weather.last_request == request
            and c.link.request_is_current(weather.request_context)):
        return weather.outcome
    return None


def required_stations(outcome):
    return outcome.stations if outcome and outcome.status == 'SELECT VATSIM STATION' else ()


class AtisPage:
    def reset(self):
        self.policy = self.report_type = None
        self.station_snapshot = ()

    def __init__(self):
        self.dismissed_outcome = None
        self.reset()

    @staticmethod
    def airport(c):
        return c.fields['atis'] or c.fields['origin']

    def options(self, c):
        service = getattr(c.link, 'weather', None)
        settings = service.settings if service else Settings()
        policy = (self.policy or settings.policy) if c.weather_source('atis') == 'legacy' else 'AUTO'
        return policy, self.report_type or settings.report_type

    def request(self, c):
        airport = self.airport(c)
        if AIRPORT.fullmatch(airport):
            return Request(airport, *self.options(c))
        return None

    def station_page_count(self, c):
        stations = required_stations(outcome_for(c, self.request(c)))
        return max(1, (len(stations) + STATIONS_PER_PAGE - 1)//STATIONS_PER_PAGE)

    def station_key(self, c, code):
        if code in (28, 29):
            c.page = max(0, min(self.station_page_count(c)-1, c.page + (1 if code == 29 else -1)))
            self.station_snapshot = ()
            return
        if not 7 <= code <= 11 or not self.station_snapshot or not c.link.transmission_context:
            return
        request = self.request(c)
        outcome = outcome_for(c, request)
        old_context, old_request, old_page, stations = self.station_snapshot
        if (not required_stations(outcome) or old_context != c.link.weather.request_context
                or old_request != request or old_page != c.page):
            c.notice = 'STATION LIST CHANGED'
            return
        index = code - 7
        if index < len(stations) and c.act('atis', request, stations[index]):
            c.back()

    def render_stations(self, c, f):
        request = self.request(c)
        stations = required_stations(outcome_for(c, request))
        count = self.station_page_count(c)
        c.page = min(c.page, count-1)
        f.heading('VATSIM ATIS STATIONS', f'{c.page+1}/{count}')
        if not stations:
            self.station_snapshot = ()
            f.center(6, 'REQUEST STATIONS AGAIN', size=1)
            return
        start = c.page * STATIONS_PER_PAGE
        visible = stations[start:start+STATIONS_PER_PAGE]
        self.station_snapshot = c.link.weather.request_context, request, c.page, visible
        for row, station in enumerate(visible, 1):
            lab = {'ARRIVAL': 'ARR', 'DEPARTURE': 'DEP', 'UNSPECIFIED': 'TYPE ?'}[station.kind]
            f.pair(2*row, lab, station.ident + ('>' if c.link.transmission_context else ''))

    def notification_outcome(self, c):
        outcome = outcome_for(c, self.request(c))
        # Each pending or completed outcome has a new identity, even for an identical lookup.
        return None if outcome is self.dismissed_outcome else outcome

    def notification(self, c):
        outcome = self.notification_outcome(c)
        if outcome is None:
            return None
        if outcome.reports:
            return 'ATIS RECEIVED', 'g'
        if outcome.status == 'ATIS PENDING':
            return outcome.status, 'g'
        if outcome.status == 'STALE':
            return 'NO USABLE ATIS', 'a'
        return outcome.status, 'a'

    def dismiss_notification(self, c):
        outcome = self.notification_outcome(c)
        if outcome is None:
            return False
        self.dismissed_outcome = outcome
        return True

    def key(self, c, code):
        if code == 1:
            c.field('atis', AIRPORT.fullmatch, 4)
        elif code == 7 and c.weather_source('atis') == 'legacy':
            self.policy = next_value(self.options(c)[0], POLICIES)
        elif code == 2 and c.weather_source('atis') == 'legacy':
            self.report_type = next_value(self.options(c)[1], TYPES)
        elif code == 10 and required_stations(outcome_for(c, self.request(c))):
            self.station_snapshot = ()
            c.go(ATIS_STATIONS)
        elif code == 11:
            airport = self.airport(c)
            if not AIRPORT.fullmatch(airport):
                c.notice = 'ENTER AIRPORT'
            elif c.weather_source('atis') == 'legacy' and getattr(c.link, 'weather', None) is None:
                c.notice = 'ATIS UNAVAILABLE'
            else:
                c.act('atis', self.request(c))

    def render(self, c, f):
        airport = self.airport(c)
        outcome = outcome_for(c, self.request(c))
        policy, kind = self.options(c)
        source = c.weather_source('atis')
        f.pair(1, 'AIRPORT', 'WX SOURCE', size=1)
        f.pair(2, airport or '[    ]', policy + '>' if source == 'legacy' else source.upper())
        f.put(3, 'D-ATIS TYPE', size=1)
        f.put(4, 'COMBINED' if source == 'beyondatc' else '<' + TYPE_LABELS[kind])
        f.put(5, 'UPDATE TYPE', size=1)
        f.put(6, 'SINGLE REPORT')
        if required_stations(outcome):
            f.pair(8, '', 'STATIONS>')
        if c.weather_ready('atis') and AIRPORT.fullmatch(airport):
            f.pair(10, '', 'SEND*')
