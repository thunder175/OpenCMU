"""Aircraft-independent AOC addressing and raw loadsheet review."""
from dataclasses import dataclass
import re

CALLSIGN = re.compile(r'[A-Z0-9]{1,8}')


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
        return cls(str(name)[:24], station(config.get('load_control', 'PACLD' if pagani else '')),
                   request, station(config.get('dispatch')), station(config.get('maintenance')),
                   station(config.get('operations')))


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

    def invalidate_scope(self):
        pending = self.status in ('SENDING', 'REQUESTED')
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
        return (self.status == 'REQUESTED' and record['direction'] == 'RX'
                and record['kind'] == 'TELEX' and station(record['peer']) == self.profile.load_control
                and (record['owner'], record['mode']) == self.identity)

    def confirm(self, record):
        if self.status != 'REQUESTED' or record is None or record is not self.candidate:
            return False
        self.received = record
        self.status = 'RECEIVED'
        return True

    def fail(self):
        if self.status in ('SENDING', 'REQUESTED'):
            self.status = 'FAILED'
            self.candidate = None
