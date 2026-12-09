"""Shared flight initialization, SimBrief review and fuel pages."""
from datetime import datetime, timezone
import textwrap

SCREENS = frozenset({'INIT', 'SIMBRIEF', 'OFP REVIEW', 'FUEL DATA', 'FLT WEATHER'})
IDENTITY_FIELDS = ('flight', 'origin', 'destination', 'alternate')


def display_time(value):
    if value and value.isdecimal():
        try:
            return datetime.fromtimestamp(int(value), timezone.utc).strftime('%H:%MZ')
        except (OverflowError, OSError, ValueError):
            pass
    return value or '--'


def display_ete(seconds):
    if not seconds or not seconds.isascii() or not seconds.isdecimal():
        return '--:--'
    hours, minutes = divmod((int(seconds) + 30) // 60, 60)
    return f'{hours:02d}:{minutes:02d}'


class FlightPages:
    def __init__(self, simbrief):
        self.simbrief = simbrief
        self.review = None
        self.adopted = None
        self.stale = False

    def invalidate(self):
        if self.adopted is not None:
            self.adopted = None
            self.stale = True

    def review_pages(self):
        if not self.review:
            return [[]]
        get = self.review.get
        lines = [f"{get('flight')} {get('aircraft')}", f"{get('origin')}-{get('destination')} ALT {get('alternate', '---')}"]
        lines += textwrap.wrap(get('route', 'ROUTE UNAVAILABLE'), 24)
        lines.extend(f"{name.upper()} {display_time(get(name))}" for name in ('out', 'off', 'on', 'in'))
        lines.append(f"ETE {display_ete(get('ete'))}")
        return [lines[i:i+7] for i in range(0, len(lines), 7)]

    def key(self, c, code):
        screen = c.screen
        if screen == 'INIT':
            if code == 1: c.field('flight', lambda v: v.isalnum(), 8)
            elif code in (2, 8, 3):
                c.field({2: 'origin', 8: 'destination', 3: 'alternate'}[code], self.valid_airport, 4)
            elif code in (4, 9, 11):
                c.go({4: 'FLT WEATHER', 9: 'FUEL DATA', 11: 'SIMBRIEF'}[code])
        elif screen == 'SIMBRIEF':
            if code == 7:
                self.simbrief.start()
            elif code == 11 and self.simbrief.plan:
                self.review = self.simbrief.plan
                c.go('OFP REVIEW')
        elif screen == 'OFP REVIEW' and code == 11 and self.review:
            if c.link.busy or (c.link.active and c.link.active != self.review.get('flight')):
                c.notice = 'CHECK ACARS CALLSIGN'
            elif c.atc.service.active or getattr(c.atc.service, 'locked', False):
                c.notice = 'END ATC SESSION FIRST'
            else:
                for key in IDENTITY_FIELDS:
                    c.set_field(key, self.review.get(key))
                self.adopted = self.review
                self.stale = False
                c.go('INIT')
                c.notice = 'OFP ADOPTED'
        elif screen == 'FLT WEATHER':
            airport = {1: 'origin', 2: 'destination', 3: 'alternate'}.get(code)
            if airport and c.fields[airport]:
                c.fields['metar'] = c.fields[airport]
                c.go('METAR')

    @staticmethod
    def valid_airport(value):
        return len(value) == 4 and value.isascii() and value.isalpha()

    def render(self, c, f):
        screen = c.screen
        if screen == 'INIT':
            f.heading('ACARS FLT INIT')
            f.put(1, ' FLIGHT', size=1)
            f.put(2, c.fields['flight'] or '[        ]')
            f.pair(3, ' ORIGIN', 'DEST ', 1)
            f.pair(4, c.fields['origin'] or '[    ]', c.fields['destination'] or '[    ]')
            f.put(5, ' ALTERNATE', size=1)
            f.pair(6, c.fields['alternate'] or '[    ]', 'FUEL DATA>')
            f.pair(8, '<FLT WEATHER')
            f.pair(10, '', 'SIMBRIEF>')
        elif screen == 'SIMBRIEF':
            f.heading('ACARS SIMBRIEF')
            f.center(6, self.simbrief.status, 1)
            if self.simbrief.params: f.pair(2, '', 'FETCH OFP>')
            if self.simbrief.plan: f.pair(10, '', 'OFP REVIEW>')
        elif screen == 'OFP REVIEW':
            pages = self.review_pages()
            c.page = min(c.page, len(pages)-1)
            f.heading('ACARS OFP REVIEW', f'{c.page+1}/{len(pages)}')
            for row, line in enumerate(pages[c.page], 2): f.put(row, line)
            f.pair(10, '', 'ADOPT OFP>')
        elif screen == 'FUEL DATA':
            plan = self.adopted
            f.heading('ACARS FUEL DATA')
            if plan:
                f.pair(1, ' OFP FUEL', plan.get('units', 'UNITS --'), 1)
                for row, names in enumerate((('block_fuel', 'trip_fuel'), ('reserve_fuel', 'alternate_fuel'),
                                            ('payload', 'zfw'), ('tow', 'lw')), 1):
                    labels = {'block_fuel':'BLOCK', 'trip_fuel':'TRIP', 'reserve_fuel':'RESERVE', 'alternate_fuel':'ALTN'}
                    f.pair(row*2, labels.get(names[0], names[0].upper()), labels.get(names[1], names[1].upper()), 1)
                    f.pair(row*2+1, plan.get(names[0], '--'), plan.get(names[1], '--'))
            else:
                f.center(6, 'OFP STALE - READOPT' if self.stale else 'NO ADOPTED OFP', 1)
        else:
            f.heading('ACARS FLT WEATHER')
            for row, key in ((2, 'origin'), (4, 'destination'), (6, 'alternate')):
                if c.fields[key]:
                    f.pair(row, '<'+c.fields[key], key.upper(), 1)
