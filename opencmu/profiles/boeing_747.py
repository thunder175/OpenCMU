"""747-400 presentation using shared simulator communications services."""
from dataclasses import replace
from types import MappingProxyType

from .base import MenuItem, Presentation
from .boeing import BOEING_REQUESTS, FIXTURE_DIALOGUES, OPENCMU_AOC, PEGASUS, PEGASUS_ATC

FANS_747 = replace(
    PEGASUS_ATC, identifier='boeing-fans-747', label='747 FANS',
    live_index=(
        MenuItem(1, '', None, unavailable='EMERG INOP', size=1),
        MenuItem(7, '', None, unavailable='POS RPT INOP', size=1),
        MenuItem(2, 'REQUEST', 'REQUEST', 'REQUEST', 'REQUEST INOP', 1),
        MenuItem(8, '', None, unavailable='EXPECT INOP', size=1),
        MenuItem(3, '', None, unavailable='REPORT INOP', size=1),
        MenuItem(10, '', None, unavailable='CLRNC INOP', size=1),
        MenuItem(4, 'LOG', 'CURRENT'),
        MenuItem(11, '', None, unavailable='VOICE INOP', size=1),
        MenuItem(5, 'LOGON/STATUS', 'LOGON'),
        MenuItem(6, '', None, unavailable='PRINT LOG INOP', size=1),
    ),
    fixture_index=(
        *FIXTURE_DIALOGUES,
        MenuItem(2, 'REQUEST', 'REQUEST', 'REQUEST'),
        MenuItem(4, 'LOG', 'CURRENT'),
        MenuItem(5, 'LOGON/STATUS', 'LOGON'),
        MenuItem(3, 'TEST CASES', 'TEST SCENARIOS', 'LOCAL ACTIVE'),
        MenuItem(9, 'FREE TEXT', 'FREE TEXT', 'LOCAL ACTIVE'),
    ),
    headings=MappingProxyType({'VERIFY REQUEST': 'VERIFY REQUEST'}),
    requests=BOEING_REQUESTS,
    archive_in_log=True,
    report_current_altitude=True,
)

# Native functions retain the documented grouping. Company AOC leads to the
# independent OpenCMU services and does not substitute for native FMC data.
FMC_747 = replace(
    OPENCMU_AOC, identifier='boeing-747-fmc', label='FMC COMM/AOC',
    headings=MappingProxyType({**OPENCMU_AOC.headings, 'HOME': 'FMC COMM'}),
    menus=MappingProxyType({**OPENCMU_AOC.menus,
        'HOME': MappingProxyType({
            1: ('RTE 1', 'FMC ROUTE'),
            2: ('DES FORECAST', 'FMC FORECAST'),
            7: ('POS REPORT', 'FMC POSITION'),
            10: ('COMPANY AOC', 'OPS'),
        }),
        'FMC COMM REQUESTS': MappingProxyType({
            1: ('RTE REQUEST', 'FMC ROUTE REQUEST'),
            2: ('WIND REQUEST', 'FMC WIND REQUEST'),
            7: ('CO ROUTE', 'FMC CO ROUTE'),
            10: ('LINK STATUS', 'STATUS'),
        }),
    }),
    unavailable=OPENCMU_AOC.unavailable | {
        'FMC ROUTE', 'FMC FORECAST', 'FMC POSITION',
        'FMC ROUTE REQUEST', 'FMC WIND REQUEST', 'FMC CO ROUTE',
    },
    home_pages=('HOME', 'FMC COMM REQUESTS'),
    home_link_status=True,
)
BOEING_747 = Presentation(
    'boeing-747-400', '747-400 FANS', FANS_747, FMC_747,
    (MenuItem(2, 'FMC COMM', 2), *PEGASUS.system_menu[1:]),
    '747 ATC index and FMC COMM organization with shared simulator services.',
)
