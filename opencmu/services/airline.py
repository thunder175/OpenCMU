"""Aircraft-independent AOC addressing and raw loadsheet review."""
from dataclasses import dataclass
import re
from .loadsheet.models import Parser, ParseResult, SourceMessage
from .loadsheet.pagani import parse as parse_pagani
from .loadsheet.comparison import associate

CALLSIGN = re.compile(r'[A-Z0-9]{1,8}')
LOADSHEET_PARSERS: dict[str, Parser] = {'pagani': parse_pagani}


def station(value):
    value = value.strip().upper() if isinstance(value, str) else ''
    return value if CALLSIGN.fullmatch(value) else ''


@dataclass(frozen=True)
class AirlineProfile:
    name: str
    load_control: str
    loadsheet_request: str
    dispatch: str
    maintenance: str
    operations: str
    loadsheet_format: str = ''

    @classmethod
    def from_settings(cls, settings):
        config = settings.get('airline')
        if not isinstance(config, dict):
            return None
        pagani = config.get('preset') == 'pagani-air-cargo'
        request = config.get('loadsheet_request', 'REQ LS' if pagani else '')
        if not isinstance(request, str) or not re.fullmatch(r'[ -~]{1,80}', request) or not request.strip():
            request = ''
        name = config.get('name', 'Pagani Air Cargo' if pagani else 'Airline')
        format_name = config.get('loadsheet_format', 'pagani' if pagani else '')
        return cls(str(name)[:24], station(config.get('load_control', 'PACLD' if pagani else '')),
                   request, station(config.get('dispatch')), station(config.get('maintenance')),
                   station(config.get('operations')), format_name if isinstance(format_name, str) else '')


@dataclass(eq=False)
class Edition:
    record: dict
    source: SourceMessage
    result: ParseResult
    reviewed: bool = False
    accepted: bool = False


class Loadsheet:
    def __init__(self, profile):
        self.profile = profile
        self.reset()

    def reset(self):
        self.epoch = object()
        self.status = 'IDLE'
        self.identity = None
        self.candidate = None
        self.received = None
        self.editions = {}
        self.latest = None
        self.accepted = None
        self.reply_status = ''
        self.conflicts = set()

    @property
    def structured(self):
        return self.profile.loadsheet_format in LOADSHEET_PARSERS

    def invalidate_scope(self):
        pending = self.status in ('SENDING', 'REQUESTED', 'REPLY RECEIVED')
        self.reset()
        if pending:
            self.status = 'FAILED'

    def submit(self, link):
        if self.status in ('SENDING', 'REQUESTED'):
            return 'REQUEST ALREADY ACTIVE'
        error = link.submit('loadsheet')
        if not error:
            self.identity = (link.active, link.mode)
            self.status = 'SENDING'
            self.candidate = self.received = None
        return error

    def matches(self, record):
        waiting = ('REQUESTED', 'REPLY RECEIVED', 'RECEIVED', 'ACCEPTED', 'NO PAC FLIGHT FOUND') if self.structured else ('REQUESTED',)
        return (self.status in waiting and record['direction'] == 'RX'
                and record['kind'] == 'TELEX' and station(record['peer']) == self.profile.load_control
                and (record['owner'], record['mode']) == self.identity)

    def observe(self, record):
        self.candidate = record
        if not self.structured:
            return
        result = LOADSHEET_PARSERS[self.profile.loadsheet_format](record['body'])
        self.reply_status = result.status
        if result.status == 'NO PAC FLIGHT FOUND':
            self.status = result.status
            return
        self.status = 'REPLY RECEIVED'
        sheet = result.sheet
        if not sheet:
            return
        key = (sheet.callsign, sheet.origin, sheet.destination, sheet.edition)
        entry = Edition(record, SourceMessage.from_record(record), result)
        previous = self.editions.get(key)
        if previous:
            duplicate = ' '.join(previous.source.raw.split()) == ' '.join(entry.source.raw.split())
            self.reply_status = 'DUPLICATE EDITION' if duplicate else 'EDITION CONFLICT'
            if not duplicate:
                self.conflicts.add(previous)
            return
        self.editions[key] = entry
        self.latest = entry
        if not self.is_latest(entry):
            self.reply_status = 'OLDER EDITION'
        elif result.status == 'RECOGNIZED' and any(other[:3] == key[:3] and other[3] < key[3]
                                                     for other in self.editions):
            self.reply_status = 'NEW EDITION'

    def is_latest(self, entry):
        sheet = entry.result.sheet
        return not any(
            key[:3] == (sheet.callsign, sheet.origin, sheet.destination) and key[3] > sheet.edition
            for key in self.editions
        )

    def can_accept_edition(self, entry, flight, ofp):
        return (entry is not None and entry.reviewed and not entry.accepted and entry not in self.conflicts
                and entry.result.status == 'RECOGNIZED' and entry in self.editions.values()
                and self.is_latest(entry) and not associate(entry.result.sheet, flight, ofp))

    def accept_edition(self, entry, flight, ofp):
        if not self.can_accept_edition(entry, flight, ofp):
            return False
        entry.accepted = True
        self.accepted = entry
        self.received = entry.record
        self.status = 'ACCEPTED'
        return True

    def confirm(self, record):
        if not self.can_confirm_raw(record):
            return False
        self.received = record
        self.status = 'RECEIVED'
        return True

    def can_confirm_raw(self, record):
        return (record is not None and record is self.candidate
                and (not self.structured and self.status == 'REQUESTED'
                     or self.structured and self.status == 'REPLY RECEIVED'
                     and self.reply_status == 'UNSUPPORTED FORMAT'))

    def fail(self):
        if self.status in ('SENDING', 'REQUESTED'):
            self.status = 'FAILED'
            self.candidate = None
