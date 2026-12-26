"""Operational flight log shared by the hardware CDU and SoftCDU."""
from ..display.units import pounds
from ..services.oooi import EVENTS, Phase, utc_text

FLIGHT_LOG = 'FLIGHT LOG'
TITLES = (FLIGHT_LOG, 'OOOI EVENT TIMES', 'FLIGHT TOTALS', 'PROGRESS REPORTS')


def duration(seconds):
    if seconds is None:
        return '----'
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f'{hours:02d}:{minutes:02d}'


class FlightLog:
    def __init__(self, lifecycle, telemetry, store, progress):
        self.lifecycle, self.telemetry, self.store, self.progress = lifecycle, telemetry, store, progress

    def commands(self, c):
        leg = self.lifecycle.record
        phase = self.lifecycle.phase
        commands = {}
        if c.page == 0:
            if phase == Phase.AT_GATE:
                commands[11] = ('COMPLETE', self.lifecycle.finish)
            elif leg is None or leg.complete:
                identity = tuple(c.fields[key] for key in ('flight', 'origin', 'destination'))
                if all(identity) and (leg is None or not leg.reports_open):
                    source = c.flight_pages.source_for(*identity) if c.flight_pages else ''
                    commands[11] = ('NEW LEG', lambda: self.start(*identity, ofp_flight=source))
            else:
                commands[11] = ('CLOSE LEG', self.lifecycle.close_incomplete)
                snapshot = self.telemetry.snapshot() if self.lifecycle.suspended else None
                if (snapshot and self.lifecycle.valid(snapshot)
                        and (not leg.aircraft or leg.aircraft == snapshot.value('aircraft_id'))):
                    commands[10] = ('RESUME', lambda: self.lifecycle.resume(self.telemetry.snapshot()))
        elif c.page == 1 and leg:
            for index, name in enumerate(EVENTS):
                if name in leg.events or not leg.complete or leg.phase == Phase.COMPLETE:
                    commands[index + 1] = (name, lambda name=name: self.lifecycle.manual(name, c.scratch))
        elif c.page == 3 and leg and self.progress and 'PENDING' in leg.reports.values():
            commands[11] = ('CANCEL PENDING', self.progress.cancel_pending)
        return commands

    def start(self, *identity, ofp_flight=''):
        self.lifecycle.start(*identity, ofp_flight=ofp_flight)
        self.lifecycle.observe(self.telemetry.snapshot(), getattr(self.telemetry, 'landing_window', None))

    def key(self, c, code):
        command = self.commands(c).get(code)
        if code in (28, 29):
            c.page = max(0, min(len(TITLES) - 1, c.page + (1 if code == 29 else -1)))
            c.confirm = None
        elif code == 6:
            c.back()
        elif command:
            label, action = command
            leg = self.lifecycle.record
            if c.page == 1 and not c.scratch:
                c.notice = 'ENTER HHMM[SS]Z'
                c.confirm = None
                return True
            scope = (FLIGHT_LOG, code, label, c.scratch, tuple(c.fields[k] for k in ('flight', 'origin', 'destination')),
                     leg.identifier if leg else None, tuple(leg.events.items()) if leg else (),
                     tuple(leg.reports.items()) if leg else (), self.lifecycle.phase, self.lifecycle.suspended,
                     c.flight_pages.ofp_identity if c.flight_pages else None)
            if c.confirm != scope:
                c.confirm = scope
                c.notice = f'CONFIRM {label}'
            else:
                c.confirm = None
                try:
                    action()
                except ValueError as error:
                    c.notice = str(error)
                else:
                    c.scratch = ''
        else:
            c.confirm = None
            return False
        return True

    def render(self, c, frame):
        leg = self.lifecycle.record
        page = c.page
        storage_issue = self.store.status if self.store and self.store.status != 'ACTIVE' else ''
        frame.heading(TITLES[page], f'{page+1}/{len(TITLES)}')
        if page == 0:
            phase = self.lifecycle.phase
            if leg and leg.complete and leg.archive_status == 'INCOMPLETE':
                phase = Phase.CLOSED
            frame.put(1, phase, size=1)
            if leg:
                frame.pair(2, leg.flight, f'{leg.origin}-{leg.destination}')
                frame.pair(3, 'EVENT UTC', 'FUEL LB', size=1)
                for row, name in enumerate(EVENTS, 4):
                    event = leg.events.get(name)
                    frame.pair(row, f'{name:<3} {utc_text(event.at, precise=True) if event else "----"}',
                               pounds(event.fuel_kg) if event else '----')
                if leg.reports_open and not storage_issue:
                    frame.put(8, 'PROGRESS REPORTS PENDING', size=1)
                if not leg.complete:
                    frame.put(9, self.lifecycle.status, size=1)
                elif leg.va_booking:
                    va = c.communications.va if c.communications else None
                    frame.put(9, va.filing_block if va else 'PAC FILING UNAVAILABLE', size=1)
            else:
                if 11 in self.commands(c):
                    frame.pair(2, c.fields['flight'], f"{c.fields['origin']}-{c.fields['destination']}")
                else:
                    frame.put(4, 'SET ACARS FLT INIT', size=1)
        elif page == 1:
            commands = self.commands(c)
            frame.pair(1, 'EVENT UTC / EDIT', 'SOURCE', size=1)
            for index, name in enumerate(EVENTS, 1):
                event = leg.events.get(name) if leg else None
                editable = index in commands
                left = '<' if editable else ' '
                review = self.lifecycle.arrival_for_review
                observed = review[1] if review and review[0] == name else None
                stamp = utc_text(event.at if event else observed, precise=True)
                frame.pair(index * 2, f'{left}{name:<3} {stamp}', event.method if event else
                           'CHECK' if observed is not None else
                           'MISSING' if leg and any(key in leg.events for key in EVENTS[index:]) else '')
            frame.put(10, 'ENTER HHMM[SS]Z', size=1)
        elif page == 2:
            if leg:
                frame.pair(1, 'BLOCK TIME', 'AIRBORNE TIME', size=1)
                frame.pair(2, duration(leg.elapsed('OUT', 'IN')), duration(leg.elapsed('OFF', 'ON')))
                frame.pair(3, 'TAXI OUT', 'TAXI IN', size=1)
                frame.pair(4, duration(leg.elapsed('OUT', 'OFF')), duration(leg.elapsed('ON', 'IN')))
                frame.pair(5, 'BLOCK FUEL LB', 'AIRBRN LB', size=1)
                frame.pair(6, pounds(leg.fuel_used('OUT', 'IN')), pounds(leg.fuel_used('OFF', 'ON')))
                on = leg.events.get('ON')
                if on and on.landing:
                    descent, load = on.landing.get('descent_fpm'), on.landing.get('observed_peak_g')
                    frame.pair(7, 'DESCENT FPM', 'OBS PEAK G', size=1)
                    frame.pair(8, '----' if descent is None else f'{descent:+.0f}',
                               '----' if load is None else f'{load:.2f}')
        elif page == 3:
            policy = self.progress.policy if self.progress else None
            frame.pair(1, 'RECIPIENT', 'AUTHORIZATION', size=1)
            recipient = leg.report_recipient if leg and leg.reports else policy.recipient if policy else ''
            authorized = self.progress and self.progress.authorized and recipient == policy.recipient
            if leg and leg.ofp_mismatch:
                frame.pair(9, 'OFP ' + leg.ofp_flight, 'INHIBITED', size=1)
            frame.pair(2, recipient or '----', 'ON' if authorized else 'OFF')
            if leg:
                names = (name for name in EVENTS if name in leg.reports or policy and name in policy.triggers)
                for row, name in enumerate(names, 4):
                    frame.pair(row, name, leg.reports.get(name, '----'))
        if storage_issue:
            row = 8 if page in (0, 3) else 9
            frame.put(row, storage_issue, size=1, color='a')
            if page == 0 and leg and leg.reports_open:
                frame.pair(row, '', 'PEND', size=1)
        if page in (0, 3):
            for code, (label, _) in self.commands(c).items():
                frame.pair(2 * (code - 6), '', label + '>')
