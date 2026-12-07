"""Weather settings and lookup diagnostics within shared CONFIG navigation."""
from dataclasses import asdict, replace

from ..core.configuration import save_settings_section, settings_snapshot
from ..services.weather.models import OBSOLETE_SETTINGS, POLICIES, TYPE_LABELS, TYPES, Settings
from .weather import next_value, outcome_for

WEATHER_CONFIG = 'CONFIG WEATHER'
VERIFY_WEATHER = 'CONFIG WX SAVE'
ATIS_RESULTS = 'CONFIG ATIS RESULTS'
SOURCES_PER_PAGE = 3
TITLES = {
    WEATHER_CONFIG: 'WEATHER CONFIG', VERIFY_WEATHER: 'VERIFY WEATHER SAVE',
    ATIS_RESULTS: 'ATIS RESULTS',
}


def latest_lookup(c):
    weather = getattr(c.link, 'weather', None)
    request = weather.last_request if weather else None
    return request, outcome_for(c, request)


def result_page_count(outcome):
    if not outcome:
        return 1
    provider_pages = max(1, (len(outcome.attempts) + SOURCES_PER_PAGE - 1) // SOURCES_PER_PAGE)
    return provider_pages + bool(outcome.selector_attempts)


class WeatherConfig:
    def __init__(self, root):
        self.root = root
        self.reset()

    def reset(self):
        self.saved = self.draft = self.snapshot = None
        self.error = ''
        self.reviewed = False

    def begin(self):
        self.reset()
        try:
            self.snapshot, settings = settings_snapshot(self.root)
            values = settings.get('weather', {})
            if not isinstance(values, dict):
                raise ValueError('CHECK WEATHER CONFIG')
            self.saved = self.draft = Settings.load(values)
        except (OSError, ValueError) as error:
            self.error = str(error) if isinstance(error, ValueError) else 'CONFIG UNAVAILABLE'

    @property
    def dirty(self):
        return self.draft != self.saved

    def key(self, c, code, config):
        if c.screen == ATIS_RESULTS:
            if code in (28, 29):
                _, outcome = latest_lookup(c)
                c.page = max(0, min(result_page_count(outcome)-1, c.page + (1 if code == 29 else -1)))
            return
        if code == 12:
            if c.screen == VERIFY_WEATHER:
                c.back()
            c.back()
            self.reset()
            c.scratch = ''
            c.notice = 'CHANGES DISCARDED'
            return
        data = self.draft
        if data is None:
            return
        if code == 11 and self.dirty:
            if config.busy(c):
                c.notice = 'END SESSION FIRST'
            elif c.scratch:
                c.notice = 'CLEAR SCRATCHPAD'
            elif c.screen == WEATHER_CONFIG:
                self.reviewed = False
                c.go(VERIFY_WEATHER)
            elif self.reviewed:
                try:
                    save_settings_section(self.root, self.snapshot, 'weather',
                                          asdict(data), remove=OBSOLETE_SETTINGS)
                except (OSError, ValueError) as error:
                    c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
                    return
                c.back()
                self.begin()
                config.restart_required = True
                c.notice = 'RESTART REQUIRED'
            return
        if c.screen != WEATHER_CONFIG:
            return
        if code == 1:
            self.draft = replace(data, policy=next_value(data.policy, POLICIES))
        elif code == 7:
            self.draft = replace(data, report_type=next_value(data.report_type, TYPES))
        elif code == 2:
            self.draft = replace(data, real_world_fallback=not data.real_world_fallback)

    @staticmethod
    def render_results(c, frame):
        request, outcome = latest_lookup(c)
        if not outcome:
            c.page = 0
            frame.center(6, 'NO ATIS LOOKUP', size=1)
            return
        count = result_page_count(outcome)
        c.page = min(c.page, count-1)
        if count > 1:
            frame.heading(TITLES[ATIS_RESULTS], f'{c.page+1}/{count}')
        frame.pair(1, f'{request.airport} {TYPE_LABELS[request.report_type]}', request.policy, size=1)
        if not outcome.attempts:
            frame.center(6, outcome.status, size=1)
            return
        if outcome.selector_attempts and c.page == count-1:
            frame.put(2, 'VATSIM SELECTORS', size=1)
            for index, (selector, status) in enumerate(outcome.selector_attempts):
                frame.pair(2*index+3, selector, status)
            return
        start = c.page * SOURCES_PER_PAGE
        for index, (provider, status) in enumerate(outcome.attempts[start:start+SOURCES_PER_PAGE]):
            row = 3*index + 2
            frame.put(row, provider, size=1)
            frame.put(row+1, status)
            if provider in outcome.unknown_coverage:
                frame.put(row+2, 'COVERAGE UNKNOWN', size=1)

    def render(self, c, frame):
        if c.screen == ATIS_RESULTS:
            self.render_results(c, frame)
            return
        data = self.draft
        if data is None:
            frame.center(6, self.error or 'SETTINGS UNAVAILABLE', size=1)
            return
        if c.screen == VERIFY_WEATHER:
            frame.put(1, 'SOURCE', size=1)
            frame.pair(2, self.saved.policy, '>' + data.policy)
            frame.put(3, 'REPORT TYPE', size=1)
            frame.pair(4, TYPE_LABELS[self.saved.report_type], '>' + TYPE_LABELS[data.report_type])
            before = 'ON' if self.saved.real_world_fallback else 'OFF'
            after = 'ON' if data.real_world_fallback else 'OFF'
            frame.put(5, f'FALLBACK {before}>{after}', size=1)
            frame.pair(10, '', 'SAVE>')
            frame.pair(12, '', 'CANCEL>')
            self.reviewed = True
            return
        frame.pair(1, 'ATIS SOURCE', 'REPORT TYPE', 1)
        frame.pair(2, '<' + data.policy, TYPE_LABELS[data.report_type] + '>')
        frame.pair(4, '<REAL FALLBACK', 'ON' if data.real_world_fallback else 'OFF')
        frame.put(9, 'STAGED CHANGES' if self.dirty else 'METAR/TAF - HOPPIE', size=1)
        if self.dirty:
            frame.pair(10, '', 'VERIFY>')
        frame.pair(12, '', 'DISCARD>')
