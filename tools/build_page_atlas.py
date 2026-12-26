"""Render a deterministic 24×14 page atlas from synthetic, offline sessions."""
import argparse
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
from types import SimpleNamespace
import re
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from opencmu import __version__
from opencmu.profiles.boeing import PEGASUS
from opencmu.profiles.registry import PROFILES
from opencmu.core.session import Session
from opencmu.display.renderer import COLS, ROWS
from opencmu.pages.catalog import MENUS
from opencmu.pages.config import EDIT, INDEX, OOOI_CONFIG, SCREENS as CONFIG_SCREENS
from opencmu.pages.comms_config import COMMS_CONFIG
from opencmu.services.oooi import Event
from opencmu.services.progress import Policy, Progress
from opencmu.pages.diagnostics import DETAILS, RECOVERY
from opencmu.pages.telemetry import TELEMETRY, TITLES as TELEMETRY_TITLES
from opencmu.services.telemetry.fixtures import FixtureTelemetry
from opencmu.services.telemetry.model import NullTelemetry
from opencmu.services.comms_journal import CommsJournal
from opencmu.pages.flight import SCREENS as FLIGHT_SCREENS
from opencmu.pages.loadsheet import SCREEN_NAMES as LOADSHEET_SCREENS
from opencmu.pages.simbrief_config import SIMBRIEF_CONFIG
from opencmu.pages.weather_config import ATIS_RESULTS
from opencmu.services.cpdlc_lab import ProtocolLabATC
from opencmu.services.hoppie import Link
from opencmu.services.communications import Providers
from opencmu.services.pac import parse_hello
from opencmu.services.live_atc import LiveATC
from opencmu.services.simbrief import normalize_ofp
from opencmu.services.mock_atc import MockNetworkATC
from opencmu.services.virtual_atc import VirtualATC
from opencmu.services.weather.fixtures import FixtureWeather
from opencmu.services.weather.manager import Outcome
from opencmu.services.weather.models import Request, Station

ACARS_SCREENS = (set(MENUS) | {target for menu in MENUS.values() for _, target in menu.values()}
                | FLIGHT_SCREENS | LOADSHEET_SCREENS
                | {'LOADSHEET', 'LOADSHEET SEND', 'LOADSHEET REVIEW', 'DISPATCH', 'DETAIL', 'EDITOR',
                   'TELEX REPLACE'})
ATC_REFERENCES = {
    'LOGON': ('17-1 to 17-8', '1L facility and 2L flight number. OpenCMU relay, service and recovery states; no ADS or tail-number prerequisite.'),
    'INDEX': ('17-20', 'REQUEST 2L, LOG 4L and LOGON/STATUS 5L. Archive and test actions are OpenCMU extensions.'),
    'LOG': ('17-51', 'Right LSK opens a displayed message. Local five-row list and archive preserve session scope.'),
    'UPLINK': ('17-21, 17-22, 17-37', 'UTC heading and pagination. Eligible Live Simulation replies use 4L standby, 5L negative and 5R positive.'),
    'VERIFY RESPONSE': ('17-25', 'Explicit confirmation. Simulated response categories and peer reference are OpenCMU-specific.'),
    'REQUEST': ('17-30', 'Altitude 1L, speed 2L and route 4L. Voice is available in offline fixtures.'),
    'ALTITUDE': ('17-31', 'Local explicit direction and climb with weather. No inferred direction.'),
    'SPEED': ('17-32', 'One IAS or Mach entry at 1L. OpenCMU validates the entry.'),
    'ROUTE': ('17-34', 'Live Simulation accepts one direct fix. Offline fixtures accept a synthetic route.'),
    'VOICE': ('17-28, 17-29', 'Voice action uses an offline request entry before verification.'),
    'VERIFY REQUEST': ('17-36', 'Pilot review followed by SEND at 5R. Live Simulation shows the wire text, station and flight.'),
}
ATC_SCREENS = (set(ATC_REFERENCES) - {'ALTITUDE', 'SPEED', 'ROUTE', 'VOICE'} | {
    'REQUEST ENTRY', 'VERIFY LOGON', 'CANCEL TRANSFER', 'SESSION RESET', 'PEER CLOSE VERIFY', 'LAB RESET', 'TEST SCENARIOS',
    'FREE TEXT', 'VERIFY TEXT', 'END VERIFY',
})
AOC_REFERENCES = {
    'HOME': ('01', 'The 1R and 2R menu entries follow the reference. OpenCMU adds link status.'),
    'OPS': ('02', 'Phase folders and shared shortcuts follow the reference. Link status remains available at 5R.'),
    'PREFLIGHT': ('06', 'Phase navigation with an optional OpenCMU loadsheet shortcut.'),
    'INFLIGHT': ('55', 'Phase navigation and operations shortcut. The diversion form remains unavailable.'),
    'POSTFLIGHT': ('56', 'Phase navigation. Automatic closeout remains unavailable.'),
    'INBOX': ('03', 'Five selectable rows. NEW changes to OLD when the message opens.'),
    'DETAIL': ('04', 'OPENED changes to VIEWED at the final page. Eligible received TELEX includes a 6R reply shortcut.'),
    'OUTBOX': ('03', 'Separate OpenCMU sent history uses the list convention. BlueBird has no separate sent page.'),
    'INIT': ('07, 08', 'Flight, origin and destination use the documented entry rows. SimBrief review and adoption are separate.'),
    'FLIGHT LOG': ('34, 35', 'OpenCMU OOOI status, event editing, flight totals and reporting for the current leg.'),
    'WEATHER': ('36', 'METAR 1L, TAF 1R and ATIS 2L.'),
    'METAR': ('37', 'One airport at 1L and send at 5R. No second-airport request.'),
    'TAF': ('38', 'One airport at 1L and send at 5R. No second-airport request.'),
    'ATIS STATIONS': ('', 'Choose a station when the lookup requires pilot selection.'),
    'ATIS': ('39, 40', 'Airport 1L, source 1R, DEP or ARR preference at 2L and send 5R. Requests are single reports. Review received bulletins through the shared ACARS inbox.'),
    'COMMS': ('41', 'Retains the existing recipient shortcuts. OpenCMU can add dispatch and sent history.'),
    'EDITOR': ('42, 43', 'Five lines over two pages. 5R keeps the draft and returns to its parent form.'),
    'OPS COMMS': ('44', 'Editable/configurable recipient and an optional template. Free text is reviewed before sending.'),
    'DISPATCH': ('44', 'OpenCMU offers a separate configurable destination.'),
    'MX COMMS': ('45', 'Editable/configurable recipient and an optional template.'),
    'TELEX': ('47', 'Manual recipient and explicit send confirmation. NEXT at 1R cycles the five most recently relayed destinations.'),
    'PERFORMANCE': ('10', 'Menu navigation only. Request and result actions remain unavailable.'),
    'TO REQUEST': ('11–16', 'Placeholder. No takeoff-performance computation or service request.'),
    'TO RESULT': ('17–24', 'Placeholder. No performance results or FMC loading.'),
    'LDG REQUEST': ('27, 28', 'Placeholder. No landing-performance computation.'),
    'LDG RESULT': ('29', 'Placeholder. No landing-performance results.'),
    'WEIGHT': ('30', 'Menu navigation only. Structured PAC loadsheets are a separate airline workflow.'),
    'WB REQUEST': ('31, 32', 'Placeholder. No automated aircraft weight and balance request.'),
    'WB ACCEPT': ('33', 'Placeholder. PAC loadsheet review and acceptance use separate pages.'),
    'IN RANGE': ('46', 'Placeholder. No automated arrival reporting.'),
    'DELAY': ('48', 'Placeholder. No automatic company reports.'),
    'ATS': ('49', 'Unsupported clearances are marked INOP. Use MENU → ATC for the separate Pegasus-inspired CPDLC application.'),
    'DEP CLNC': ('50, 53', 'Placeholder. No departure clearance submission from this AOC page.'),
    'OCEANIC': ('51, 52', 'Placeholder. No oceanic clearance submission from this AOC page.'),
    'DIVERT': ('54', 'Placeholder. No diversion reports or automatic flight changes.'),
    'CLOSEOUT': ('57, 58', 'Placeholder. No automatic flight termination reports.'),
}
FIELD_CONTROLS = {
    ('ACARS', 'STATUS'): ('1L callsign', '5R connect/disconnect'),
    ('CONFIG', 'STATUS'): ('1L callsign', '5R connect/disconnect'),
    ('ACARS', 'INIT'): ('1L flight', '2L origin', '2R destination', '3L alternate'),
    ('ACARS', 'METAR'): ('1L airport',),
    ('ACARS', 'TAF'): ('1L airport',),
    ('ACARS', 'ATIS'): ('1L airport',),
    ('ACARS', 'TELEX'): ('1L recipient',),
    ('ACARS', 'DISPATCH'): ('1L recipient',),
    ('ACARS', 'OPS COMMS'): ('1L recipient',),
    ('ACARS', 'MX COMMS'): ('1L recipient',),
    ('ACARS', 'EDITOR'): ('1L–4L text entry', 'PREV/NEXT editor pages'),
    ('ACARS', 'DETAIL'): ('PREV/NEXT review pages',),
    ('CONFIG', SIMBRIEF_CONFIG): ('1L username', '2L pilot ID'),
    ('ATC', 'LOGON'): ('1L station where enabled', '2L flight in local/lab mode'),
    ('ATC', 'UPLINK'): ('PREV/NEXT message pages',),
    ('ATC', 'ALTITUDE'): ('1L altitude',),
    ('ATC', 'SPEED'): ('1L speed',),
    ('ATC', 'ROUTE'): ('1L route',),
}
FIXED_UTC = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
BODY = 'SIMULATION TEST MESSAGE / SYNTHETIC DATA ONLY'

# Original synthetic PAC example. It is not copied from any manual or airline.
SHEET = ('LOADSHEET FINAL 1200Z EDNO 3 PAC42/07DEC KJFK KORD B763 N000SIM CREW 3 '
         'ZFW 200000 MAX 240000 TOF 40000 TOW 240000 MAX 300000 TIF 28000 '
         'LAW 212000 MAX 260000 PAYLOAD 40000 LB WEIGHTS IN LB -- PAC LOAD CONTROL --')


class FixedClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_UTC.astimezone(tz) if tz is not None else FIXED_UTC.replace(tzinfo=None)


def no_exchange(*args):
    raise AssertionError('The page atlas cannot use a network exchange')


@dataclass(frozen=True)
class Page:
    system: str
    screen: str
    state: str
    cells: tuple
    figure: str
    reference: str
    notes: str
    controls: tuple
    audit: tuple
    profile: str = ''
    definition: str = 'Shared'


def text_rows(cells):
    return tuple(''.join(cell[0] if cell else ' ' for cell in cells[i:i+COLS])
                 for i in range(0, len(cells), COLS))


def prompts(cells):
    controls = []
    for i, line in enumerate(text_rows(cells)[2:13:2], 1):
        if line.startswith('<'):
            label = re.split(r'\s{2,}', line[1:].rstrip(), maxsplit=1)[0]
            controls.append(f'{i}L {label}')
        if line.endswith(('>', '*')):
            label = re.split(r'\s{2,}', line[:-1].strip())[-1]
            controls.append(f'{i}R {label}')
    return controls


def capture(session, system, screen, state='', *, controls=(), variant=None):
    """Use the production renderer and record writes clipped or overwritten."""
    from opencmu.display.renderer import Frame

    flaws = {}
    put, pair, center, heading = Frame.put, Frame.pair, Frame.center, Frame.heading

    def note(frame, row, message):
        flaws.setdefault(frame, []).append((row, message))

    def check_put(frame, row, value, at=0, size=0, color='g'):
        value = str(value)
        if at < 0 or at+len(value.rstrip()) > COLS:
            note(frame, row, f'clipped {value!r}')
        for col, char in enumerate(value, at):
            if 0 <= col < COLS and char != ' ' and frame.grid[row][col] and frame.grid[row][col][0] != char:
                note(frame, row, f'overlap at column {col+1}')
                break
        return put(frame, row, value, at, size, color)

    def check_pair(frame, row, left='', right='', size=0):
        if len(str(left)) + len(str(right)) > COLS:
            note(frame, row, f'paired labels {left!r} / {right!r}')
        return pair(frame, row, left, right, size)

    def check_center(frame, row, value, size=0, color='g'):
        if len(str(value)) > COLS:
            note(frame, row, f'clipped {value!r}')
        return center(frame, row, value, size, color)

    def check_heading(frame, value, page=''):
        flaws[frame] = [item for item in flaws.get(frame, ()) if item[0] != 0]
        if len(value) + (len(page)+1 if page else 0) > COLS:
            note(frame, 0, f'clipped heading {value!r}')
        return heading(frame, value, page)

    with (patch.object(Frame, 'put', check_put), patch.object(Frame, 'pair', check_pair),
          patch.object(Frame, 'center', check_center), patch.object(Frame, 'heading', check_heading)):
        cells = tuple(json.loads(session.render())['Data'])
    reference = ''
    presentation = session.presentation
    if system == 'ATC':
        reference = 'Pegasus' if presentation is PEGASUS else 'Shared Boeing FANS / OpenCMU'
        figure, notes = ATC_REFERENCES.get(variant or screen, ('', 'OpenCMU simulator extension.'))
    elif system == 'CONFIG':
        figure, notes = '', ('OpenCMU provider selections apply when the affected services are disconnected.'
                             if screen == COMMS_CONFIG else 'OpenCMU configuration. Editable airline settings apply after restart.')
    elif screen in LOADSHEET_SCREENS or screen.startswith('LOADSHEET'):
        figure, notes = '', 'OpenCMU airline-specific review. PAC formatting follows the airline message format.'
    else:
        reference = 'BlueBird v1.01'
        figure, notes = AOC_REFERENCES.get(screen, ('', 'OpenCMU implementation or extension.'))
    name = variant or screen
    controls = (*prompts(cells), *FIELD_CONTROLS.get((system, name), ()), *controls)
    specific = (system == 'ATC' and screen == 'INDEX' or system == 'ACARS' and screen == 'HOME'
                or system == 'CONFIG' and screen == 'SYSTEM MENU')
    if system == 'ACARS':
        menu = presentation.aoc.menus.get(session.cdu.aoc_menu_page(), {})
        controls += tuple(f'{label} → {target}' for label, target in menu.values()
                          if target not in presentation.aoc.unavailable)
        if screen == 'HOME' and len(presentation.aoc.home_pages) > 1:
            if session.cdu.page > 0:
                controls += ('PREV PAGE → FMC COMM',)
            if session.cdu.page < len(presentation.aoc.home_pages)-1:
                controls += ('NEXT PAGE → FMC COMM REQUESTS',)
    if system == 'ATC' and screen == 'INDEX':
        items, capabilities = session.cdu.atc.index_menu()
        controls += tuple(f'{item.label} → {item.action}' for item in items if item.enabled(capabilities))
    if system == 'ATC' and screen == 'REQUEST':
        capabilities = session.cdu.atc.request_capabilities()
        controls += tuple(f'{item.label} → {item.action} REQUEST' for item in presentation.atc.requests
                          if item.enabled(capabilities))
    if system == 'CONFIG' and screen == 'SYSTEM MENU':
        destinations = {1: 'ATC', 2: 'Company communications', 'SYSTEM CONFIG': 'CONFIG index'}
        controls += tuple(f'{item.label} → {destinations[item.action]}' for item in presentation.system_menu)
    if presentation is not PEGASUS:
        if system == 'ATC' and screen == 'INDEX':
            reference, figure, notes = '747 FCOM', '5.33.2–3', 'Live index follows documented function positions. Offline fixtures show local tools.'
        elif system == 'ATC' and screen == 'LOG':
            specific = True
            controls += ('6R → ATC ARCHIVE' if session.cdu.atc.log_scope == 'CURRENT' else '6R → ATC LOG',)
            reference, figure, notes = '747 FCOM', '5.33.28–30', 'Shared log with an OpenCMU archive toggle.'
        elif system == 'ATC' and screen == 'VERIFY REQUEST':
            specific = True
            reference, figure, notes = '747 FCOM', '5.33.20–21', 'Shared simulator verification under the 747 title.'
        elif system == 'ACARS' and screen == 'HOME':
            reference = '747 FCOM'
            figure = '5.34.1–2' if session.cdu.page == 0 else '5.34.3–4'
            notes = '747 company datalink grouping with separate OpenCMU company-service and link-status entries.'
        elif specific:
            figure, notes = '', 'OpenCMU presentation entry point.'
    if system == 'ATC' and screen in ('POS RPT', 'VERIFY POS', 'ADS LAB'):
        specific = screen != 'ADS LAB'
        reference = '767 FCOM Rev 24' if presentation is PEGASUS else '747 FCOM'
        if specific:
            figure = '5.45.30–32' if presentation is PEGASUS else '5.33.42–44'
            notes = 'Local waypoint exercise. * marks manual input. Only local history can be recorded.'
        else:
            figure = '5.45.4–6' if presentation is PEGASUS else '5.33.31–33'
            notes = 'Synthetic periodic contract only. Controls are OpenCMU lab extensions.'
    return Page(system, name, state, cells, figure, reference, notes, controls,
                tuple(item for group in flaws.values() for item in group),
                presentation.identifier, 'Profile-specific' if specific else 'Shared')


def pac_pages(root, presentation):
    root.mkdir()
    origin = 'https://pac.example.invalid'
    (root / 'config.json').write_text(json.dumps({'va_reporting': {'provider': 'pac', 'server': origin}}))
    session = Session(lambda: None, link=Link(lambda: None, root=root, exchange=no_exchange),
                      communications=Providers(aoc='pac'), record_root=root, presentation=presentation)
    session.va.receive(*parse_hello(origin, 'PAC9901', {
        'airline': 'Pagani Air Cargo', 'pilot': {'id': 'PAC9901'}, 'notams': ['Test ramp open'],
        'booking': {'requested_at': 1720000000.5, 'aircraft': 'B763F', 'airframe': 'NTEST',
                    'flight_number': 'PAC42', 'mission': {'origin': {'icao': 'KJFK'}, 'destination': {'icao': 'KORD'}},
                    'dispatch': {'release_no': 'PAC-1234', 'cargo': 'Synthetic freight'},
                    'ofp': {'callsign': 'PGI42', 'origin': {'icao': 'KJFK'}, 'destination': {'icao': 'KORD'},
                            'route': 'DCT SIMFIX'},
                    'uplinks': [{'id': 'fixture-001', 'at': 1720000000.5, 'kind': 'loadsheet', 'from': 'PACLD',
                                 'title': 'LOADSHEET ED 1', 'text': 'PAYLOAD 20000 LB'}]},
    }))
    pages = []
    try:
        session.select(2)
        cdu = session.cdu
        cdu.go('INIT')
        session.key(10)
        pages.append(capture(session, 'ACARS', 'INIT', 'PAC booking review'))
        session.key(29)
        pages.append(capture(session, 'ACARS', 'INIT', 'PAC dispatch details'))
        session.key(28)
        session.render()
        session.key(11)
        pages.append(capture(session, 'ACARS', 'INIT', 'PAC booking confirmation'))
        session.key(11)
        cdu.go('INBOX')
        pages.append(capture(session, 'ACARS', 'INBOX', 'PAC printer uplinks'))
        session.key(7)
        pages.append(capture(session, 'ACARS', 'DETAIL', 'PAC native loadsheet'))
        cdu.go('FLIGHT LOG')
        for offset, name in enumerate(('OUT', 'OFF', 'ON', 'IN')):
            stamp = 43000 + 600 * offset
            session.lifecycle.capture(name, Event(stamp, stamp, 'AUTO', 'OFFLINE FIXTURE'))
        session.lifecycle.finish()
        pages.append(capture(session, 'ACARS', 'FLIGHT LOG', 'PAC local log complete'))
    finally:
        asyncio.run(session.close())
    return pages


def build_pages(presentation=PEGASUS):
    pages = []
    with (tempfile.TemporaryDirectory() as folder,
          patch('opencmu.core.cdu.datetime', FixedClock),
          patch('opencmu.services.atc_log.datetime', FixedClock),
          patch('opencmu.services.hoppie.datetime', FixedClock)):
        root = Path(folder)
        (root/'config.json').write_text(json.dumps({'airline': {'preset': 'pagani-air-cargo', 'dispatch': 'SIMDISP'},
                                                 'cdu': {'profile': presentation.identifier}}))
        link = Link(lambda: None, root=root, exchange=no_exchange)
        fixture_weather = FixtureWeather(clock=lambda: FIXED_UTC)
        session = Session(lambda: None, link=link, structured_requests=True, weather_fixture=fixture_weather,
                          presentation=presentation)
        c = session.cdu
        session.menu()
        pages.append(capture(session, 'CONFIG', 'SYSTEM MENU'))
        session.key(10)
        pages.append(capture(session, 'CONFIG', 'SYSTEM CONFIG'))
        for code, (_, target) in INDEX.items():
            session.key(code)
            assert c.screen == target
            pages.append(capture(session, 'CONFIG', target))
            if target == COMMS_CONFIG:
                session.key(1)
                session.key(7)
                pages.append(capture(session, 'CONFIG', target, 'staged providers'))
            if target == 'CONFIG DIAGNOSTICS':
                session.key(10)
                pages.append(capture(session, 'CONFIG', ATIS_RESULTS, 'no ATIS lookup'))
                session.key(6)
                session.key(1)
                pages.append(capture(session, 'CONFIG', target, 'diagnostic mode on'))
                session.key(11)
                for name in ('transport', 'protocol', 'hardware', 'journal not enabled'):
                    pages.append(capture(session, 'CONFIG', DETAILS, name))
                    session.key(29)
                link.journal = CommsJournal(root)
                link.journal.status = 'FILE LIMIT'
                pages.append(capture(session, 'CONFIG', DETAILS, 'journal capacity reached'))
                link.journal = None
                session.key(6)
                session.key(8)
                pages.append(capture(session, 'CONFIG', TELEMETRY, 'telemetry disabled'))
                fixture = FixtureTelemetry()
                c.telemetry = fixture
                for state in ('Cruise', 'Paused', 'Replay', 'Stale', 'Partial availability',
                              'Missing datarefs', 'Invalid values', 'Disconnected'):
                    fixture.choose(state)
                    c.page = 0
                    for title in TELEMETRY_TITLES:
                        pages.append(capture(session, 'CONFIG', TELEMETRY, f'{state.lower()} / {title.lower()}'))
                        session.key(29)
                fixture.choose('Approach')
                fixture.supported.update(('raw_vertical_speed_fpm', 'normal_g', 'agl_ft'))
                fixture.values.update(raw_vertical_speed_fpm=-560, normal_g=1.04, agl_ft=300)
                fixture._publish(fixture.store.clock())
                c.telemetry = SimpleNamespace(snapshot=fixture.snapshot, landing_status=lambda: ('ARMED', 34))
                c.page = 3
                pages.append(capture(session, 'CONFIG', TELEMETRY, 'landing capture armed'))
                c.telemetry = NullTelemetry()
                session.key(6)
                session.key(1)
            if target == 'CONFIG FLIGHT':
                session.key(1)
                pages.append(capture(session, 'CONFIG', SIMBRIEF_CONFIG, 'no account configured'))
                c.scratch = '123456'
                session.key(2)
                session.key(11)
                pages.append(capture(session, 'CONFIG', SIMBRIEF_CONFIG, 'verify staged account'))
                session.key(6)
                session.key(11)
                pages.append(capture(session, 'CONFIG', OOOI_CONFIG, 'default requirements'))
                policy = Policy('SIMDISP', ('OFF', 'IN'), 'lines')
                c.progress = Progress(link, session.lifecycle, None, policy, policy.recipient)
                pages.append(capture(session, 'CONFIG', OOOI_CONFIG, 'dispatch reporting authorized'))
                c.progress = None
                session.key(6)
                session.key(10)
                pages.append(capture(session, 'CONFIG', 'CONFIG WEATHER'))
                session.key(1)
                session.key(11)
                pages.append(capture(session, 'CONFIG', 'CONFIG WX SAVE', 'staged'))
                session.key(12)
            if target == 'CONFIG AIRLINE':
                for key, child in ((1, 'CONFIG FIELDS'), (2, 'CONFIG REQUEST'), (3, 'CONFIG TEMPLATES')):
                    session.key(key)
                    assert c.screen == child
                    controls = (tuple(f'{key if key <= 6 else key-6}{"L" if key <= 6 else "R"} {label}'
                                      for key, (label, _) in EDIT.items()) if child == 'CONFIG FIELDS' else
                                ('1L–4L request parts',) if child == 'CONFIG REQUEST' else ())
                    pages.append(capture(session, 'CONFIG', child, controls=controls))
                    if child == 'CONFIG TEMPLATES':
                        session.key(1)
                        pages.append(capture(session, 'CONFIG', 'CONFIG TEMPLATE', controls=('1L–5L template lines',)))
                        session.key(6)
                    session.key(6)
            if target == 'CONFIG PROFILES':
                session.key(1)
                session.key(11)
                for index in range(len(c.config.review_pages())):
                    if index:
                        session.key(29)
                    pages.append(capture(session, 'CONFIG', 'CONFIG SAVE', f'change review {index+1}'))
                session.key(6)
                session.key(12)
            else:
                session.key(6)
            assert c.screen == 'SYSTEM CONFIG'
        session.select(2)
        c.fields.update(flight='PAC42', origin='KJFK', destination='KORD', alternate='KMDW')
        c.flight_pages.adopted = c.flight_pages.review = normalize_ofp({
            'atc': {'callsign': 'PAC42'}, 'origin': {'icao_code': 'KJFK'},
            'destination': {'icao_code': 'KORD'}, 'alternate': {'icao_code': 'KMDW'},
            'aircraft': {'icaocode': 'B763'}, 'params': {'units': 'kgs'},
            'weights': {'payload': '18144', 'est_zfw': '91000'},
            'fuel': {'plan_ramp': '19000', 'enroute_burn': '12700'},
        })
        c.flight_pages.simbrief.plan = c.flight_pages.review
        link.active, link.status = 'PAC42', 'DEMO ONLINE'
        loadsheet = link.loadsheet
        loadsheet.identity = ('PAC42', 'demo')
        loadsheet.status = 'REQUESTED'
        c.screen = 'LOADSHEET'
        pages.append(capture(session, 'ACARS', c.screen, 'pending'))
        link.receive([('PACLD', 'telex', SHEET), ('SIMDISP', 'telex', '\n'.join([BODY] * 5))])
        link.record('TX', 'SIMDISP', 'TELEX', BODY)
        edition = loadsheet.latest_reply_edition
        c.pac_pages.entry = edition
        c.loadsheet_review = loadsheet.latest_received
        c.editor_parent = 'TELEX'
        c.recipients['TELEX'] = 'SIMTEST'
        c.drafts['TELEX'][0] = 'SIMULATION TEST DRAFT'
        c.edit_lines[:2] = ['OFFLINE DRAFT LINE ONE', 'OFFLINE DRAFT LINE TWO']
        for address in ('SIMOPS', 'SIMMX', 'SIMDISP', 'SIM101', 'SIMTEST'):
            link.recent_recipients.accepted(address)
        for name in sorted(ACARS_SCREENS):
            c.screen, c.page, c.detail = name, 0, 0
            if name == 'DETAIL':
                c.open_message(link.history[-2])
            if name == 'TELEX REPLACE':
                c.selected = link.history[-2]
            visit = capture(session, 'ACARS', name, 'populated')
            pages.append(visit)
            page_match = re.search(r'1/(\d+)\s*$', text_rows(visit.cells)[0])
            if page_match and int(page_match[1]) > 1:
                if name in ('DETAIL', 'HOME'):
                    for _ in range(int(page_match[1])-1):
                        session.key(29)
                else:
                    c.page = int(page_match[1])-1
                pages.append(capture(session, 'ACARS', name, 'last page'))
            if name == 'DETAIL':
                c.back()
        if len(presentation.aoc.home_pages) > 1:
            c.screen, c.page = 'HOME', 0
            saved_state = link.active, link.status
            link.active, link.status = '', 'STANDBY'
            pages.append(capture(session, 'ACARS', 'HOME', 'standby / landing page'))
            session.key(29)
            pages.append(capture(session, 'ACARS', 'HOME', 'standby / requests page'))
            link.active, link.status = saved_state
        c.screen, c.stack = 'INBOX', []
        c.open_message(link.history[-2])
        session.key(12)
        pages.append(capture(session, 'ACARS', 'TELEX REPLACE', 'unsent draft protected'))
        session.key(11)
        pages.append(capture(session, 'ACARS', 'TELEX', 'reply to company'))
        link.busy = True
        pages.append(capture(session, 'ACARS', 'TELEX', 'transmission pending'))
        link.busy = False
        session.key(6)
        c.open_message(link.history[-3])
        pages.append(capture(session, 'ACARS', 'DETAIL', 'loadsheet without reply'))
        session.key(6)
        c.screen, c.stack = 'TELEX', []
        c.recipients['TELEX'] = 'OTHER'
        pages.append(capture(session, 'ACARS', 'TELEX', 'manual address outside recents'))
        session.key(7)
        pages.append(capture(session, 'ACARS', 'TELEX', 'most recent selected'))
        c.screen, c.page = 'OFP REVIEW', 0
        c.flight_pages.review = normalize_ofp({
            'atc': {'callsign': 'PAC77'}, 'aircraft': {'icaocode': 'B763'},
            'origin': {'icao_code': 'KJFK'}, 'destination': {'icao_code': 'KORD'},
            'general': {'route': 'DCT SIMFIX'}, 'times': {'est_time_enroute': 20599},
        })
        pages.append(capture(session, 'ACARS', 'OFP REVIEW', 'different source flight ID'))
        session.key(11)
        pages.append(capture(session, 'ACARS', 'OFP REVIEW', 'confirm retaining ACARS callsign'))
        session.key(29)
        pages.append(capture(session, 'ACARS', 'OFP REVIEW', 'elapsed ETE'))
        c.screen, c.page = 'FLIGHT LOG', 0
        leg = session.lifecycle
        leg.start('PAC42', 'KJFK', 'KORD')
        for name, utc, kg in (('OUT', 42719, 19000), ('OFF', 43215, 18500),
                              ('ON', 48633, 8700), ('IN', 49052, 8450)):
            landing = {'descent_fpm': -290, 'observed_peak_g': 1.2} if name == 'ON' else None
            leg.capture(name, Event(utc, utc + 5, 'AUTO', 'OFFLINE FIXTURE', kg, landing=landing))
            if name in ('OFF', 'ON'):
                pages.append(capture(session, 'ACARS', 'FLIGHT LOG',
                                     'airborne' if name == 'OFF' else 'taxi in'))
        leg.finish()
        policy = Policy('SIMDISP', ('OFF', 'IN'), 'lines')
        c.flight_log.progress = Progress(link, leg, None, policy, policy.recipient)
        leg.record.reports.update(OFF='RELAYED', IN='UNCERTAIN')
        for page, state in enumerate(('completed leg', 'event review', 'flight totals', 'progress outcomes')):
            c.page = page
            pages.append(capture(session, 'ACARS', 'FLIGHT LOG', state, controls=('PREV / NEXT PAGE',)))
        leg.record.reports['IN'] = 'PENDING'
        leg.record.report_recipient = 'SIMDISP'
        pages.append(capture(session, 'ACARS', 'FLIGHT LOG', 'pending report disposition'))
        c.page = 0
        c.flight_log.store = SimpleNamespace(status='SAVE FAILED')
        pages.append(capture(session, 'ACARS', 'FLIGHT LOG', 'storage failed with pending report'))
        c.flight_log.store = None
        leg.record.ofp_flight = 'PAC77'
        leg.record.reports['IN'] = 'INHIBITED'
        c.page = 3
        pages.append(capture(session, 'ACARS', 'FLIGHT LOG', 'report inhibited for OFP mismatch'))
        c.flight_log.progress = None
        c.go('ATIS')
        c.fields['atis'] = 'EGLL'
        session.key(2)
        weather = link.weather
        weather.begin(Request('EGLL', 'AUTO', 'ARRIVAL'), (link.connection_epoch, link.active, link.mode))
        for status in ('ATIS PENDING', 'NO USABLE ATIS'):
            weather.outcome = Outcome(status)
            pages.append(capture(session, 'ACARS', 'ATIS', status.lower()))
        no_data = Outcome('NO USABLE ATIS', attempts=(('VATSIM', 'NO DATA'),
                                                     ('ATIS.INFO', 'ACCESS UNVERIFIED'),
                                                     ('ATIS.GURU', 'PROVIDER DISABLED')))
        selector_attempts = (('EGLL', 'NO DATA'), ('EGLL_A', 'TIMEOUT'))
        no_data = Outcome(no_data.status, attempts=no_data.attempts, selector_attempts=selector_attempts)
        weather.outcome = Outcome('SELECT VATSIM STATION',
                                  stations=(Station('EGLL_A'), Station('EGLL_ATIS')))
        session.key(10)
        pages.append(capture(session, 'ACARS', 'ATIS STATIONS', 'station choice'))
        session.key(6)
        fixture_weather.scenario = 'international'
        result = asyncio.run(weather.lookup(weather.last_request))
        weather.outcome = result
        pages.append(capture(session, 'ACARS', 'ATIS', 'atis received'))
        report = result.reports[0]
        link.record('RX', report.provider, 'INFO', report.text, weather=report.metadata())
        c.open_message(link.history[-1])
        pages.append(capture(session, 'ACARS', 'DETAIL', 'international ATIS'))
        for product, body in (('METAR', 'EGLL 071800Z 24008KT 9999 SCT025\nQ1015 RMK SIMULATION'),
                              ('TAF', 'TAF EGLL 071720Z 0718/0824 23008KT 9999 SCT025')):
            link.record('RX', 'SERVER', 'INFO', body, weather={'product': product, 'airport': 'EGLL'})
            c.open_message(link.history[-1])
            pages.append(capture(session, 'ACARS', 'DETAIL', product.lower() + ' bulletin'))
        session.config()
        session.key(5)
        session.key(10)
        weather.outcome = no_data
        pages.append(capture(session, 'CONFIG', ATIS_RESULTS, 'provider outcomes'))
        session.key(29)
        pages.append(capture(session, 'CONFIG', ATIS_RESULTS, 'selector outcomes'))
        session.select(2)
        weather.reset()
        weather.cache.clear()
        edition.reviewed = True
        loadsheet.accept_edition(edition, c.fields, c.flight_pages.adopted)
        c.screen, c.page = 'LOADSHEET', 0
        pages.append(capture(session, 'ACARS', c.screen, 'accepted'))
        link.clear_connection()
        c.screen = 'STATUS'
        pages.append(capture(session, 'ACARS', c.screen, 'empty link'))
        c.flight_pages.invalidate()
        c.screen = 'FUEL DATA'
        pages.append(capture(session, 'ACARS', c.screen, 'stale OFP'))
        c.screen = 'TELEX'
        c.notice = 'ENTER RECIPIENT'
        link.recent_recipients.entries = ()
        c.recipients['TELEX'] = ''
        pages.append(capture(session, 'ACARS', c.screen, 'missing address'))
        c.notice = ''

        local = VirtualATC(structured_requests=True)
        lab = ProtocolLabATC(structured_requests=True)
        link.mode, link.active, link.status = 'live', 'PAC42', 'LINK READY'
        trial = LiveATC(link, validation_peers=['OCMUT1'])
        session.select(1)
        atc = c.atc
        local.connect('DEMO', 'PAC42')
        uplink = local.record('RX', BODY, response_required=True)
        lab.connect('DEMO', 'PAC42')
        lab.accept(True)
        trial.station = trial.peer = 'OCMUT1'
        trial.flight = link.active
        trial.logon_id = trial.session_id = 1
        trial.state, trial.active = 'LOGON ACCEPTED', True
        trial.receive('PAC42', 'OCMUT1', '/data2/20/1/AN/' + BODY)
        for name in sorted(ATC_SCREENS - {'CANCEL TRANSFER'}):
            atc.service = trial if name in ('VERIFY LOGON', 'SESSION RESET', 'PEER CLOSE VERIFY') else lab if name == 'LAB RESET' else local
            atc.go(name)
            atc.station = 'DEMO'
            atc.selected = uplink
            atc.response = 'WILCO'
            atc.logon_confirmation = ('OCMUT1', 'PAC42', trial.connection_generation)
            atc.recovery_context = trial.recovery_context
            if name == 'LOG':
                atc.log_scope = 'CURRENT'
            if name == 'VERIFY REQUEST':
                atc.request_draft = local.prepare_request('ALTITUDE', 'FL320')
                atc.request_session = local.session_id
            if name == 'REQUEST ENTRY':
                for kind, entry in (('ALTITUDE', 'FL320'), ('SPEED', '250'), ('ROUTE', 'DCT ABC'), ('VOICE', '')):
                    atc.request_kind, atc.request_entry, atc.request_session = kind, entry, local.session_id
                    pages.append(capture(session, 'ATC', name, 'populated', variant=kind))
                continue
            pages.append(capture(session, 'ATC', name))
        atc.service = local
        # The OOOI pages above captured a finished leg. Start a distinct exercise.
        leg.start('PAC42', 'KORD', 'KJFK')
        atc.clear_request()
        for label, keys, value, field in (
                ('climb with weather', (1, 2, 10), '380', 1),
                ('descent', (1, 3), 'FL260', 1),
                ('cruise climb', (1, 7), '410', 1),
                ('heading', (4,), '90', 7),
                ('lateral offset', (3,), 'L20', 1),
                ('weather deviation', (3, 10), 'R15', 1)):
            atc.go('REQUEST')
            for key in keys:
                session.key(key)
            pages.append(capture(session, 'ATC', atc.screen, 'offline empty ' + label))
            c.scratch = value
            session.key(field)
            pages.append(capture(session, 'ATC', atc.screen, 'offline ' + label))
            session.key(12)
            pages.append(capture(session, 'ATC', atc.screen, 'offline ' + label))
            session.key(6)
        atc.go('INDEX')
        session.key(8)
        pages.append(capture(session, 'ATC', 'EXPECT', 'empty'))
        for key, value, label in ((1, '380', 'cruise climb'), (4, '.80', 'speed'),
                                  (8, '', 'higher'), (9, '', 'lower'), (10, '', 'back on route')):
            c.scratch = value
            session.key(key)
            pages.append(capture(session, 'ATC', atc.screen, label))
            session.key(12)
            pages.append(capture(session, 'ATC', atc.screen, 'expect ' + label))
            session.key(6)
        session.key(6)
        session.key(10)
        pages.append(capture(session, 'ATC', atc.screen, 'empty'))
        session.key(6)
        for key in (4, 5):
            session.key(3)
            session.key(key)
        session.key(10)
        for index, entry in ((1, '350'), (2, '.80')):
            pages.append(capture(session, 'ATC', atc.screen, 'pending before ' + entry))
            session.key(index)
            pages.append(capture(session, 'ATC', atc.screen, 'manual before ' + entry))
            c.scratch = entry
            session.key(1)
            session.key(12)
            pages.append(capture(session, 'ATC', atc.screen, 'manual report ' + entry))
            session.key(6)
        atc.clear_request()
        atc.go('INDEX')
        for message in local.unread:
            local.mark_read(message)
        pages.append(capture(session, 'ATC', 'INDEX', 'read with two reports due'))
        original = c.telemetry
        clock = [100]
        c.telemetry = FixtureTelemetry(clock=lambda: clock[0])
        c.telemetry.choose('Cruise')
        local.periodic.clock = lambda: clock[0]
        session.key(7)
        pages.append(capture(session, 'ATC', atc.screen, 'fresh cruise defaults'))
        for key, text in ((1, 'FIX01'), (7, '2359'), (2, '340'), (8, '.78'),
                          (3, 'FIX02'), (9, '0010'), (4, 'FIX03'), (10, '0300')):
            c.scratch = text
            session.key(key)
        pages.append(capture(session, 'ATC', atc.screen, 'manual crossing and estimates'))
        session.key(12)
        pages.append(capture(session, 'ATC', atc.screen, 'local review'))
        clock[0] += 45
        pages.append(capture(session, 'ATC', atc.screen, 'frozen midway through review'))
        clock[0] += 45
        pages.append(capture(session, 'ATC', atc.screen, 'expired review'))
        session.key(6)
        for key, text in ((1, '4730N110W'), (3, 'N5259.9W12059.9'), (4, '46N120W')):
            c.scratch = text
            session.key(key)
        pages.append(capture(session, 'ATC', atc.screen, 'geographic entry and unavailable historical fuel'))
        session.key(12)
        pages.append(capture(session, 'ATC', atc.screen, 'geographic review'))
        session.key(6)
        session.key(6)
        session.key(5)
        pages.append(capture(session, 'ATC', atc.screen, 'local status access'))
        for key, label in ((10, 'no contract'), (7, 'pending synthetic offer'), (11, 'accepted locally')):
            session.key(key)
            pages.append(capture(session, 'ATC', atc.screen, label))
        clock[0] += 10
        session.update_oceanic()
        pages.append(capture(session, 'ATC', atc.screen, 'first periodic sample'))
        c.telemetry.values['paused'] = True
        clock[0] += 1
        session.update_oceanic()
        pages.append(capture(session, 'ATC', atc.screen, 'paused and suspended'))
        session.key(5)
        session.key(6)
        session.key(6)
        c.telemetry.choose('Stale')
        session.key(7)
        pages.append(capture(session, 'ATC', atc.screen, 'stale data'))
        session.key(6)
        c.telemetry = original
        mock = MockNetworkATC(structured_requests=True)
        mock.connect('DEMO', 'PAC42')
        for name, service in (('mock', mock), ('protocol lab', lab)):
            atc.service = service
            atc.go('INDEX')
            pages.append(capture(session, 'ATC', 'INDEX', name))
            session.key(2)
            pages.append(capture(session, 'ATC', 'REQUEST', name))
            session.key(1)
            c.scratch = 'FL310'
            session.key(1)
            pages.append(capture(session, 'ATC', atc.screen, name))
            session.key(11)
            pages.append(capture(session, 'ATC', atc.screen, name + ' local record'))
            session.key(6)
        atc.service = local
        atc.log_scope = 'ARCHIVE'
        atc.go('LOG')
        pages.append(capture(session, 'ATC', 'LOG', 'empty archive'))
        atc.service = trial
        atc.station = 'OCMUT1'
        for state in ('LOGON SENDING', 'LOGON RELAYED', 'LOGON ACCEPTED', 'LOGON REJECTED',
                      'UNAVAILABLE', 'RECOVERY REQUIRED', 'UNCERTAIN'):
            trial.state = 'LOGON ACCEPTED' if state == 'UNAVAILABLE' else state
            trial.service_availability = {'UNAVAILABLE': 'UNAVAILABLE',
                                          'LOGON ACCEPTED': 'AVAILABLE'}.get(state, 'UNKNOWN')
            atc.go('LOGON')
            pages.append(capture(session, 'ATC', 'LOGON', state))
        trial.state, trial.service_availability = 'LOGON ACCEPTED', 'AVAILABLE'
        atc.open(trial.messages[-1])
        pages.append(capture(session, 'ATC', 'UPLINK', 'validation'))
        c.atc.key(c, 11)
        pages.append(capture(session, 'ATC', 'VERIFY RESPONSE', 'validation'))
        live = LiveATC.from_config(link, {'profile': 'live-sim'})
        atc.service, atc.station = live, 'SIMA'
        live.peer = live.station = atc.station
        live.flight = c.fields['flight'] = link.active
        live.logon_id = live.session_id = 1
        live.state, live.active = 'LOGON ACCEPTED', True
        atc.go('LOGON')
        pages.append(capture(session, 'ATC', 'LOGON', 'healthy live session'))
        live.receive('PAC42', 'SIMA', '/data2/21//WU/' + BODY)
        atc.go('LOGON')
        pages.append(capture(session, 'ATC', 'LOGON', 'live simulation with unread uplink'))
        atc.open(live.messages[-1])
        pages.append(capture(session, 'ATC', 'UPLINK', 'live simulation'))
        session.key(11)
        pages.append(capture(session, 'ATC', 'VERIFY RESPONSE', 'live simulation'))
        atc.go('INDEX')
        pages.append(capture(session, 'ATC', 'INDEX', 'live categories and INOP functions'))
        atc.go('REQUEST')
        pages.append(capture(session, 'ATC', 'REQUEST', 'live simulation'))
        for key, kind, entry in ((1, 'ALTITUDE', '41000'), (2, 'SPEED', '.80'), (4, 'ROUTE', 'ARTIP')):
            session.key(key)
            c.scratch = entry
            session.key(1)
            pages.append(capture(session, 'ATC', 'REQUEST ENTRY', 'live simulation', variant=kind))
            session.key(11)
            pages.append(capture(session, 'ATC', 'VERIFY REQUEST', 'live simulation ' + kind.lower()))
            session.key(6)
        atc.go('REQUEST')
        session.key(3)
        pages.append(capture(session, 'ATC', 'OFFSET REQUEST', 'offset inoperative'))
        session.key(6)
        live.receive('PAC42', 'SIMA', '/data2/22//NE/HANDOVER @ENO6@')
        atc.go('LOGON')
        pages.append(capture(session, 'ATC', 'LOGON', 'transfer pending with source dialogue'))
        session.key(7)
        pages.append(capture(session, 'ATC', 'CANCEL TRANSFER', 'source authority retained'))
        session.key(6)

        live.dialogues[21].status = 'RELAYED'
        for expected in ('LOGOFF', 'REQUEST LOGON'):
            live.advance_handoff()
            action, (_, wire, done, _) = link.actions.get_nowait()
            assert action == 'cpdlc' and wire.endswith('/' + expected)
            done(True)  # A synthetic relay result. Nothing reaches the exchange.
            link.busy = False
        pages.append(capture(session, 'ATC', 'LOGON', 'transfer awaiting next facility'))
        live.receive('PAC42', 'ENO6', f'/data2/23/{live.logon_id}/NE/LOGON ACCEPTED')
        pages.append(capture(session, 'ATC', 'LOGON', 'transfer complete'))
        logon = LiveATC.from_config(link, {'profile': 'live-sim'})
        atc.service = logon
        atc.station = logon.station = logon.peer = 'SIMA'
        logon.flight = link.active
        logon.logon_id, logon.session_id = 3, 1
        logon.state = 'LOGON RELAYED'
        logon.receive('PAC42', 'SIMA', '/data2/7/3/NE/FLIGHT PLAN CHECK PENDING')
        atc.go('LOGON')
        pages.append(capture(session, 'ATC', 'LOGON', 'correlated informational logon reply'))
        logon.receive('PAC42', 'SIMA', '/data2/8/3/NE/FLIGHT PLAN NOT HELD')
        pages.append(capture(session, 'ATC', 'LOGON', 'flight plan not held'))
        session.key(12)
        pages.append(capture(session, 'ATC', 'LOG', 'logon denial unread'))
        session.key(7)
        pages.append(capture(session, 'ATC', 'UPLINK', 'logon denial review'))
        kusa = LiveATC.from_config(link, {'profile': 'live-sim'})
        atc.service, atc.station = kusa, 'KUSA'
        kusa.peer = kusa.station = atc.station
        kusa.flight = link.active
        kusa.logon_id = kusa.session_id = 2
        kusa.state = 'LOGON RELAYED'
        for min_id, reference, body, state in (
            (31, '2', 'LOGON ACCEPTED', 'live simulation KUSA hub logon'),
            (32, '', 'CPDLC NOT IN USE UNTIL FURTHER NOTIFICATION', 'live simulation KUSA unavailable'),
            (33, '', 'ATC COMMS ESTABLISHED. CPDLC SERVICES AVAILABLE.', 'live simulation KUSA available'),
        ):
            kusa.receive('PAC42', 'KUSA', f'/data2/{min_id}/{reference}/NE/{body}')
            atc.go('LOGON')
            pages.append(capture(session, 'ATC', 'LOGON', state))
        session.select(2)
        c.go('STATUS')
        pages.append(capture(session, 'ACARS', 'STATUS', 'operational link'))
        session.config()
        session.key(5)
        pages.append(capture(session, 'CONFIG', 'CONFIG DIAGNOSTICS', 'live reconciliation available'))
        session.key(9)
        pages.append(capture(session, 'CONFIG', RECOVERY, 'operator-initiated recovery'))
        session.key(6)
        session.key(6)
        session.key(8)
        pages.append(capture(session, 'CONFIG', 'CONFIG ATC', 'live simulation KUSA'))
        session.menu()
        (root/'config.json').write_text('{invalid JSON')
        session.key(10)
        session.key(7)
        pages.append(capture(session, 'CONFIG', 'CONFIG AIRLINE', 'invalid settings'))
        pages.extend(pac_pages(root / 'pac', presentation))
    return pages


def html_atlas(pages):
    cards = []
    for index, page in enumerate(pages, 1):
        cells = ''.join(f'<span class="{escape(cell[1])} {"small" if cell[2] else ""}">{escape(cell[0])}</span>'
                        if cell else '<span> </span>' for cell in page.cells)
        meta = f'{page.reference} Fig. {page.figure} · ' if page.figure else ''
        controls = ' · '.join(page.controls) or 'No action shown in this state'
        rows = text_rows(page.cells)
        heading = rows[0].strip()
        status = ('Unavailable' if any('NOT IMPLEMENTED' in line for line in rows)
                  else 'Experimental' if page.system == 'ATC' and (page.state.startswith('live simulation') or page.state in {
                      'validation', 'LOGON SENDING', 'LOGON RELAYED', 'LOGON ACCEPTED', 'LOGON REJECTED',
                      'UNAVAILABLE', 'RECOVERY REQUIRED', 'UNCERTAIN'}) else 'Implemented')
        slug = re.sub(r'[^a-z0-9]+', '-', page.screen.lower()).strip('-')
        frame_id = f'{page.system.lower()}-{slug}-{index}'
        cards.append(
            f'<article id="{frame_id}" data-category="{escape(page.system)}" '
            f'data-page="{escape(page.screen)}" data-heading="{escape(heading)}" data-state="{escape(page.state or "default")}" '
            f'data-profile="{escape(page.profile)}">'
            f'<h2>{escape(page.system)} · {escape(page.screen)} '
            f'<a class="permalink" href="#{frame_id}" aria-label="Link to this frame">#</a></h2>'
            f'<p>{escape(page.profile)} · {escape(page.definition)} · {escape(page.state or "default")} · <strong>{status}</strong></p>'
            f'<div class="cdu">{cells}</div><p>{escape(controls)}</p><p>{escape(meta + page.notes)}</p></article>')
    states = sorted({page.state or 'default' for page in pages})
    categories = sorted({page.system for page in pages})
    profiles = sorted({page.profile for page in pages})

    def select(name, values):
        options = ''.join(f'<option>{escape(value)}</option>' for value in values)
        return f'<label>{name} <select id="{name.lower()}"><option value="">All</option>{options}</select></label>'

    filters = ('<label>Search pages <input id="search" type="search" placeholder="Page name"></label>'
               + select('Category', categories) + select('State', states) + select('Profile', profiles))
    script = """
<script>
const cards = [...document.querySelectorAll('article')];
const search = document.getElementById('search');
const category = document.getElementById('category');
const state = document.getElementById('state');
const profile = document.getElementById('profile');
const count = document.getElementById('count');
function filter() {
    const query = search.value.trim().toLowerCase();
    let shown = 0;
    for (const card of cards) {
        card.hidden = (category.value && card.dataset.category !== category.value) ||
                       (profile.value && card.dataset.profile !== profile.value) ||
                       (state.value && card.dataset.state !== state.value) ||
                       ![card.dataset.page, card.dataset.heading].some(value => value.toLowerCase().includes(query));
        if (!card.hidden) shown++;
    }
    count.textContent = shown + ' / ' + cards.length + ' frames';
}
for (const field of [search, category, state, profile]) field.addEventListener('input', filter);
filter();
</script>
"""
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>OpenCMU {escape(__version__)} CDU Page Atlas</title><style>'
            'body{background:#141917;color:#e5ede8;font:16px system-ui;margin:2rem}main{display:grid;'
            'grid-template-columns:repeat(auto-fill,minmax(min(100%,22rem),1fr));gap:1rem}'
            'article{background:#202924;padding:1rem;border:1px solid #415148;border-radius:8px}'
            'article:target{outline:2px solid #a4e3ab}a{color:#a4e3ab}'
            '.filters{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;margin:0 0 1rem}'
            'input,select{font:inherit;color:inherit;background:#202924;border:1px solid #839487;padding:.4rem}'
            'h2{font-size:1rem;margin:0}p{font-size:.85rem;color:#bac8c0}.cdu{display:grid;'
            'grid-template-columns:repeat(24,1ch);grid-template-rows:repeat(14,1.25em);'
            'font:clamp(.68rem,2.8vw,.95rem) monospace;white-space:pre;background:#070b08;'
            'padding:.8rem;width:max-content;color:#a4e3ab}.small{font-size:.8em}.a{color:#ffbf67}'
            '</style><body><h1>OpenCMU CDU page atlas</h1>'
            '<p>Synthetic offline states using the shared 24 × 14 logical renderer.</p>'
            '<div class="filters">' + filters + '<span id="count" aria-live="polite"></span></div>'
            '<main>' + ''.join(cards) + '</main>' + script + '</body></html>\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', nargs='?', type=Path, default=ROOT/'dist'/'opencmu-page-atlas.html')
    parser.add_argument('--profile', choices=(*PROFILES, 'all'), default='all')
    args = parser.parse_args()
    profiles = PROFILES.values() if args.profile == 'all' else (PROFILES[args.profile],)
    pages = [page for presentation in profiles for page in build_pages(presentation)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html_atlas(pages), encoding='utf-8')
    print(f'{args.output} ({len(pages)} frames)')


if __name__ == '__main__':
    main()
