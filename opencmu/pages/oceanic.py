"""Terminal-local entry, frozen review and DEMO contract controls."""
from ..services.position import REVIEW_SECONDS, Position, Source, compose, normalize
from ..services.telemetry.model import State

SCREENS = ('POS RPT', 'VERIFY POS', 'ADS LAB')
KEYS = {1: 'last', 2: 'alt', 3: 'to', 4: 'next', 5: 'temp',
        7: 'ata', 8: 'speed', 9: 'eta', 10: 'dest', 11: 'wind'}


def available(service):
    return service.capabilities.local_oceanic and service.oceanic_ready


def observe(c):
    svc = c.atc.service
    return Position(c.telemetry.snapshot(), svc.periodic.clock(), getattr(c.telemetry, 'routes', None))


class OceanicPages:
    def __init__(self):
        self.owner = self.review = self.confirm = None
        self.manual = {}

    def open(self, c, screen):
        svc = c.atc.service
        self.owner = svc.oceanic_owner(observe(c))
        self.manual.clear()
        self.review = self.confirm = None
        svc.cancel_position()
        c.atc.go(screen)

    def current(self, c):
        svc = c.atc.service
        if available(svc):
            pos = observe(c)
            if self.owner == svc.oceanic_owner(pos):
                return pos
        self.confirm = None
        self.owner = None
        return None

    def key(self, c, code):
        atc = c.atc
        svc = atc.service
        screen = atc.screen
        if code == 6 or (screen == 'ADS LAB' and code == 28):
            c.scratch = ''
            if available(svc):
                svc.cancel_position()
            self.confirm = self.review = None
            atc.go({'ADS LAB': 'LOGON', 'VERIFY POS': 'POS RPT', 'POS RPT': 'INDEX'}[screen])
            return
        pos = self.current(c)
        if pos is None:
            return
        if screen == 'ADS LAB':
            lab = svc.periodic
            lab.tick(svc.oceanic_owner(pos), pos.snapshot)
            if c.scratch or self.confirm != (lab.state, lab.serial, bool(lab.sample(pos))):
                return
            if code == 7 and lab.state == 'OFF':
                lab.offer(self.owner)
            elif code == 5 and lab.state != 'OFF':
                lab.cancel(self.owner, lab.serial)
            elif code == 11 and lab.state in ('PENDING', 'SUSPENDED'):
                lab.accept(self.owner, lab.serial, pos)
            self.confirm = None
            return
        if screen == 'VERIFY POS':
            if code == 11 and self.confirm is self.review and self.review and not c.scratch:
                if svc.submit_position(self.review, pos):
                    atc.go('INDEX')
                    c.notice = 'LOCAL POSITION RECORDED'
                else:
                    c.notice = 'REVIEW EXPIRED'
                self.confirm = None
            return
        current = atc.layout.report_current_altitude
        if code == 12 and not c.scratch:
            self.review = svc.review_position(pos, current, self.manual)
            if self.review:
                self.confirm = None
                atc.go('VERIFY POS')
        elif code in KEYS:
            name = KEYS[code]
            if c.scratch == 'DELETE':
                if not self.manual.pop(name, None):
                    c.notice = 'NO MANUAL ENTRY'
                c.scratch = ''
            elif c.scratch:
                value = normalize(name, c.scratch)
                if value is None:
                    c.notice = 'INVALID ENTRY'
                else:
                    self.manual[name] = value
                    c.scratch = ''
            else:
                default = pos.defaults(current).get(name)
                c.scratch = self.manual.get(name, default.value if default else '')

    def render(self, c, f):
        atc = c.atc
        screen = atc.screen
        self.confirm = None
        pos = self.current(c)
        if not pos:
            f.heading(screen)
            f.center(4, 'CONTEXT CHANGED')
            f.pair(12, '<RETURN')
            return
        if screen == 'ADS LAB':
            self.render_contract(c, pos, f)
            return
        verifying = screen == 'VERIFY POS'
        current = atc.layout.report_current_altitude
        report = self.review if verifying else compose(pos, self.owner, current, self.manual)
        entries = dict(report.entries)

        def show(name):
            item = entries.get(name)
            if not item:
                return '-----'
            return item.value + ('*' if item.source == Source.MANUAL else '')

        for row, left, right in ((1, 'LAST', 'ATA'), (2, 'CUR ALT' if current else 'LAST ALT', 'SPD'),
                                 (3, 'TO', 'ETA'), (4, 'NEXT', 'DEST ETA')):
            f.pair(row*2-1, ' ' + left, right + ' ', 1)
            f.pair(row*2, show(KEYS[row]), show(KEYS[row+6]))
        if verifying:
            f.heading('VERIFY POS RPT', atc.service.flight)
            f.pair(9, 'TEMP ' + show('temp'), 'WIND ' + show('wind'), 1)
            if not atc.service.can_record_position(report, pos):
                f.center(10, 'EXPIRED - REVERIFY')
            elif not c.scratch:
                self.confirm = report
                remaining = REVIEW_SECONDS - int(pos.now - report.frozen_at)
                f.pair(10, f'DEMO *MAN {remaining}S', 'RECORD>')
            f.pair(12, '<CANCEL')
        else:
            f.pair(9, ' TEMP C', 'WIND TRUE/KT ', 1)
            f.pair(10, show('temp'), show('wind'))
            f.pair(12, '<ATC INDEX', 'VERIFY>' if report.complete and not c.scratch else '')
            state = 'FRESH' if pos.state == State.CONNECTED else pos.state.value
            f.heading('POS RPT *MAN', state if len(state) <= 11 else 'UNAVAILABLE')

    def render_contract(self, c, pos, f):
        f.heading('LOCAL ADS-C')
        lab = c.atc.service.periodic
        enabled = not c.scratch
        ready = lab.sample(pos) is not None
        if enabled:
            self.confirm = (lab.state, lab.serial, ready)
        f.pair(1, ' SIM PEER', 'PERIODIC ', 1)
        f.pair(2, 'DEMO', ('OFFER>' if enabled else '') if lab.state == 'OFF' else f'{lab.interval} SEC')
        f.pair(3, ' CONTRACT', 'LAB STATE ', 1)
        f.pair(4, f'SIM {lab.serial}' if lab.owner else '----', lab.state)
        f.pair(5, ' REPORTS', 'LAST SIM UTC ', 1)
        last = int(lab.last.utc_seconds) if lab.last else None
        utc = '----' if last is None else f'{last//3600:02}{last//60%60:02}{last%60:02}Z'
        f.pair(6, str(lab.count), utc)
        f.pair(8, 'POSITION', 'VALID' if ready else 'UNAVAILABLE')
        if enabled and lab.owner:
            action = {'PENDING': 'ACCEPT>', 'SUSPENDED': 'RESUME>'}.get(lab.state, '')
            f.pair(10, '<CANCEL', action if ready else '')
        f.pair(12, '<LOGON/STATUS')
