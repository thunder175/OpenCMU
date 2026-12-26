"""Stage communications preferences for both CDU presentations."""
from dataclasses import replace

from ..core.configuration import save_settings_section, settings_snapshot
from ..services.communications import CHOICES, Providers

COMMS_CONFIG = 'COMMS CONFIG'
FIELDS = {1: 'atc', 2: 'aoc', 7: 'metar', 8: 'datis', 9: 'taf'}
LABELS = {'atc': 'ATC', 'aoc': 'AOC', 'metar': 'METAR', 'datis': 'D-ATIS', 'taf': 'TAF'}


class CommsConfig:
    def __init__(self, root):
        self.root = root
        self.staged = None
        self.error = ''

    def begin(self):
        self.staged = None
        self.error = ''
        try:
            self.snapshot, settings = settings_snapshot(self.root)
            block = settings.get('communications', {})
            if not isinstance(block, dict) or not isinstance(block.get('weather', {}), dict):
                raise ValueError('CHECK COMMS CONFIG')
            self.weather = block.get('weather', {})
            self.saved = self.staged = Providers.load(settings)
        except (OSError, ValueError) as error:
            self.error = str(error) if isinstance(error, ValueError) else 'CONFIG UNAVAILABLE'

    def next_choice(self, c, field):
        options = CHOICES[field]
        pac = c.communications.pac_settings if c.communications else None
        if field == 'aoc' and not (isinstance(pac, dict) and pac.get('server')) and self.staged.aoc != 'pac':
            options = ('hoppie', 'off')
        return replace(self.staged, **{field: options[(options.index(getattr(self.staged, field)) + 1) % len(options)]})

    @staticmethod
    def blocked(c, choices):
        return c.communications.provider_change_block(choices) if c.communications else ''

    def key(self, c, code):
        if self.staged is None:
            return
        if code in FIELDS:
            choice = self.next_choice(c, FIELDS[code])
            c.notice = self.blocked(c, choice)
            if not c.notice:
                self.staged = choice
        elif code == 11 and self.staged != self.saved:
            c.notice = self.blocked(c, self.staged)
            if c.notice:
                return
            changes = {role: getattr(self.staged, role) for role in ('atc', 'aoc')
                       if getattr(self.staged, role) != getattr(self.saved, role)}
            weather = {product: getattr(self.staged, product) for product in ('metar', 'datis', 'taf')
                       if getattr(self.staged, product) != getattr(self.saved, product)}
            if weather:
                changes['weather'] = {**self.weather, **weather}
            try:
                save_settings_section(self.root, self.snapshot, 'communications', changes)
            except (OSError, ValueError) as error:
                c.notice = str(error) if isinstance(error, ValueError) else 'CONFIG NOT SAVED'
                return
            if c.communications:
                c.communications.apply_providers(self.staged)
            self.begin()
            live = c.communications and c.communications.communications is not None
            c.notice = 'PROVIDERS APPLIED' if live else 'SAVED FOR LIVE SIM'

    def render(self, c, frame):
        if self.staged is None and not self.error:
            self.begin()
        if self.error:
            frame.center(6, self.error, 1)
            return

        def value(field, left=False):
            word = getattr(self.staged, field).upper()
            word = 'DEFAULT' if word == 'LEGACY' else word
            if self.blocked(c, self.next_choice(c, field)):
                return word
            return '<' + word if left else word + '>'

        for row, left, right in ((2, 'atc', 'metar'), (4, 'aoc', 'datis')):
            frame.pair(row - 1, LABELS[left], LABELS[right], size=1)
            frame.pair(row, value(left, left=True), value(right))
        frame.pair(5, '', LABELS['taf'], size=1)
        frame.pair(6, '', value('taf'))
        if self.staged != self.saved:
            block = self.blocked(c, self.staged)
            if block:
                frame.center(10, block, 1)
            else:
                frame.pair(10, '', 'APPLY>')
