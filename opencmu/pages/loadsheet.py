"""Shared, read-only CDU presentation of parsed loadsheet editions."""
import textwrap

from ..services.loadsheet.comparison import associate, compare

SECTIONS = ('LOADSHEET SUMMARY', 'FUEL DATA', 'PAYLOAD DATA', 'BALANCE DATA', 'OFP COMPARISON', 'RAW MESSAGE')
SCREEN_NAMES = frozenset('PAC ' + name for name in SECTIONS) | {'PAC EDITIONS', 'PAC SECTIONS'}


class LoadsheetPages:
    def __init__(self):
        self.entry = None

    def select(self, c, entry):
        self.entry = entry
        c.go('PAC LOADSHEET SUMMARY')

    def current(self, service):
        return self.entry if self.entry in service.editions.values() else None

    def ofp(self, c):
        return c.flight_pages.adopted if c.flight_pages else None

    def rows(self, c):
        entry = self.current(c.link.loadsheet)
        if not entry:
            return ['USE ACARS INBOX']
        sheet = entry.result.sheet
        def data(number):
            return f'{number} {sheet.numbers.get(number, "--")}'
        screen = c.screen
        if screen == 'PAC LOADSHEET SUMMARY':
            return [f'{sheet.origin}-{sheet.destination} {sheet.date} {sheet.issue}',
                    f'{sheet.aircraft or "--"} {sheet.registration or "--"}',
                    f'CREW {sheet.reported.get("CREW", "--")}',
                    *[data(key) for key in ('ZFW', 'MAX ZFW', 'TOW', 'MAX TOW', 'LAW', 'MAX LAW', 'UNDERLOAD')],
                    *entry.result.issues]
        if screen == 'PAC FUEL DATA':
            return [data('TOF'), data('TIF'), 'TOF IS TAKEOFF FUEL', 'NO BLOCK COMPARISON']
        if screen == 'PAC PAYLOAD DATA':
            return [data('PAYLOAD'), data('SUPY'), *[f'{key} {sheet.reported.get(key, "--")}' for key in ('DG', 'NOTOC', 'LMC')]]
        if screen == 'PAC BALANCE DATA':
            return [data('MACZFW'), data('MACTOW'), *[f'{key} {sheet.reported.get(key, "--")}' for key in ('CG LIMITS', 'CG STATUS', 'TRIM')]]
        if screen == 'PAC OFP COMPARISON':
            if c.flight_pages and c.flight_pages.stale:
                return ['OFP STALE - READOPT']
            reason, values = compare(sheet, self.ofp(c), c.fields)
            lines = []
            for value in values:
                lines += [f'{value.field} PAC {value.pac} {value.pac_units}',
                          f'OFP {value.ofp} {value.ofp_units}',
                          f'OFP CONV {value.ofp_in_pac_units:.1f} {value.pac_units}',
                          f'DIFF {value.difference:+.1f} {value.pac_units}', '']
            return [reason] if reason else lines
        return entry.source.raw.replace('@', '\n').splitlines()

    def editions(self, c):
        return sorted(c.link.loadsheet.editions.values(), key=lambda item: item.result.sheet.edition, reverse=True)

    def pages(self, c):
        if c.screen == 'PAC EDITIONS':
            return max(1, (len(self.editions(c)) + 4)//5)
        lines = self.lines(c)
        return max(1, (len(lines) + 4)//5)

    def lines(self, c):
        return [part for line in self.rows(c) for part in (textwrap.wrap(line, 24) or [''])]

    def key(self, c, code):
        service = c.link.loadsheet
        if c.screen == 'PAC SECTIONS':
            if 1 <= code <= 5:
                c.go('PAC ' + SECTIONS[code-1])
            elif code == 7:
                c.go('PAC RAW MESSAGE')
            return
        if c.screen == 'PAC EDITIONS':
            index = c.page * 5 + code - 7
            editions = self.editions(c)
            if 7 <= code <= 11 and index < len(editions):
                self.select(c, editions[index])
            return
        entry = self.current(service)
        if code == 5 and entry:
            c.go('PAC SECTIONS')
        elif code == 11 and c.screen == 'PAC LOADSHEET SUMMARY' and entry:
            if not service.is_latest(entry):
                c.notice = 'EDITION IS READ ONLY'
            elif not entry.reviewed:
                entry.reviewed = True
                c.notice = 'LOADSHEET REVIEWED'
            elif service.accept_edition(entry, c.fields, self.ofp(c)):
                entry.record['unread'] = False
                c.link.save()
                c.notice = 'EDITION ACCEPTED'
            else:
                c.notice = 'EDITION CANNOT BE USED'

    def render(self, c, f):
        service = c.link.loadsheet
        name = c.screen.removeprefix('PAC ')
        if c.screen == 'PAC SECTIONS':
            f.heading('LOADSHEET SECTIONS')
            for i, section in enumerate(SECTIONS[:-1], 1):
                f.pair(i*2, '<' + section, 'RAW MESSAGE>' if i == 1 else '')
            return
        count = self.pages(c)
        c.page = min(c.page, count-1)
        f.heading(name, f'{c.page+1}/{count}')
        if c.screen == 'PAC EDITIONS':
            for i, entry in enumerate(self.editions(c)[c.page*5:c.page*5+5], 1):
                sheet = entry.result.sheet
                state = 'CONFLICT' if entry in service.conflicts else 'ACCEPTED' if entry.accepted else entry.result.status
                f.pair(i*2, f'{sheet.callsign} E{sheet.edition}', state + '>')
            return
        entry = self.current(service)
        if not entry:
            f.center(6, 'USE ACARS INBOX')
            return
        sheet = entry.result.sheet
        f.pair(2, entry.source.station, f'EDNO {sheet.edition}')
        f.pair(3, sheet.callsign, sheet.units or 'UNITS --', 1)
        for row, line in enumerate(self.lines(c)[c.page*5:c.page*5+5], 5):
            f.put(row, line, size=1)
        status = (associate(sheet, c.fields, self.ofp(c)) or
                  ('EDITION CONFLICT' if entry in service.conflicts else
                   'OLDER EDITION' if not service.is_latest(entry) else
                   'ACCEPTED' if entry.accepted else 'REVIEWED' if entry.reviewed and entry.result.status == 'RECOGNIZED'
                   else entry.result.status))
        if c.screen == 'PAC LOADSHEET SUMMARY':
            f.put(4, status, size=1)
        action = ''
        if c.screen == 'PAC LOADSHEET SUMMARY' and service.is_latest(entry):
            if service.can_accept_edition(entry, c.fields, self.ofp(c)):
                action = 'ACCEPT>'
            elif not entry.reviewed:
                action = 'REVIEWED>'
        f.pair(10, '<SECTIONS', action)
