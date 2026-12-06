"""Aircraft-independent AOC addressing and raw loadsheet review."""
from dataclasses import dataclass
import re
from .loadsheet.models import Parser, ParseResult, SourceMessage
from .loadsheet.pagani import parse as parse_pagani
from .loadsheet.comparison import associate

CALLSIGN = re.compile(r'[A-Z0-9]{1,8}')
MAX_EDITIONS = 24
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
        self.latest_received = None
        self.latest_reply_edition = None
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
            if not self.structured:
                self.latest_received = None
        return error

    def matches(self, record):
        waiting = ('REQUESTED', 'REPLY RECEIVED', 'RECEIVED', 'ACCEPTED', 'NO PAC FLIGHT FOUND') if self.structured else ('REQUESTED',)
        return (self.status in waiting and record['direction'] == 'RX'
                and record['kind'] == 'TELEX' and station(record['peer']) == self.profile.load_control
                and (record['owner'], record['mode']) == self.identity)

    def observe(self, record, *, received_at=None):
        self.candidate = record
        self.latest_received = record
        if not self.structured:
            return
        result = LOADSHEET_PARSERS[self.profile.loadsheet_format](record['body'], received_at=received_at)
        self.reply_status = result.status
        self.latest_reply_edition = None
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
            if duplicate:
                self.latest_reply_edition = previous
            else:
                self.conflicts.add(previous)
            return
        self.editions[key] = self.latest_reply_edition = entry
        if result.status == 'RECOGNIZED':
            older = any(other[:3] == key[:3] and other[3] > key[3] for other in self.editions)
            if older:
                self.reply_status = 'OLDER EDITION'
            elif any(other[:3] == key[:3] and other[3] < key[3] for other in self.editions):
                self.reply_status = 'NEW EDITION'
        if len(self.editions) > MAX_EDITIONS:
            oldest = next(key for key, edition in self.editions.items() if edition is not self.accepted)
            self.conflicts.discard(self.editions.pop(oldest))

    def latest_valid(self, flight, ofp):
        return max(
            (entry for entry in self.editions.values()
             if entry.result.status == 'RECOGNIZED' and entry not in self.conflicts
             and not associate(entry.result.sheet, flight, ofp)),
            key=lambda entry: entry.result.sheet.edition, default=None,
        )

    def can_review_edition(self, entry, flight, ofp):
        return (entry is not None and entry is self.latest_valid(flight, ofp)
                and (self.accepted is None or entry.result.sheet.edition > self.accepted.result.sheet.edition))

    def can_accept_edition(self, entry, flight, ofp):
        return self.can_review_edition(entry, flight, ofp) and entry.reviewed

    def accept_edition(self, entry, flight, ofp):
        if not self.can_accept_edition(entry, flight, ofp):
            return False
        self.accepted = entry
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
