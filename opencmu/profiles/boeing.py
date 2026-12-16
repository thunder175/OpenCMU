"""Shared Boeing pages and the backward-compatible Pegasus preset."""
from types import MappingProxyType

from ..pages.catalog import MENUS, TITLES, UNAVAILABLE
from .base import AOCLayout, ATCLayout, MenuItem, Presentation

SYSTEM_MENU = (
    MenuItem(2, 'ACARS', 2),
    MenuItem(3, 'ATC', 1),
    MenuItem(10, 'CONFIG', 'SYSTEM CONFIG'),
)
LIVE_INDEX = (
    MenuItem(1, '', None, unavailable='EMERG INOP', size=1),
    MenuItem(7, '', None, unavailable='POS RPT INOP', size=1),
    MenuItem(2, 'REQUEST', 'REQUEST', 'REQUEST', 'REQUEST INOP', 1),
    MenuItem(8, '', None, unavailable='EXPECT INOP', size=1),
    MenuItem(3, '', None, unavailable='RPT INOP', size=1),
    MenuItem(9, '', None, unavailable='FREE TEXT INOP', size=1),
    MenuItem(4, 'LOG', 'CURRENT'),
    MenuItem(10, '', None, unavailable='CLRNC INOP'),
    MenuItem(5, 'LOGON/STATUS', 'LOGON'),
    MenuItem(11, '', None, unavailable='VOICE INOP'),
    MenuItem(6, 'ARCHIVE', 'ARCHIVE'),
)
FIXTURE_DIALOGUES = (
    MenuItem(7, 'POS RPT', 'POS RPT', 'OCEANIC'),
    MenuItem(8, 'EXPECT', 'EXPECT', 'FIXTURE REQUEST'),
    MenuItem(10, 'REPORT', 'REPORT', 'LOCAL REPORT'),
)
FIXTURE_INDEX = (
    *FIXTURE_DIALOGUES,
    MenuItem(1, 'ARCHIVE', 'ARCHIVE'),
    MenuItem(2, 'REQUEST', 'REQUEST', 'REQUEST'),
    MenuItem(4, 'LOG', 'CURRENT'),
    MenuItem(5, 'LOGON/STATUS', 'LOGON'),
    MenuItem(11, 'TEST MSG', 'INJECT', 'LOCAL ACTIVE'),
    MenuItem(3, 'TEST CASES', 'TEST SCENARIOS', 'LOCAL ACTIVE'),
    MenuItem(9, 'FREE TEXT', 'FREE TEXT', 'LOCAL ACTIVE'),
)
BOEING_REQUESTS = (
    MenuItem(1, 'ALTITUDE', 'ALTITUDE', 'ALTITUDE'),
    MenuItem(2, 'SPEED', 'SPEED', 'SPEED'),
    MenuItem(3, 'OFFSET INOP', 'OFFSET'),
    MenuItem(4, 'ROUTE REQUEST', 'ROUTE', 'ROUTE'),
)
REQUEST_MENU = (*BOEING_REQUESTS,
    MenuItem(7, 'VOICE CONTACT', 'VOICE', 'VOICE'),
)
PEGASUS_ATC = ATCLayout('boeing-fans-pegasus', 'PEGASUS', LIVE_INDEX, FIXTURE_INDEX,
                        MappingProxyType({}), REQUEST_MENU)
OPENCMU_AOC = AOCLayout(
    'opencmu-aoc', 'OPENCMU AOC',
    MappingProxyType({name: MappingProxyType(dict(items)) for name, items in MENUS.items()}),
    MappingProxyType(dict(TITLES)), UNAVAILABLE,
)
PEGASUS = Presentation('boeing-757-767-pegasus', '757/767 PEGASUS', PEGASUS_ATC, OPENCMU_AOC, SYSTEM_MENU,
                       'Default Pegasus presentation.')
