"""Provisional 747-oriented host for the shared simulator pages."""
from dataclasses import replace
from types import MappingProxyType

from .base import MenuItem, Presentation
from .boeing import OPENCMU_AOC, PEGASUS, PEGASUS_ATC

# Until the operator's 747 reference is available, share the established
# request and dialogue pages and expose a limited, explicitly simulator menu.
FANS_747 = replace(
    PEGASUS_ATC, identifier='boeing-fans-747', label='SHARED FANS',
    live_index=(
        MenuItem(2, 'REQUEST', 'REQUEST', 'REQUEST', 'REQUEST INOP', 1),
        MenuItem(4, 'LOG', 'CURRENT'),
        MenuItem(5, 'LOGON/STATUS', 'LOGON'),
        MenuItem(12, 'ARCHIVE', 'ARCHIVE'),
    ),
    fixture_index=(
        MenuItem(2, 'REQUEST', 'REQUEST', 'REQUEST'),
        MenuItem(4, 'LOG', 'CURRENT'),
        MenuItem(5, 'LOGON/STATUS', 'LOGON'),
        MenuItem(12, 'ARCHIVE', 'ARCHIVE'),
        MenuItem(3, 'TEST CASES', 'TEST SCENARIOS', 'LOCAL ACTIVE'),
        MenuItem(9, 'FREE TEXT', 'FREE TEXT', 'LOCAL ACTIVE'),
    ),
)
FMC_747 = replace(
    OPENCMU_AOC, identifier='boeing-747-fmc', label='FMC COMM/AOC',
    headings=MappingProxyType({**OPENCMU_AOC.headings, 'HOME': 'FMC COMM'}),
    menus=MappingProxyType({**OPENCMU_AOC.menus, 'HOME': MappingProxyType({
        1: ('FLIGHT INIT', 'INIT'),
        2: ('FMC ROUTE', 'FMC ROUTE'),
        3: ('FMC WINDS', 'FMC WINDS'),
        4: ('FMC FORECAST', 'FMC FORECAST'),
        5: ('POSITION RPT', 'FMC POSITION'),
        7: ('COMPANY AOC', 'OPS'),
        8: ('WEATHER', 'WEATHER'),
        9: ('TELEX', 'TELEX'),
        11: ('LINK STATUS', 'STATUS'),
    })}),
    unavailable=OPENCMU_AOC.unavailable | {'FMC ROUTE', 'FMC WINDS', 'FMC FORECAST', 'FMC POSITION'},
)
BOEING_747 = Presentation(
    'boeing-747-400', '747-400 FANS', FANS_747, FMC_747,
    (MenuItem(2, 'FMC COMM', 2), *PEGASUS.system_menu[1:]),
    'Shared simulator pages with a provisional FMC COMM entry.',
)
