"""Manual, simulator-only expectation queries and requested confirmations."""
from ..services.structured_atc import CATALOG, Field

EXPECT = {
    1: ('DM54', 'CRZ CLB TO'),
    4: ('DM49', 'SPEED'),
    8: ('DM53', 'HIGHER ALT'),
    9: ('DM52', 'LOWER ALT'),
    10: ('DM51', 'BACK ON RTE'),
}
SCREENS = {'EXPECT', 'REPORT', 'REPORT ENTRY'}


def available(atc):
    svc = atc.service
    if not svc.request_ready or atc.request_session != svc.session_id:
        return False
    if atc.screen == 'EXPECT':
        return svc.capabilities.expectations
    return svc.capabilities.requested_reports and svc.report_available


def can_verify(atc, c):
    return bool(atc.element_id and not c.scratch
                and (atc.request_entry or CATALOG[atc.element_id].field is Field.NONE))


def key(atc, c, code):
    svc = atc.service
    if code == 6:
        atc.clear_request()
        c.scratch = ''
        atc.request_session = svc.session_id
        atc.go('REPORT' if atc.screen == 'REPORT ENTRY' else 'INDEX')
        return
    if not available(atc):
        atc.clear_request()
        atc.go('INDEX')
        c.notice = 'REQUEST SESSION CHANGED'
        return
    if atc.screen == 'REPORT':
        if 1 <= code <= len(atc.snapshot):
            message = atc.snapshot[code-1]
            identifier = svc.report_kind(message)
            if identifier:
                atc.element_id = identifier
                atc.report_ref = message.ident
                svc.mark_read(message)
                atc.go('REPORT ENTRY')
        return
    if code == 12 and can_verify(atc, c):
        atc.verify_request(c)
        return
    if atc.screen == 'REPORT ENTRY':
        if code == 1:
            atc.request_entry = c.transfer(atc.request_entry, atc.valid_request_entry)
            atc.normalize_entry()
        return
    if code == 5:
        atc.element_id = None
        atc.request_entry = ''
    elif code in EXPECT:
        identifier, _ = EXPECT[code]
        field = CATALOG[identifier].field
        if field is Field.NONE:
            if c.scratch:
                c.notice = 'CLEAR SCRATCHPAD'
                return
            value = ''
        else:
            previous = atc.request_entry if atc.element_id == identifier else ''
            value = c.transfer(previous, lambda text: field.normalize(text) is not None)
            if c.scratch or c.notice:
                return
            if not value:
                atc.element_id = None
                atc.request_entry = ''
                return
        atc.element_id = identifier
        atc.request_entry = field.normalize(value)


def render(atc, c, f):
    svc = atc.service
    if not available(atc):
        f.heading('ATC ' + atc.screen)
        f.center(4, 'REQUEST UNAVAILABLE')
        f.pair(12, '<REPORT' if atc.screen == 'REPORT ENTRY' else '<ATC INDEX')
        return
    if atc.screen == 'REPORT':
        f.heading('ATC REPORT')
        atc.snapshot = svc.reports
        for index, message in enumerate(atc.snapshot, 1):
            f.put(index*2-1, f' SIM MSG {message.ident}', size=1)
            f.put(index*2, '<' + message.body.replace('PRESENT ', ''))
        if not atc.snapshot:
            f.center(6, 'NO REPORTS DUE')
        f.pair(12, '<ATC INDEX')
        return
    verify = can_verify(atc, c)
    if atc.screen == 'REPORT ENTRY':
        f.heading('ATC REPORT')
        f.put(1, ' PRESENT ALTITUDE' if atc.element_id == 'DM32' else ' PRESENT SPEED', size=1)
        f.put(2, atc.request_entry or '-----')
        f.pair(4, 'SIM MSG', str(atc.report_ref))
        f.center(7, 'MANUAL ENTRY', 1)
        f.pair(12, '<REPORT', 'VERIFY>' if verify else '')
        return
    f.heading('WHEN CAN WE EXPECT')
    for code, (identifier, label) in EXPECT.items():
        selected = atc.element_id == identifier
        if code <= 6:
            f.put(code*2-1, ' ' + label, size=1)
            f.put(code*2, atc.request_entry if selected else '-----')
        else:
            f.pair((code-6)*2, '', label + ('*>' if selected else '>'))
    if atc.element_id:
        f.put(10, '<ERASE')
    f.pair(12, '<ATC INDEX', 'VERIFY>' if verify else '')
