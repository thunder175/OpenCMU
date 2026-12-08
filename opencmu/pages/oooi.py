"""Operational flight log shared by the hardware CDU and SoftCDU."""
from ..services.oooi import EVENTS, Phase, utc_text

FLIGHT_LOG = 'FLIGHT LOG'
TITLES = (FLIGHT_LOG, 'OOOI EVENT TIMES', 'FLIGHT TOTALS', 'PROGRESS REPORTS')


def duration(seconds):
    if seconds is None:
        return '----'
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f'{hours:02d}:{minutes:02d}'


def fuel(kg):
    return '----' if kg is None else f'{kg:+.0f}' if kg < 0 else f'{kg:.0f}'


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
                if all(identity):
                    commands[11] = ('NEW LEG', lambda: self.start(*identity))
            else:
                commands[11] = ('CLOSE LEG', self.lifecycle.close_incomplete)
                snapshot = self.telemetry.snapshot() if self.lifecycle.suspended else None
                if (snapshot and self.lifecycle.valid(snapshot)
                        and (not leg.aircraft or leg.aircraft == snapshot.value('aircraft_id'))):
                    commands[10] = ('RESUME', lambda: self.lifecycle.resume(self.telemetry.snapshot()))
        elif c.page == 1 and leg:
            for index, name in enumerate(EVENTS):
                if name in leg.events or (not leg.complete and index == len(leg.events)):
                    commands[index + 1] = (name, lambda name=name: self.lifecycle.manual(name, c.scratch))
        return commands

    def start(self, *identity):
        self.lifecycle.start(*identity)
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
                     self.lifecycle.phase, self.lifecycle.suspended)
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
        frame.heading(TITLES[page], f'{page+1}/{len(TITLES)}')
        if page == 0:
            frame.put(1, self.lifecycle.phase, size=1)
            if leg:
                frame.pair(2, leg.flight, f'{leg.origin}-{leg.destination}')
                frame.pair(3, 'EVENT UTC', 'FUEL KG', size=1)
                for row, name in enumerate(EVENTS, 4):
                    event = leg.events.get(name)
                    frame.pair(row, f'{name:<3} {utc_text(event.at, precise=True) if event else "----"}',
                               fuel(event.fuel_kg) if event else '----')
                if not leg.complete:
                    frame.put(9, self.lifecycle.status, size=1)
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
                frame.pair(index * 2, f'{left}{name:<3} {utc_text(event.at, precise=True) if event else "----"}',
                           event.method if event else '')
            frame.put(10, 'ENTER HHMM[SS]Z', size=1)
        elif page == 2:
            if leg:
                frame.pair(1, 'BLOCK TIME', 'AIRBORNE TIME', size=1)
                frame.pair(2, duration(leg.elapsed('OUT', 'IN')), duration(leg.elapsed('OFF', 'ON')))
                frame.pair(3, 'TAXI OUT', 'TAXI IN', size=1)
                frame.pair(4, duration(leg.elapsed('OUT', 'OFF')), duration(leg.elapsed('ON', 'IN')))
                frame.pair(5, 'BLOCK FUEL KG', 'AIR FUEL', size=1)
                frame.pair(6, fuel(leg.fuel_used('OUT', 'IN')), fuel(leg.fuel_used('OFF', 'ON')))
                on = leg.events.get('ON')
                if on and on.landing:
                    descent, load = on.landing.get('descent_fpm'), on.landing.get('observed_peak_g')
                    frame.pair(7, 'DESCENT FPM', 'OBS PEAK G', size=1)
                    frame.pair(8, '----' if descent is None else f'{descent:+.0f}',
                               '----' if load is None else f'{load:.2f}')
        elif page == 3:
            policy = self.progress.policy if self.progress else None
            frame.pair(1, 'RECIPIENT', 'AUTHORIZATION', size=1)
            frame.pair(2, policy.recipient if policy else '----',
                       'ON' if self.progress and self.progress.authorized else 'OFF')
            if leg and policy:
                for row, name in enumerate(policy.triggers, 4):
                    frame.pair(row, name, leg.reports.get(name, '----'))
            if self.store and self.store.status != 'ACTIVE':
                frame.put(9, self.store.status, size=1)
        if page == 0:
            for code, (label, _) in self.commands(c).items():
                frame.pair(2 * (code - 6), '', label + '>')
