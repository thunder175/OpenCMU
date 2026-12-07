"""Aircraft-independent AOC addressing and raw loadsheet review."""
from dataclasses import dataclass, field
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


SERVICES = ('loadsheet', 'dispatch', 'operations', 'maintenance')
TEMPLATES = ('telex', 'dispatch', 'operations', 'maintenance')
PROFILE_FIELDS = ('name', 'icao_prefix', 'load_control', 'dispatch', 'operations', 'maintenance',
                  'loadsheet_request', 'loadsheet_format', 'services', 'templates')
PROFILE_REGISTRY = {
    'generic': {'name': 'Generic'},
    'pagani-air-cargo': {'name': 'Pagani Air Cargo', 'icao_prefix': 'PAC', 'load_control': 'PACLD',
                        'loadsheet_request': 'REQ LS', 'loadsheet_format': 'pagani'},
    'custom': {'name': 'Custom'},
}


def profile_values(config):
    """Read legacy overrides and infer services only when the list is absent."""
    preset = config.get('preset', 'custom')
    preset = preset if isinstance(preset, str) and preset in PROFILE_REGISTRY else 'custom'
    values = {**dict.fromkeys(PROFILE_FIELDS, ''), **PROFILE_REGISTRY[preset]}
    values.update({name: config[name] for name in PROFILE_FIELDS if name in config})
    if 'services' not in config:
        values['services'] = [service for service in SERVICES
                              if (values['load_control'] and values['loadsheet_request']
                                  if service == 'loadsheet' else values[service])]
    if 'templates' not in config:
        values['templates'] = {}
    return {'preset': preset, **values}


def validate_profile(config):
    """Validate an expanded profile without interpreting any text as code."""
    for key, limit in {'name': 24, 'loadsheet_request': 80}.items():
        value = config.get(key)
        if (not isinstance(value, str) or len(value) > limit
                or any(not 32 <= ord(char) <= 126 for char in value)
                or (key == 'name' and not value.strip())):
            raise ValueError('CHECK ' + key.replace('_', ' ').upper())
    prefix = config.get('icao_prefix')
    if not isinstance(prefix, str) or (prefix and not re.fullmatch('[A-Z]{3}', prefix)):
        raise ValueError('CHECK ICAO PREFIX')
    for key in ('load_control', 'dispatch', 'operations', 'maintenance'):
        value = config.get(key)
        if not isinstance(value, str) or (value and not CALLSIGN.fullmatch(value)):
            raise ValueError('CHECK ' + key.replace('_', ' ').upper())
    if config.get('loadsheet_format') not in ('', *LOADSHEET_PARSERS):
        raise ValueError('CHECK PARSER')
    services = config.get('services')
    if not isinstance(services, list) or any(service not in SERVICES for service in services):
        raise ValueError('CHECK SERVICES')
    if len(services) != len(set(services)):
        raise ValueError('DUPLICATE SERVICE')
    templates = config.get('templates')
    if not isinstance(templates, dict) or any(
        key not in TEMPLATES or not isinstance(value, str) or not value.strip() or len(value) > 120
        or len(value.split('\n')) > 5
        or any(len(line) > 24 or any(not 32 <= ord(char) <= 126 for char in line)
               for line in value.split('\n'))
        for key, value in templates.items()
    ):
        raise ValueError('CHECK MESSAGE TEMPLATES')


@dataclass(frozen=True)
class AirlineProfile:
    name: str
    load_control: str
    loadsheet_request: str
    dispatch: str
    maintenance: str
    operations: str
    loadsheet_format: str = ''
    icao_prefix: str = ''
    services: tuple[str, ...] = ()
    templates: dict[str, str] = field(default_factory=dict)
    preset: str = 'custom'

    @classmethod
    def from_settings(cls, settings):
        config = settings.get('airline')
        if not isinstance(config, dict):
            return None
        values = profile_values(config)
        # Existing private files accepted lowercase stations and ignored bad optional fields.
        for key in ('load_control', 'dispatch', 'operations', 'maintenance'):
            values[key] = station(values[key])
        name = ''.join(char for char in str(values['name']) if 32 <= ord(char) <= 126)[:24]
        values['name'] = name.strip() or PROFILE_REGISTRY[values['preset']]['name']
        request = values['loadsheet_request']
        if not isinstance(request, str) or not re.fullmatch(r'[ -~]{1,80}', request) or not request.strip():
            values['loadsheet_request'] = ''
        if values['loadsheet_format'] not in ('', *LOADSHEET_PARSERS):
            values['loadsheet_format'] = ''
        prefix = values['icao_prefix']
        values['icao_prefix'] = prefix.upper() if isinstance(prefix, str) and re.fullmatch('[A-Za-z]{3}', prefix) else ''
        services = values['services']
        values['services'] = list(dict.fromkeys(x for x in services if x in SERVICES)) if isinstance(services, list) else []
        if 'services' not in config and values['preset'] != 'generic' and 'dispatch' not in values['services']:
            # Legacy airline configs exposed manual dispatch even without a preset recipient.
            values['services'].append('dispatch')
        try:
            validate_profile(values)
        except ValueError:
            values['templates'] = {}
        return cls(**{**values, 'services': tuple(values['services'])})

    def has_service(self, service):
        return service in self.services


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
