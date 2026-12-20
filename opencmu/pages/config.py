"""Shared CDU configuration views. Edits are staged until explicitly saved."""
from copy import deepcopy
from dataclasses import asdict, replace

from .. import __version__
from ..core.configuration import read_settings, save_airline, save_settings_section, settings_snapshot
from ..display.renderer import COLS, Frame
from .diagnostics import DETAILS, DIAGNOSTIC_TITLES, RECOVERY, render_details, render_recovery
from .comms_config import COMMS_CONFIG, CommsConfig
from .profile_config import ProfileEditor, render_profile
from ..profiles.boeing import PEGASUS
from .simbrief_config import SIMBRIEF_CONFIG, SimBriefConfig
from .telemetry import TELEMETRY, TITLES as TELEMETRY_TITLES, render_telemetry
from .weather_config import ATIS_RESULTS, WEATHER_CONFIG, TITLES as WEATHER_TITLES, WeatherConfig
from ..services.airline import AirlineProfile, PROFILE_REGISTRY, SERVICES, TEMPLATES, profile_values, validate_profile

INDEX = {
    1: ('ACARS LINK', 'STATUS'), 7: ('AIRLINE', 'CONFIG AIRLINE'),
    2: ('FLT PLANNING', 'CONFIG FLIGHT'), 8: ('ATC CONFIG', 'CONFIG ATC'),
    3: ('AIRCRAFT', 'CONFIG AIRCRAFT'), 9: ('DISPLAY', 'CONFIG DISPLAY'),
    4: ('AOC OPTIONS', 'CONFIG AOC'), 10: ('PROFILES', 'CONFIG PROFILES'),
    5: ('DIAGNOSTICS', 'CONFIG DIAGNOSTICS'), 11: ('ABOUT', 'CONFIG ABOUT'),
    12: (COMMS_CONFIG, COMMS_CONFIG),
}
EDIT = {
    1: ('AIRLINE NAME', 'name'), 2: ('ICAO PREFIX', 'icao_prefix'),
    3: ('LOAD CONTROL', 'load_control'), 4: ('DISPATCH', 'dispatch'),
    5: ('OPERATIONS', 'operations'), 8: ('MAINTENANCE', 'maintenance'),
}
TITLES = {target: label for label, target in INDEX.values() if target != 'STATUS'}
TITLES.update({'SYSTEM CONFIG': 'OPENCMU CONFIG', 'CONFIG FIELDS': 'AIRLINE FIELDS',
               'CONFIG REQUEST': 'LOADSHEET REQUEST', 'CONFIG TEMPLATES': 'MESSAGE TEMPLATES',
               'CONFIG TEMPLATE': 'EDIT TEMPLATE', 'CONFIG SAVE': 'VERIFY AIRLINE SAVE',
               DETAILS: 'DIAGNOSTICS', TELEMETRY: 'AIRCRAFT STATUS', RECOVERY: 'RESET LOCAL SESSION'})
OOOI_CONFIG = 'CONFIG OOOI'
RULE_OPTIONS = {1: ('OUT PARK BRK', 'out_brake'), 7: ('IN PARK BRK', 'in_brake'),
                2: ('OUT BEACON', 'out_beacon'), 8: ('IN BEACON', 'in_beacon')}
TITLES[OOOI_CONFIG] = 'OOOI CONFIG'
TITLES[SIMBRIEF_CONFIG] = 'SIMBRIEF ACCOUNT'
TITLES.update(WEATHER_TITLES)
SCREENS = frozenset(TITLES)
PRESETS = tuple(PROFILE_REGISTRY)


def row(code):
    return 2 * (code if code <= 6 else code - 6)


def action(frame, code, label):
    frame.pair(row(code), '<' + label if code <= 6 else '', label + '>' if code > 6 else '')


class ConfigPages:
    def __init__(self, root, hardware_status=None, *, presentation=PEGASUS):
        self.root = root
        self.hardware_status = hardware_status
        self.profile_editor = ProfileEditor(root, presentation)
        settings = read_settings(root) if root is not None else {}
        display = settings.get('display')
        self.simbrief = SimBriefConfig(root, settings.get('simbrief'))
        self.diagnostic_mode = isinstance(display, dict) and display.get('diagnostic_mode') is True
        self.discard()
        self.restart_required = False

    def discard(self):
        self.recovery_context = None
        self.recovery_rendered = False
        self.staged = None
        self.original = None
        self.snapshot = None
        self.template = None
        self.error = ''
        self.review_seen = set()
        self.weather = WeatherConfig(self.root)
        self.comms = CommsConfig(self.root)

    def begin(self):
        if self.staged is None and not self.error:
            try:
                self.snapshot, settings = settings_snapshot(self.root)
                settings = settings.get('airline', {'preset': 'generic'})
                if not isinstance(settings, dict):
                    raise ValueError('CHECK AIRLINE CONFIG')
                self.original = asdict(AirlineProfile.from_settings({'airline': settings}))
                self.original['services'] = list(self.original['services'])
                self.staged = deepcopy(self.original)
            except (OSError, ValueError) as error:
                self.error = str(error) if isinstance(error, ValueError) else 'CONFIG UNAVAILABLE'

    def set(self, key, value):
        if self.staged[key] != value:
            self.staged[key] = value
            self.staged['preset'] = 'custom'

    def transfer(self, c, key):
        current = self.staged[key]
        if c.scratch == 'DELETE' and key == 'name':
            c.notice = 'AIRLINE NAME REQUIRED'
            return
        value = c.transfer(current)
        candidate = {**self.staged, key: value}
        try:
            validate_profile(candidate)
        except ValueError as error:
            if value != current:
                c.scratch = value
            c.notice = str(error)
            return
        self.set(key, value)

    @staticmethod
    def busy(c):
        return c.link.active or c.link.busy or c.atc.service.active or getattr(c.atc.service, 'locked', False)

    def review_pages(self):
        def lines(value):
            if isinstance(value, list):
                value = ', '.join(value)
            return [part for line in str(value or '--').splitlines()
                    for part in ([line[i:i+COLS] for i in range(0, len(line), COLS)] or [''])]

        rows = []
        for key, label in (('preset', 'PROFILE'), *((key, label) for label, key in EDIT.values()),
                           ('services', 'SERVICES'), ('loadsheet_request', 'LOADSHEET REQUEST'),
                           ('loadsheet_format', 'PARSER')):
            before, after = self.original[key], self.staged[key]
            if before != after:
                rows += [(label, 1), ('SAVED', 1), *((line, 0) for line in lines(before)),
                         ('STAGED', 1), *((line, 0) for line in lines(after))]
        for template in TEMPLATES:
            before = self.original['templates'].get(template)
            after = self.staged['templates'].get(template)
            if before != after:
                rows += [('TEMPLATE ' + template.upper(), 1), ('SAVED', 1),
                         *((line, 0) for line in lines(before)), ('STAGED', 1),
                         *((line, 0) for line in lines(after))]
        return [rows[i:i+8] for i in range(0, len(rows), 8)] or [[('NO CHANGES', 1)]]

    def toggle_diagnostics(self, c):
        try:
            previous, _ = settings_snapshot(self.root)
            save_settings_section(self.root, previous, 'display', {'diagnostic_mode': not self.diagnostic_mode})
        except (OSError, ValueError) as error:
            c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
            return
        self.diagnostic_mode = not self.diagnostic_mode

    def key(self, c, code):
        s = c.screen
        if code in (28, 29) and s == 'CONFIG SAVE' and self.staged is not None:
            c.page = max(0, min(len(self.review_pages()) - 1, c.page + (1 if code == 29 else -1)))
            return
        if code == 6:
            if s == 'SYSTEM CONFIG':
                self.discard()
            c.scratch = ''
            c.back()
            return
        if s == 'CONFIG AIRCRAFT':
            if code == 7 and self.profile_editor.ready:
                self.profile_editor.cycle()
            elif code == 11 and self.profile_editor.dirty:
                try:
                    self.profile_editor.save()
                except (OSError, ValueError) as error:
                    c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
                else:
                    c.notice = 'CDU PROFILE SAVED'
            return
        if s in WEATHER_TITLES:
            self.weather.key(c, code, self)
            return
        if s == COMMS_CONFIG:
            self.comms.key(c, code)
            return
        if s == OOOI_CONFIG and c.lifecycle:
            self.oooi_key(c, code)
            return
        if s == SIMBRIEF_CONFIG:
            if self.simbrief.key(c, code):
                self.restart_required = True
            return
        if s == 'CONFIG FLIGHT' and code == 1 and self.root is not None:
            self.simbrief.begin()
            c.go(SIMBRIEF_CONFIG)
            return
        if s == 'CONFIG FLIGHT' and code == 11 and c.lifecycle:
            c.go(OOOI_CONFIG)
            return
        if s == 'CONFIG FLIGHT' and code == 10:
            self.weather.begin()
            c.go(WEATHER_CONFIG)
            return
        if s == RECOVERY:
            service = c.atc.service
            if code == 11 and self.recovery_rendered and self.recovery_context == service.recovery_context:
                service.reset()
                c.back()
            return
        if s == 'CONFIG DIAGNOSTICS':
            if code == 9 and getattr(c.atc.service, 'can_reset', False):
                self.recovery_context = c.atc.service.recovery_context
                self.recovery_rendered = False
                c.go(RECOVERY)
            elif code == 1:
                self.toggle_diagnostics(c)
            elif code == 8 and self.diagnostic_mode:
                c.go(TELEMETRY)
            elif code == 10 and getattr(c.link, 'weather', None):
                c.go(ATIS_RESULTS)
            elif code == 11 and self.diagnostic_mode:
                c.go(DETAILS)
            return
        if s in (DETAILS, TELEMETRY):
            if code in (28, 29):
                titles = DIAGNOSTIC_TITLES if s == DETAILS else TELEMETRY_TITLES
                c.page = max(0, min(len(titles) - 1, c.page + (1 if code == 29 else -1)))
            return
        if s == 'SYSTEM CONFIG':
            if code in INDEX:
                target = INDEX[code][1]
                if target in ('CONFIG AIRLINE', 'CONFIG AOC', 'CONFIG PROFILES'):
                    self.begin()
                elif target == 'CONFIG AIRCRAFT':
                    self.profile_editor.begin()
                c.go(target)
            return
        if code == 12 and s in ('CONFIG AIRLINE', 'CONFIG AOC', 'CONFIG PROFILES', 'CONFIG SAVE'):
            self.discard()
            c.scratch = ''
            if s == 'CONFIG SAVE':
                c.back()
            c.back()
            c.notice = 'CHANGES DISCARDED'
            return
        if code == 11 and s in ('CONFIG AIRLINE', 'CONFIG AOC', 'CONFIG PROFILES'):
            if self.staged is not None and self.staged != self.original:
                if self.busy(c):
                    c.notice = 'END SESSION FIRST'
                elif c.scratch:
                    c.notice = 'CLEAR SCRATCHPAD'
                else:
                    self.review_seen.clear()
                    c.go('CONFIG SAVE')
            return
        if s == 'CONFIG FLIGHT' and code == 4 and c.flight_pages:
            c.go('INIT')
            return
        if self.staged is None:
            return
        if s == 'CONFIG AIRLINE':
            target = {1: 'CONFIG FIELDS', 2: 'CONFIG REQUEST', 3: 'CONFIG TEMPLATES'}.get(code)
            if target:
                c.go(target)
            elif code == 4:
                self.set('loadsheet_format', '' if self.staged['loadsheet_format'] else 'pagani')
        elif s == 'CONFIG FIELDS' and code in EDIT:
            self.transfer(c, EDIT[code][1])
        elif s == 'CONFIG REQUEST' and 1 <= code <= 4:
            value = self.staged['loadsheet_request']
            start = (code - 1) * 24
            if start > len(value):
                c.notice = 'ENTER PREVIOUS LINE'
                return
            part = c.transfer(value[start:start+24], limit=min(24, 80-start))
            # Keep line editing positional; shortening a segment joins the rest.
            self.set('loadsheet_request', value[:start] + part + value[start+24:])
        elif s == 'CONFIG TEMPLATES' and 1 <= code <= len(TEMPLATES):
            self.template = TEMPLATES[code - 1]
            c.go('CONFIG TEMPLATE')
        elif s == 'CONFIG TEMPLATE' and 1 <= code <= 5:
            templates = dict(self.staged['templates'])
            lines = templates.get(self.template, '').split('\n')
            if code > len(lines) + 1:
                c.notice = 'ENTER PREVIOUS LINE'
                return
            lines += [''] * (5 - len(lines))
            lines[code-1] = c.transfer(lines[code-1])
            value = '\n'.join(lines).rstrip('\n')
            if value.strip():
                templates[self.template] = value
            else:
                templates.pop(self.template, None)
            self.set('templates', templates)
        elif s == 'CONFIG AOC' and 1 <= code <= len(SERVICES):
            service = SERVICES[code - 1]
            current = self.staged['services']
            self.set('services', [item for item in SERVICES if (item in current) != (item == service)])
        elif s == 'CONFIG PROFILES' and 1 <= code <= len(PRESETS):
            preset = PRESETS[code - 1]
            self.staged = (profile_values({'preset': preset}) if preset != 'custom' else
                           {**self.staged, 'preset': preset})
        elif s == 'CONFIG SAVE' and code == 11:
            if self.busy(c):
                c.notice = 'END SESSION FIRST'
                return
            if c.scratch:
                c.notice = 'CLEAR SCRATCHPAD'
                return
            pages = self.review_pages()
            if c.page != len(pages)-1 or len(self.review_seen) != len(pages):
                c.notice = 'REVIEW ALL PAGES'
                return
            try:
                validate_profile(self.staged)
                save_airline(self.root, self.snapshot, self.staged)
            except (OSError, ValueError) as error:
                c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
                return
            c.back()
            self.discard()
            self.restart_required = True
            c.notice = 'RESTART REQUIRED'

    def oooi_key(self, c, code):
        progress = c.progress
        if code in RULE_OPTIONS:
            c.confirm = None
            key = RULE_OPTIONS[code][1]
            values = {key: not getattr(c.lifecycle.rules, key)}
        elif code == 5 and progress:
            recipient = '' if progress.authorized else progress.policy.recipient
            if recipient and c.confirm != (OOOI_CONFIG, recipient):
                c.confirm = OOOI_CONFIG, recipient
                c.notice = f'CONFIRM {recipient} REPORTS'
                return
            c.confirm = None
            values = {'authorized_recipient': recipient}
        else:
            c.confirm = None
            return
        try:
            previous, _ = settings_snapshot(self.root)
            save_settings_section(self.root, previous, 'oooi', values)
        except (OSError, ValueError) as error:
            c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
            return
        if 'authorized_recipient' in values:
            progress.authorize(values['authorized_recipient'])
        else:
            c.lifecycle.rules = replace(c.lifecycle.rules, **values)
            c.lifecycle.new_segment()

    def render_oooi(self, c, frame):
        rules = c.lifecycle.rules
        for left, right in ((1, 7), (2, 8)):
            left_label, left_key = RULE_OPTIONS[left]
            right_label, right_key = RULE_OPTIONS[right]
            frame.pair(row(left) - 1, left_label, right_label, size=1)
            frame.pair(row(left), '<ON' if getattr(rules, left_key) else '<OFF',
                       'ON>' if getattr(rules, right_key) else 'OFF>')
        frame.put(5, 'IN ENGINE SHUTDOWN REQD', size=1)
        if c.progress:
            frame.pair(9, 'REPORT AUTH', c.progress.policy.recipient, size=1)
            action(frame, 5, 'REVOKE' if c.progress.authorized else 'AUTHORIZE')
        else:
            frame.put(9, 'REPORTING UNAVAILABLE', size=1)

    def render(self, c):
        screen = c.screen
        frame = Frame()
        frame.heading(TITLES[screen])
        if screen not in (RECOVERY, 'CONFIG AIRCRAFT'):
            action(frame, 6, 'RETURN')
        if screen == 'CONFIG AIRCRAFT':
            render_profile(c, frame, self.profile_editor)
        elif screen in WEATHER_TITLES:
            self.weather.render(c, frame)
        elif screen == COMMS_CONFIG:
            self.comms.render(c, frame)
        elif screen == SIMBRIEF_CONFIG:
            self.simbrief.render(c, frame)
        elif screen == OOOI_CONFIG and c.lifecycle:
            self.render_oooi(c, frame)
        elif screen == 'SYSTEM CONFIG':
            for code in range(1, 6):
                frame.pair(row(code), '<' + INDEX[code][0], INDEX[code+6][0] + '>')
            frame.pair(12, '<RETURN', COMMS_CONFIG + '>')
        elif screen == 'CONFIG DIAGNOSTICS':
            frame.put(1, 'DIAGNOSTIC MODE', size=1)
            action(frame, 1, 'ON' if self.diagnostic_mode else 'OFF')
            frame.put(3, 'VERSION', size=1)
            frame.put(4, __version__)
            if getattr(c.atc.service, 'can_reset', False):
                action(frame, 9, 'ATC RECOVERY')
            if getattr(c.link, 'weather', None):
                action(frame, 10, 'ATIS RESULTS')
            if self.diagnostic_mode:
                action(frame, 8, 'TELEMETRY')
                action(frame, 11, 'DETAILS')
        elif screen == RECOVERY:
            self.recovery_rendered = (self.recovery_context is not None
                                      and self.recovery_context == c.atc.service.recovery_context)
            render_recovery(frame, self.recovery_rendered)
        elif screen == DETAILS:
            render_details(c, frame, self.hardware_status)
        elif screen == TELEMETRY:
            landing = getattr(c.telemetry, 'landing_status', None) if c.page == 3 else None
            render_telemetry(frame, c.telemetry.snapshot(), c.page, landing() if landing else ('OFF', 0))
        elif screen in ('CONFIG AIRLINE', 'CONFIG AOC', 'CONFIG PROFILES', 'CONFIG FIELDS',
                        'CONFIG REQUEST', 'CONFIG TEMPLATES', 'CONFIG TEMPLATE', 'CONFIG SAVE'):
            self.render_airline(c, frame)
        else:
            lines = {
                'CONFIG FLIGHT': (),
                'CONFIG ATC': ('CURRENT PROFILE', self.atc_mode(c), 'PROVIDER IN COMMS CONFIG'),
                'CONFIG DISPLAY': ('24 COLS / 14 ROWS', 'DISPLAY EDIT UNAVAIL'),
                'CONFIG ABOUT': ('OPENCMU ' + __version__.upper(), 'FLIGHT SIMULATION ONLY', 'MIT LICENSE'),
            }[screen]
            for i, line in enumerate(lines, 1):
                frame.center(i*2, line, size=1 if i == 3 else 0)
            if screen == 'CONFIG FLIGHT':
                if self.root is not None:
                    state = 'CONFIGURED' if self.simbrief.configured else 'NOT CONFIGURED'
                    frame.pair(2, '<SIMBRIEF', state, size=1)
                if c.flight_pages:
                    action(frame, 4, 'FLT INIT')
                action(frame, 10, 'WEATHER')
                if c.lifecycle:
                    action(frame, 11, 'OOOI')
        if self.restart_required:
            frame.center(11, 'RESTART REQUIRED', size=1)
        notice = c.notice or self.error
        frame.put(13, notice or c.scratch, color='a' if notice else 'g')
        return frame

    @staticmethod
    def atc_mode(c):
        service = c.atc.service
        if not getattr(service, 'network_atc', False):
            return 'LOCAL / OFFLINE'
        return 'CPDLC ENABLED' if service.live_sim else 'OFFLINE FIXTURE'

    def render_airline(self, c, frame):
        self.begin()
        data = self.staged
        if data is None:
            frame.center(6, 'SETTINGS READ ONLY')
            return
        screen = c.screen
        if screen == 'CONFIG AIRLINE':
            active_name = c.airline.name if c.airline else 'Generic'
            frame.put(1, active_name, size=1)
            label = 'STAGED CHANGES' if data != self.original else 'ACTIVE NAME ABOVE'
            frame.put(9, label, size=1)
            action(frame, 1, 'AIRLINE FIELDS')
            action(frame, 2, 'REQUEST TEXT')
            action(frame, 3, 'MESSAGE TEMPLATES')
            frame.put(7, 'LOADSHEET PARSER', size=1)
            action(frame, 4, 'PAGANI' if data['loadsheet_format'] == 'pagani' else 'RAW TELEX')
        elif screen == 'CONFIG FIELDS':
            for code in (1, 3, 4, 5):
                label, key = EDIT[code]
                frame.put(row(code)-1, label, size=1)
                frame.put(row(code), data[key] or '[ ]')
            frame.pair(3, 'ICAO PREFIX', 'MAINTENANCE', size=1)
            frame.pair(4, data['icao_prefix'] or '[ ]', data['maintenance'] or '[ ]')
        elif screen == 'CONFIG REQUEST':
            for i in range(4):
                frame.put(row(i+1), data['loadsheet_request'][i*24:(i+1)*24] or '[ ]')
            frame.put(10, 'EDIT BY LINE', size=1)
        elif screen == 'CONFIG TEMPLATES':
            for code, service in enumerate(TEMPLATES, 1):
                action(frame, code, service.upper())
        elif screen == 'CONFIG TEMPLATE':
            frame.put(1, self.template.upper(), size=1)
            lines = data['templates'].get(self.template, '').split('\n')
            for code in range(1, 6):
                frame.put(row(code), lines[code-1] if code <= len(lines) and lines[code-1] else '[ ]')
        elif screen == 'CONFIG AOC':
            for code, service in enumerate(SERVICES, 1):
                address = data['load_control' if service == 'loadsheet' else service]
                state = 'OFF'
                if service in data['services']:
                    state = 'ON' if address else 'MANUAL ENTRY' if service == 'dispatch' else 'NO ADDRESS'
                    if service == 'loadsheet' and address and not data['loadsheet_request'].strip():
                        state = 'NO REQUEST'
                frame.pair(row(code), '<' + service.upper(), state)
            frame.put(9, 'GENERIC TELEX IS MANUAL', size=1)
        elif screen == 'CONFIG PROFILES':
            for code, preset in enumerate(PRESETS, 1):
                frame.pair(row(code), '<' + PROFILE_REGISTRY[preset]['name'].upper(),
                           'SET' if preset == data['preset'] else '')
        elif screen == 'CONFIG SAVE':
            pages = self.review_pages()
            c.page = min(c.page, len(pages)-1)
            frame.heading(TITLES[screen], f'{c.page+1}/{len(pages)}')
            for r, (line, size) in enumerate(pages[c.page], 2):
                frame.put(r, line, size=size)
            self.review_seen.add(c.page)
            if self.busy(c):
                frame.put(10, 'END SESSION FIRST', size=1)
            elif c.scratch:
                frame.put(10, 'CLEAR SCRATCHPAD', size=1)
            elif c.page == len(pages)-1 and len(self.review_seen) == len(pages):
                action(frame, 11, 'SAVE')
            else:
                frame.put(10, 'REVIEW ALL PAGES', size=1)
            action(frame, 12, 'CANCEL')
        if screen in ('CONFIG AIRLINE', 'CONFIG PROFILES', 'CONFIG AOC'):
            if data != self.original and not self.busy(c) and not c.scratch:
                action(frame, 11, 'VERIFY')
            action(frame, 12, 'DISCARD')
