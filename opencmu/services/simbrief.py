"""Read-only SimBrief OFP adapter. It has no CDU or aircraft dependencies."""
import asyncio
from dataclasses import dataclass
import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from functools import partial

from ..core.configuration import ROOT, trusted_https_context

URL = 'https://www.simbrief.com/api/xml.fetcher.php'

# Keys in the SimBrief JSON response. Values remain in the OFP's source units.
FIELDS = {
    'flight': ('atc', 'callsign'), 'airline': ('general', 'icao_airline'),
    'flight_number': ('general', 'flight_number'), 'aircraft': ('aircraft', 'icaocode'),
    'registration': ('aircraft', 'reg'),
    'origin': ('origin', 'icao_code'), 'destination': ('destination', 'icao_code'),
    'stand': ('origin', 'gate'),
    'alternate': ('alternate', 'icao_code'), 'route': ('general', 'route'),
    'units': ('params', 'units'), 'block_fuel': ('fuel', 'plan_ramp'),
    'trip_fuel': ('fuel', 'enroute_burn'), 'reserve_fuel': ('fuel', 'reserve'),
    'alternate_fuel': ('fuel', 'alternate_burn'), 'payload': ('weights', 'payload'),
    'zfw': ('weights', 'est_zfw'), 'tow': ('weights', 'est_tow'), 'lw': ('weights', 'est_ldw'),
    'out': ('times', 'est_out'), 'off': ('times', 'est_off'),
    'on': ('times', 'est_on'), 'in': ('times', 'est_in'),
    'ete': ('times', 'est_time_enroute'),
}


@dataclass(frozen=True)
class FlightPlan:
    fields: dict[str, str]

    def get(self, key, default=''):
        return self.fields.get(key) or default


def normalize_ofp(data):
    if not isinstance(data, dict):
        raise ValueError('invalid OFP')
    fields = {}
    for name, (section, key) in FIELDS.items():
        group = data.get(section)
        value = group.get(key) if isinstance(group, dict) else None
        if type(value) in (str, int, float):
            fields[name] = str(value).strip().upper()[:4096 if name == 'route' else 32]
    if not fields.get('flight'):
        fields['flight'] = fields.get('airline', '') + fields.get('flight_number', '')
    if (not re.fullmatch(r'[A-Z0-9]{1,8}', fields.get('flight', ''))
            or any(not re.fullmatch(r'[A-Z]{4}', fields.get(key, '')) for key in ('origin', 'destination'))):
        raise ValueError('missing flight identity or airports')
    if not re.fullmatch(r'[A-Z]{4}', fields.get('alternate', '')):
        fields.pop('alternate', None)
    return FlightPlan(fields)


def fetch_ofp(params, *, root=ROOT):
    query = urllib.parse.urlencode({**params, 'json': 1})
    with urllib.request.urlopen(f'{URL}?{query}', timeout=12, context=trusted_https_context(root)) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError('OFP response too large')
    return json.loads(raw)


def valid_pilot_id(value):
    return bool(re.fullmatch(r'[0-9]{1,12}', value))


def account_params(config):
    if isinstance(config, dict):
        pilot = str(config.get('pilot_id') or '').strip()
        user = config.get('username')
        if valid_pilot_id(pilot):
            return {'userid': pilot}
        if isinstance(user, str) and user.strip():
            return {'username': user.strip()}
    return {}


class SimBrief:
    def __init__(self, root, config, wake, *, fetch=None):
        self.params = account_params(config)
        self.path = root / 'simbrief_ofp.json'
        self.fetch = fetch if fetch is not None else partial(fetch_ofp, root=root)
        self.wake = wake
        self.task = None
        self.plan = None
        self.status = 'READY' if self.params else 'SET SIMBRIEF ACCOUNT'
        if self.params:
            try:
                cache = json.loads(self.path.read_text(encoding='utf-8'))
                if cache['account'] == self.params:
                    self.plan = normalize_ofp(cache['ofp'])
                    self.status = 'CACHED'
            except (OSError, ValueError, TypeError, KeyError):
                pass

    def start(self):
        if not self.params or (self.task and not self.task.done()):
            return
        self.status = 'FETCHING OFP'
        self.task = asyncio.get_event_loop().create_task(self.refresh())

    async def refresh(self):
        try:
            raw = await asyncio.to_thread(self.fetch, self.params)
            self.plan = normalize_ofp(raw)
            self.status = 'OFP READY'
            try:
                await asyncio.to_thread(self.save, raw)
            except OSError:
                self.status = 'OFP READY / NO CACHE'
        except (OSError, ValueError, TypeError):
            self.status = 'FETCH FAILED / CACHED' if self.plan else 'SIMBRIEF UNAVAILABLE'
        finally:
            self.wake()

    def save(self, raw):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as handle:
                temporary = handle.name
                json.dump({'account': self.params, 'ofp': raw}, handle)
            os.replace(temporary, self.path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
