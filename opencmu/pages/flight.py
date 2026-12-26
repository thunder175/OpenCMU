"""Shared flight initialization, SimBrief review and fuel pages."""
from datetime import datetime, timezone
import os
import textwrap
from .comms_config import COMMS_CONFIG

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
        self.ofp_identity = None
        self.pac_rendered = None

    def invalidate(self):
        if self.adopted is not None:
            self.adopted = None
            self.stale = True

    def source_for(self, callsign, origin, destination):
        if self.ofp_identity:
            owner, source, route = self.ofp_identity
            if callsign == owner or (origin, destination) == route:
                return source
        return ''

    @staticmethod
    def adoption_block(c):
        if c.atc.service.active or getattr(c.atc.service, 'locked', False):
            return 'END ATC SESSION FIRST'
        if c.link.busy:
            return 'LINK BUSY'
        atc_link = getattr(c.atc.service, 'link', c.link)
        if atc_link is not c.link and (atc_link.active or atc_link.busy):
            return 'DISCONNECT ATC LINK'
        return ''

    def adoption_scope(self, c):
        return ('OFP REVIEW', self.review, c.link.active, getattr(c.link, 'connection_epoch', None))

    def initialize_leg(self, c, callsign):
        store = c.flight_log.store if c.flight_log else None
        if not store or not store.owner or store.status == 'CHECK FLIGHT RECORD':
            return ''
        record = c.lifecycle.record
        origin, destination = self.review.get('origin'), self.review.get('destination')
        out = self.review.get('out')
        key = ''
        if out.isdecimal() and 946684800 <= int(out) <= 4102444799:
            key = f"{self.review.get('flight')}/{datetime.fromtimestamp(int(out), timezone.utc):%Y%m%d}"
        if record:
            if not record.complete:
                return 'OFP SAVED / LEG KEPT'
            if (key and key == record.ofp_leg or (not key or not record.ofp_leg)
                    and (record.flight, record.origin, record.destination) == (callsign, origin, destination)):
                return 'OFP SAVED / LEG KEPT'
        try:
            if key and store.contains_ofp_leg(key):
                return 'OFP LEG ALREADY ARCHIVED'
            c.lifecycle.start(callsign, origin, destination, ofp_flight=self.review.get('flight'), ofp_leg=key)
        except ValueError as error:
            return str(error)
        return 'OFP ADOPTED / LEG READY'

    def adopt(self, c):
        record = c.lifecycle.record if c.lifecycle else None
        if record and record.va_booking and not record.complete:
            c.notice = 'FINISH CURRENT PAC LEG'
            return
        block = self.adoption_block(c)
        scope = self.adoption_scope(c)
        source = self.review.get('flight')
        callsign = c.link.active or source
        if block:
            c.confirm = None
            c.notice = block
            return
        if c.confirm is not None and c.confirm != scope:
            c.confirm = None
            c.notice = 'ACARS CHANGED - REVIEW'
            return
        if callsign != source and c.confirm is None:
            c.confirm = scope
            c.notice = 'CONFIRM KEEP ' + callsign
            return
        c.set_field('flight', callsign)
        for key in IDENTITY_FIELDS[1:]:
            c.set_field(key, self.review.get(key))
        self.adopted = self.review
        self.ofp_identity = callsign, source, (self.review.get('origin'), self.review.get('destination'))
        self.stale = False
        if c.lifecycle and callsign != source:
            c.lifecycle.note_ofp_mismatch(callsign, source)
        c.go('INIT')
        c.notice = self.initialize_leg(c, callsign) or 'OFP ADOPTED'

    def pac_adopt(self, c, booking):
        store = c.flight_log.store if c.flight_log else None
        record = c.lifecycle.record if c.lifecycle else None
        restoring = record is not None and not record.complete and record.va_booking == booking.identity
        callsign = record.flight if restoring else booking.plan.get('flight') if booking.plan else c.fields['flight']
        block = self.adoption_block(c)
        if not block and (not store or not store.owner or store.status != 'ACTIVE'):
            block = 'FLIGHT LOG UNAVAILABLE'
        if not block and record and not record.complete and not restoring:
            block = 'FINISH CURRENT LEG'
        if not block and c.link.active and c.link.active != callsign:
            block = 'DISCONNECT ACARS FIRST'
        scope = ('PAC BOOKING', booking, callsign, record.identifier if record else None)
        if self.pac_rendered != booking:
            c.confirm = None
            c.notice = 'PAC BOOKING CHANGED'
        elif block:
            c.confirm = None
            c.notice = block
        elif not callsign:
            c.notice = 'SET ATC CALLSIGN IN INIT'
        elif c.confirm != scope:
            c.notice = 'CONFIRM ADOPT PAC'
            c.confirm = scope
        else:
            c.confirm = None
            key = booking.identity.key
            if not restoring:
                try:
                    if (record and record.va_booking and record.va_booking.key == key) or store.contains_va_booking(key):
                        raise ValueError('PAC BOOKING ALREADY USED')
                    c.lifecycle.start(callsign, booking.origin, booking.destination,
                                      ofp_flight=callsign if booking.plan else '', va_booking=booking.identity)
                except ValueError as error:
                    c.notice = str(error)
                    return
            c.set_field('flight', callsign)
            c.set_field('origin', booking.origin)
            c.set_field('destination', booking.destination)
            c.set_field('alternate', booking.plan.get('alternate') if booking.plan else '')
            self.adopted, self.stale = booking.plan, False
            self.ofp_identity = (callsign, callsign, (booking.origin, booking.destination)) if booking.plan else None
            c.page = 0
            c.notice = 'PAC BOOKING RESTORED' if restoring else 'PAC BOOKING ADOPTED'

    def pac_details(self, provider):
        booking = provider.booking
        if not booking:
            return []
        identity = booking.identity
        lines = []
        for label, value in (('RELEASE', identity.release), ('SECTOR', identity.sector_id),
                             ('CARGO', booking.cargo), ('PAYLOAD LB', booking.weight),
                             ('SHIPMENTS', str(len(identity.manifest)) if identity.manifest else ''),
                             ('ROUTE', booking.plan.get('route') if booking.plan else '')):
            if value:
                lines.extend(textwrap.wrap(f'{label} {value}', 24))
        for title in provider.notams:
            lines.extend(textwrap.wrap(f'NOTAM {title}', 24))
        return [lines[i:i+8] for i in range(0, len(lines), 8)]

    def page_key(self, c, delta):
        provider = c.communications.va if c.communications and c.communications.pac_available else None
        last = 1 + len(self.pac_details(provider)) if provider else 0
        c.page = min(last, max(0, c.page + delta))

    def review_pages(self, active=''):
        if not self.review:
            return [[]]
        get = self.review.get
        identity = f"AIRCRAFT {get('aircraft')}" if active and active != get('flight') else f"{get('flight')} {get('aircraft')}"
        lines = [identity[:24], f"{get('origin')}-{get('destination')} ALT {get('alternate', '---')}"]
        lines += textwrap.wrap(get('route', 'ROUTE UNAVAILABLE'), 24)
        lines.extend(f"{name.upper()} {display_time(get(name))}" for name in ('out', 'off', 'on', 'in'))
        lines.append(f"ETE {display_ete(get('ete'))}")
        return [lines[i:i+7] for i in range(0, len(lines), 7)]

    def key(self, c, code):
        screen = c.screen
        if screen == 'INIT':
            provider = c.communications.va if c.communications and c.communications.pac_available else None
            if c.page:
                if c.page == 1 and provider:
                    if code == 5 and provider.busy:
                        provider.disconnect()
                    elif code == 5 and c.communications.pac_settings.get('pilot') and os.environ.get('OPENCMU_PAC_TOKEN'):
                        c.notice = provider.connect(c.communications.pac_settings['pilot'],
                                                    token=os.environ['OPENCMU_PAC_TOKEN'])
                    elif code == 11 and provider.booking:
                        self.pac_adopt(c, provider.booking)
                return
            if code == 10 and provider:
                c.page = 1
                return
            if code == 1: c.field('flight', lambda v: v.isalnum(), 8)
            elif code in (2, 8, 3):
                c.field({2: 'origin', 8: 'destination', 3: 'alternate'}[code], self.valid_airport, 4)
            elif code in (4, 5, 9, 11):
                c.go({4: 'FLT WEATHER', 5: COMMS_CONFIG, 9: 'FUEL DATA', 11: 'SIMBRIEF'}[code])
        elif screen == 'SIMBRIEF':
            if code == 7:
                self.simbrief.start()
            elif code == 11 and self.simbrief.plan:
                self.review = self.simbrief.plan
                c.go('OFP REVIEW')
        elif screen == 'OFP REVIEW' and code == 11 and self.review:
            self.adopt(c)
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
            provider = c.communications.va if c.communications and c.communications.pac_available else None
            if c.page and provider:
                pages = self.pac_details(provider)
                c.page = min(c.page, 1 + len(pages))
                f.heading('ACARS FLT INIT', f'{c.page + 1}/{len(pages) + 2}')
                booking = provider.booking
                self.pac_rendered = booking if c.page == 1 else None
                if c.page > 1:
                    for row, line in enumerate(pages[c.page - 2], 2):
                        f.put(row, line)
                elif booking:
                    f.pair(1, ' PAC FLIGHT', 'ATC CALLSIGN', 1)
                    record = c.lifecycle.record if c.lifecycle else None
                    restoring = record and not record.complete and record.va_booking == booking.identity
                    callsign = record.flight if restoring else booking.plan.get('flight') if booking.plan else c.fields['flight']
                    f.pair(2, booking.flight_number, callsign or '----')
                    f.pair(4, f'{booking.origin}-{booking.destination}', booking.aircraft)
                    f.pair(6, booking.identity.registration, booking.preference.upper())
                    f.put(8, 'BOOKED OFP' if booking.plan else 'NO BOOKED OFP', 1)
                    if restoring:
                        f.pair(10, '', 'RESTORE BOOKING>')
                    elif not record or record.complete:
                        f.pair(10, '', 'ADOPT BOOKING>')
                else:
                    f.center(5, provider.status, 1)
                if c.page == 1:
                    if provider.busy:
                        f.pair(10, '<PAC OFF')
                    elif c.communications.pac_settings.get('pilot') and os.environ.get('OPENCMU_PAC_TOKEN'):
                        f.pair(10, '<PAC CONNECT')
                return
            c.page = 0
            self.pac_rendered = None
            f.heading('ACARS FLT INIT')
            f.put(1, ' FLIGHT', size=1)
            f.put(2, c.fields['flight'] or '[        ]')
            f.pair(3, ' ORIGIN', 'DEST ', 1)
            f.pair(4, c.fields['origin'] or '[    ]', c.fields['destination'] or '[    ]')
            f.put(5, ' ALTERNATE', size=1)
            f.pair(6, c.fields['alternate'] or '[    ]', 'FUEL DATA>')
            f.pair(8, '<FLT WEATHER', 'PAC BOOKING>' if provider else '')
            f.pair(10, '<' + COMMS_CONFIG, 'SIMBRIEF>')
        elif screen == 'SIMBRIEF':
            f.heading('ACARS SIMBRIEF')
            f.center(6, self.simbrief.status, 1)
            if self.simbrief.params: f.pair(2, '', 'FETCH OFP>')
            if self.simbrief.plan: f.pair(10, '', 'OFP REVIEW>')
        elif screen == 'OFP REVIEW':
            active = c.link.active
            source = self.review.get('flight') if self.review else ''
            mismatch = active and source and active != source
            pages = self.review_pages(active)
            c.page = min(c.page, len(pages)-1)
            f.heading('ACARS OFP REVIEW', f'{c.page+1}/{len(pages)}')
            if mismatch:
                f.pair(1, 'ACTIVE ACARS', 'SOURCE OFP', size=1)
                f.pair(2, active, source)
            for row, line in enumerate(pages[c.page], 3 if mismatch else 2):
                f.put(row, line)
            block = self.adoption_block(c)
            if block:
                f.put(10, block, size=1)
            elif source:
                prompt = 'ADOPT OFP>'
                if mismatch:
                    prompt = 'CONFIRM KEEP ACARS>' if c.confirm == self.adoption_scope(c) else 'ADOPT KEEP ACARS>'
                f.pair(10, '', prompt)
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
