"""Read-only CDU diagnostics built from fixed labels, states and counters."""
from ..services.hoppie import POLL_DELAYS

DETAILS = 'CONFIG DIAGNOSTIC DETAILS'
RECOVERY = 'CONFIG ATC RECOVERY'


def render_recovery(frame, available):
    frame.heading('RESET LOCAL SESSION')
    frame.center(4, 'CHECK ATC FIRST' if available else 'SESSION CHANGED')
    frame.center(6, 'NO REMOTE LOGOFF SENT', size=1)
    frame.pair(10, '', 'CONFIRM>' if available else '')
    frame.pair(12, '<CANCEL')

DIAGNOSTIC_TITLES = ('LINK DIAGNOSTICS', 'CPDLC DIAGNOSTICS', 'HARDWARE STATUS', 'COMMS JOURNAL')

LINK_ERRORS = {
    'SET HOPPIE CODE': 'SET LOGON CODE',
    'HOPPIE AUTH FAILED': 'LOGON CODE REJECTED',
    'WEATHER AUTH FAILED': 'LOGON CODE REJECTED',
    'TLS VERIFY ERROR': 'SECURE LINK ERROR',
    'UNEXPECTED POLL FORMAT': 'INVALID LINK RESPONSE',
    'UNEXPECTED RESPONSE': 'INVALID LINK RESPONSE',
    'INCOMPLETE RESPONSE': 'INCOMPLETE LINK RESPONSE',
    'REDIRECT BLOCKED': 'INVALID LINK RESPONSE',
    'MALFORMED ATIS ENVELOPE': 'INVALID WEATHER RESPONSE',
    'MALFORMED WX ENVELOPE': 'INVALID WEATHER RESPONSE',
    'MALFORMED ATIS ENCODING': 'INVALID WEATHER RESPONSE',
    'MALFORMED WX ENCODING': 'INVALID WEATHER RESPONSE',
    'EMPTY INFO RESPONSE': 'NO WEATHER RESPONSE',
}

SAFE_LINK_ERRORS = frozenset(LINK_ERRORS) | {
    'CALLSIGN IN USE', 'NETWORK ERROR', 'SERVER REJECTED', 'RESPONSE TOO LARGE',
    'SEND NOT CONFIRMED', 'INBOX NOT SAVED', 'HISTORY NOT SAVED',
    'INVALID CALLSIGN', 'CHECK CONFIG FILE', 'INVALID AIRPORT',
    'LOADSHEET NOT CONFIGURED', 'CHECK TO / MESSAGE', 'REQUEST NOT SUPPORTED',
}
SAFE_LINK_STATES = frozenset(('STANDBY', 'CONNECTING', 'LINK READY', 'CONNECTED',
                              'LINK DEGRADED', 'DEMO ONLINE'))


def offline_link(link):
    # The response-validation fixture uses the live worker with an injected exchange.
    return link.mode == 'demo' or getattr(link, 'display_mode', '') == 'OFFLINE FIXTURE'


def link_notice(error):
    if not error:
        return ''
    return LINK_ERRORS.get(error, error) if error in SAFE_LINK_ERRORS else 'LINK ERROR'


def render_details(c, frame, hardware_status):
    link, service = c.link, c.atc.service
    frame.heading(DIAGNOSTIC_TITLES[c.page], f'{c.page + 1}/{len(DIAGNOSTIC_TITLES)}')
    if c.page == 0:
        backoff = max(0, getattr(link, 'poll_failures', 0) - 1)
        low, high = POLL_DELAYS[backoff]
        rows = (
            ('TRANSPORT', 'OFFLINE FIXTURE' if offline_link(link) else 'HOPPIE HTTPS'),
            ('LINK STATE', link.status if link.status in SAFE_LINK_STATES else 'UNKNOWN'),
            ('SERIAL WORKER', 'BUSY' if link.busy else 'IDLE'),
            ('POLL WINDOW', f'{low}-{high} SEC' if getattr(link, 'next_poll', None) is not None else 'NOT SCHEDULED'),
            ('BACKOFF STEP', str(backoff)),
        )
    elif c.page == 1:
        minimum = getattr(service, 'last_uplink_min', None)
        if getattr(service, 'protocol_lab', False) and service.seen:
            _, minimum = next(reversed(service.seen))
        error = link.error if link.error in SAFE_LINK_ERRORS else 'LINK ERROR' if link.error else 'NONE'
        rows = (
            ('PROTOCOL', 'CPDLC /DATA2/' if (getattr(service, 'network_atc', False)
                                                or getattr(service, 'protocol_lab', False)) else 'LOCAL ATC'),
            ('LAST UPLINK MIN', '----' if minimum is None else str(minimum)),
            ('DUPLICATES / REJECTED', f'{getattr(service, "duplicates", 0)} / {getattr(service, "rejected", 0)}'),
            ('CURRENT LINK ERROR', error),
            ('QUARANTINED CPDLC', str(sum(row.get('kind') == 'CPDLC' for row in
                                          getattr(getattr(link, 'dispatcher', None), 'held', ())))),
        )
        transfer = getattr(service, 'handoff', None)
        if transfer:
            rows += (('TRANSFER ' + transfer.source + ' / ' + transfer.target, transfer.outcome or transfer.phase),)
    elif c.page == 3:
        journal = getattr(link, 'journal', None)
        rows = (('JOURNAL STATUS', journal.status if journal else 'NOT ENABLED'),)
        if journal:
            rows += (('DISCARDED EVENTS', str(journal.dropped)),
                     ('WRITE FAILURES', str(journal.failures)),
                     ('PENDING BYTES', str(journal.pending_bytes)),
                     ('PEAK PENDING BYTES', str(journal.peak_pending_bytes)))
    elif hardware_status is None:
        rows = (('TERMINAL', 'SOFTWARE CDU'), ('HARDWARE INTEGRATION', 'NOT ATTACHED'))
    else:
        bridge, display, native = hardware_status()
        rows = (
            ('TERMINAL', 'MOBIFLIGHT CDU'),
            ('LUA BRIDGE', 'READY' if bridge else 'NOT READY'),
            ('DISPLAY TRANSPORT', 'READY' if display else 'NOT READY'),
            ('NATIVE FMC FRAME', 'AVAILABLE' if native else 'WAITING'),
        )
    for index, (label, value) in enumerate(rows, 1):
        frame.put(index * 2 - 1, label, size=1)
        frame.put(index * 2, value)
