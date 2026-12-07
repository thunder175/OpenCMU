"""Weather editor within the shared CONFIG navigation."""
from dataclasses import asdict, replace

from ..core.configuration import save_settings_section, settings_snapshot
from ..services.weather.providers import REGISTRATIONS, provider_choices
from ..services.weather.models import POLICIES, TYPES, Settings
from .weather import next_value

WEATHER_CONFIG = 'CONFIG WEATHER'
VERIFY_WEATHER = 'CONFIG WX SAVE'
WEATHER_PROVIDERS = 'CONFIG WX PROVIDERS'
TITLES = {
    WEATHER_CONFIG: 'WEATHER CONFIG', VERIFY_WEATHER: 'VERIFY WEATHER SAVE',
    WEATHER_PROVIDERS: 'WEATHER PROVIDERS',
}


class WeatherConfig:
    def __init__(self, root):
        self.root = root
        self.reset()

    def reset(self):
        self.saved = self.draft = self.snapshot = None
        self.error = ''
        self.saved_providers = self.draft_providers = {}
        self.legacy_airports = False
        self.reviewed = False

    def begin(self):
        self.reset()
        try:
            self.snapshot, settings = settings_snapshot(self.root)
            values = settings.get('weather', {})
            if not isinstance(values, dict):
                raise ValueError('CHECK WEATHER CONFIG')
            self.saved = self.draft = Settings.load(values)
            self.saved_providers = provider_choices(values)
            self.draft_providers = self.saved_providers.copy()
            self.legacy_airports = "atis_info_airports" in values
        except (OSError, ValueError) as error:
            self.error = str(error) if isinstance(error, ValueError) else 'CONFIG UNAVAILABLE'

    @property
    def dirty(self):
        return self.draft != self.saved or self.draft_providers != self.saved_providers

    def key(self, c, code, config):
        if c.screen == WEATHER_PROVIDERS:
            if self.draft is not None and 1 <= code <= len(REGISTRATIONS):
                if c.scratch:
                    c.notice = 'CLEAR SCRATCHPAD'
                    return
                key = REGISTRATIONS[code-1].key
                self.draft_providers[key] = not self.draft_providers[key]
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
                                          {**asdict(data), 'providers': self.draft_providers})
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
        elif code == 4:
            self.draft = replace(data, allow_age_unverified_real_weather=not data.allow_age_unverified_real_weather)
        elif code == 10:
            c.go(WEATHER_PROVIDERS)
        elif code in (3, 9):
            key = 'warning_minutes' if code == 3 else 'max_auto_minutes'
            value = c.scratch
            if not value:
                c.scratch = str(getattr(data, key))
                return
            if len(value) > 4 or not value.isascii() or not value.isdecimal():
                c.notice = 'ENTER MINUTES'
                return
            draft = replace(data, **{key: int(value)})
            if not 0 < draft.warning_minutes <= draft.max_auto_minutes <= 1440:
                c.notice = 'CHECK AGE LIMITS'
                return
            self.draft = draft
            c.scratch = ''

    def render(self, c, frame):
        if c.screen == WEATHER_PROVIDERS:
            weather = getattr(c.link, 'weather', None)
            for index, registration in enumerate(REGISTRATIONS, 1):
                name = registration.name
                frame.put(2*index-1, name, size=1)
                enabled = self.draft_providers.get(registration.key, registration.default_enabled)
                state = weather.provider_availability(name) if weather else 'UNAVAILABLE'
                if not registration.access_verified and state != 'OFFLINE FIXTURE':
                    state = 'ACCESS UNVERIFIED'
                frame.pair(2*index, '<ON' if enabled else '<OFF', state)
            if self.legacy_airports:
                frame.put(8, 'LEGACY AIRPORTS IGNORED', size=1)
            frame.put(9, 'STAGED CHANGES' if self.dirty else 'LEFT LSK STAGES ON/OFF', size=1)
            frame.put(10, 'RETURN TO VERIFY', size=1)
            return
        data = self.draft
        if data is None:
            frame.center(6, self.error or 'SETTINGS UNAVAILABLE', size=1)
            return
        if c.screen == VERIFY_WEATHER:
            frame.put(1, 'SOURCE', size=1)
            frame.pair(2, self.saved.policy, '>' + data.policy)
            frame.put(3, 'REPORT TYPE', size=1)
            frame.pair(4, self.saved.report_type, '>' + data.report_type)
            before = 'ON' if self.saved.real_world_fallback else 'OFF'
            after = 'ON' if data.real_world_fallback else 'OFF'
            frame.put(5, f'FALLBACK {before}>{after}', size=1)
            frame.put(6, f'WARN {self.saved.warning_minutes}>{data.warning_minutes} MIN', size=1)
            frame.put(7, f'MAX {self.saved.max_auto_minutes}>{data.max_auto_minutes} MIN', size=1)
            before = 'ON' if self.saved.allow_age_unverified_real_weather else 'OFF'
            after = 'ON' if data.allow_age_unverified_real_weather else 'OFF'
            frame.put(8, f'AGE-UNVERIFIED {before}>{after}', size=1)
            switches = ' '.join(f'{label} {int(self.saved_providers[item.key])}>{int(self.draft_providers[item.key])}'
                                for label, item in zip('VIG', REGISTRATIONS))
            frame.put(9, switches, size=1)
            frame.pair(10, '', 'SAVE>')
            frame.put(11, 'VATSIM / INFO / GURU', size=1)
            frame.pair(12, '', 'CANCEL>')
            self.reviewed = True
            return
        frame.pair(1, 'ATIS SOURCE', 'REPORT TYPE', 1)
        frame.pair(2, '<' + data.policy, data.report_type + '>')
        frame.pair(4, '<REAL FALLBACK', 'ON' if data.real_world_fallback else 'OFF')
        frame.pair(5, 'WARN MIN', 'MAX AUTO MIN', 1)
        frame.pair(6, str(data.warning_minutes), str(data.max_auto_minutes))
        frame.put(7, 'ALLOW AGE-UNVERIFIED', size=1)
        frame.pair(8, '<REAL WX ' + ('ON' if data.allow_age_unverified_real_weather else 'OFF'), 'PROVIDERS>')
        frame.put(9, 'STAGED CHANGES' if self.dirty else 'METAR/TAF - HOPPIE', size=1)
        if self.dirty:
            frame.pair(10, '', 'VERIFY>')
        frame.pair(12, '', 'DISCARD>')
