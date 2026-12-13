"""Staged profile settings shared by SoftCDU and the physical CONFIG page."""
from pathlib import PurePosixPath

from ..core.configuration import save_settings_section, settings_snapshot
from ..profiles.registry import PROFILES, resolve_profile


class ProfileEditor:
    def __init__(self, root, active):
        self.root, self.active = root, active
        self.original = self.staged = active
        self.issue = ''
        self.ready = False
        self.repair = False

    def begin(self):
        try:
            self.snapshot, settings = settings_snapshot(self.root)
        except (OSError, ValueError) as error:
            self.issue = str(error) if isinstance(error, ValueError) else 'CONFIG NOT AVAILABLE'
            self.ready = False
            return
        selection = resolve_profile(settings)
        self.original = self.staged = selection.profile
        self.issue = selection.issue
        self.repair = False
        self.ready = isinstance(settings.get('cdu', {}), dict)

    @property
    def dirty(self):
        return self.ready and (self.staged != self.original or self.repair)

    def select(self, identifier):
        if identifier not in PROFILES:
            raise ValueError('UNKNOWN CDU PROFILE')
        self.staged = PROFILES[identifier]
        self.repair = bool(self.issue)

    def cycle(self):
        options = tuple(PROFILES)
        self.select(options[(options.index(self.staged.identifier) + 1) % len(options)])

    def save(self):
        if not self.dirty:
            return
        save_settings_section(self.root, self.snapshot, 'cdu', {'profile': self.staged.identifier},
                              remove=('atc_layout', 'aoc_layout'))
        self.begin()


def aircraft_label(cdu):
    aircraft = cdu.telemetry.snapshot().value('aircraft_id')
    if aircraft:
        return PurePosixPath(aircraft).stem[:24]
    return cdu.native_adapter or 'NO AIRCRAFT DATA'


def render_profile(cdu, frame, editor):
    frame.pair(1, 'SELECTED PROFILE', 'PRESET', size=1)
    frame.pair(2, editor.staged.label, 'NEXT>' if editor.ready else '')
    frame.put(3, 'ACTIVE PROFILE', size=1)
    frame.put(4, editor.active.label)
    frame.pair(5, 'ATC', 'AOC', size=1)
    frame.pair(6, editor.staged.atc.label, editor.staged.aoc.label)
    frame.put(7, 'SIM AIRCRAFT / ADAPTER', size=1)
    frame.put(8, aircraft_label(cdu))
    if editor.issue:
        frame.put(9, editor.issue, size=1, color='a')
    elif editor.original != editor.active:
        frame.put(9, 'RESTART TO APPLY', size=1)
    if editor.dirty:
        frame.pair(10, '', 'SAVE>')
    frame.pair(12, '<CANCEL' if editor.dirty else '<RETURN')
