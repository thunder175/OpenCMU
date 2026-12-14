"""Labels and navigation consumed by the shared CDU controllers."""
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True, slots=True)
class MenuItem:
    key: int
    label: str
    action: str | int | None
    required: str = ''
    unavailable: str = ''
    size: int = 0

    def enabled(self, capabilities):
        return self.action is not None and (not self.required or self.required in capabilities)


@dataclass(frozen=True, slots=True)
class ATCLayout:
    identifier: str
    label: str
    live_index: tuple[MenuItem, ...]
    fixture_index: tuple[MenuItem, ...]
    headings: Mapping[str, str]
    requests: tuple[MenuItem, ...]
    archive_in_log: bool = False
    report_current_altitude: bool = False


@dataclass(frozen=True, slots=True)
class AOCLayout:
    identifier: str
    label: str
    menus: Mapping[str, Mapping[int, tuple[str, str]]]
    headings: Mapping[str, str]
    unavailable: frozenset[str]
    home_pages: tuple[str, ...] = ('HOME',)
    home_link_status: bool = False


@dataclass(frozen=True, slots=True)
class Presentation:
    identifier: str
    label: str
    atc: ATCLayout
    aoc: AOCLayout
    system_menu: tuple[MenuItem, ...]
    coverage: str


def render_menu_items(frame, items, capabilities=()):
    for item in items:
        enabled = item.enabled(capabilities)
        label = item.label if enabled else item.unavailable
        if not label:
            continue
        if item.key <= 6:
            frame.pair(item.key * 2, '<' + label if enabled else label, size=item.size)
        else:
            frame.pair((item.key - 6) * 2, '', label + '>' if enabled else label, size=item.size)


def menu_action(items, key, capabilities=()):
    return next((item.action for item in items
                 if item.key == key and item.enabled(capabilities)), None)
