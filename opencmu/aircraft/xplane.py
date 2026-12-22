"""Read-only local X-Plane Web API transport and telemetry lifecycle."""
import asyncio
from http.client import HTTPConnection, HTTPException
import json
from math import cos, hypot, radians
from time import monotonic
from urllib.parse import urlencode

from ..services.telemetry.model import FIELDS, FRESH_SECONDS, NullTelemetry, State, TelemetryStore, number
from ..services.telemetry.landing import LandingCapture
from .xplane_definitions import ENGINE_FIELDS, aircraft_key, definitions
from .xplane_mapping import DISCOVERY_NAMES, LANDING, NATIVE, discovery_names, mapping, native_text, normalize, text_field
from .native_fmc import NativeRoutes, VERIFIED_INSTALLATIONS

HOST = '127.0.0.1'
PORT = 8086
API = '/api/v1'
PUBLISH_INTERVAL = 1.0
RETRY_SECONDS = 5.0
REBASE_DELAY = .25
CONTEXT_NUMBERS = ('altitude_msl_ft', 'ground_speed_kt', 'latitude_deg', 'longitude_deg', 'utc_seconds')
WIRE_LIMIT = 65536
DISCOVERY_FALLBACK_LIMIT = 4 * 1024 * 1024


class AcquisitionError(Exception):
    def __init__(self, reason, state=State.DISCONNECTED):
        self.reason, self.state = reason, state


class ContextChange(Exception):
    """The sparse cache must be replaced by a new full baseline."""


def _read_catalog(names, limit):
    params = [('filter[name]', name) for name in names]
    params.append(('fields', 'id,name,value_type'))
    connection = HTTPConnection(HOST, PORT, timeout=2)
    try:
        connection.request('GET', f'{API}/datarefs?{urlencode(params)}')
        response = connection.getresponse()
        if response.status == 404 and names:
            return None
        if response.status == 403:
            raise AcquisitionError('WEB API DISABLED', State.UNAVAILABLE)
        if response.status != 200:
            raise AcquisitionError('DISCOVERY FAILED')
        payload = response.read(limit + 1)
        if len(payload) > limit:
            raise AcquisitionError('DISCOVERY FAILED')
        result = json.loads(payload)
        if not isinstance(result, dict) or not isinstance(result.get('data'), list):
            raise AcquisitionError('DISCOVERY FAILED')
        return result['data']
    finally:
        connection.close()


def discover(names=DISCOVERY_NAMES):
    """Use one filtered loopback GET, with one capped catalog fallback on 404."""
    records = _read_catalog(names, WIRE_LIMIT)
    if records is not None:
        return records
    records = _read_catalog((), DISCOVERY_FALLBACK_LIMIT)
    if not records:
        raise AcquisitionError('NO FLIGHT LOADED', State.UNAVAILABLE)
    wanted = frozenset(names)
    return [row for row in records if isinstance(row, dict) and
            isinstance(row.get('name'), str) and row['name'] in wanted]


def context_change(previous, update, elapsed):
    for field in ('aircraft_id', 'icao_type'):
        if (field in previous and field in update
                and native_text(previous[field]) != native_text(update[field])):
            return 'AIRCRAFT IDENTITY'
    if (type(previous.get('replay')) is int and previous['replay'] in (0, 1)
            and type(update.get('replay')) is int and update['replay'] in (0, 1)
            and previous['replay'] != update['replay']):
        return 'REPLAY TRANSITION'
    for field in ('flight_clock', 'uptime'):
        before, after = previous.get(field), update.get(field)
        if number(before, 0, 1e9) and number(after, 0, 1e9) and after < before - 1:
            return 'SIMULATOR RESET'

    rate = update.get('simulation_rate', previous.get('simulation_rate'))
    rate = max(1, rate) if number(rate, 0, 128) else 1
    before, after = previous.get('utc_seconds'), update.get('utc_seconds')
    if number(before, 0, 86400) and number(after, 0, 86400):
        delta = (after - before + 43200) % 86400 - 43200
        if delta < -2 or delta > max(120, elapsed * rate * 3):
            return 'SIMULATOR TIME CHANGE'

    if 'latitude_deg' in update or 'longitude_deg' in update:
        lat, lon = previous.get('latitude_deg'), previous.get('longitude_deg')
        new_lat, new_lon = update.get('latitude_deg', lat), update.get('longitude_deg', lon)
        if (number(lat, -90, 90) and number(new_lat, -90, 90)
                and number(lon, -180, 180) and number(new_lon, -180, 180)):
            east = ((new_lon - lon + 180) % 360 - 180) * cos(radians((lat + new_lat) / 2))
            speed = previous.get('ground_speed_kt')
            travel_nm = (speed if number(speed, 0, 1544) else 0) * elapsed * rate / 1852
            if 60 * hypot(new_lat - lat, east) > 10 + travel_nm * 3:
                return 'AIRCRAFT REPOSITIONED'

    before, after = previous.get('altitude_msl_ft'), update.get('altitude_msl_ft')
    if (number(before, -610, 46000) and number(after, -610, 46000)
            and abs(after - before) > 1500 + 250 * elapsed * rate):
        return 'AIRCRAFT REPOSITIONED'
    return ''


def _native_context(values, corrections):
    return values | {field: values[field] * factor for field, factor in corrections.items()
                     if field in values and number(values[field], -1e9, 1e9)}


class XPlaneTelemetry:
    """One latest native sample. Lifetimes are independent of the CDU and ACARS."""

    def __init__(self, wake, event, *, clock=monotonic, discover_refs=discover, connect=None, landing=False,
                 aircraft_definitions=(), definition_error=False, route_contracts=VERIFIED_INSTALLATIONS):
        self.store = TelemetryStore('X-PLANE 12', 'NATIVE WEB API', 'NATIVE DATAREFS', clock=clock)
        self.wake, self.event, self.clock = wake, event, clock
        self.discover_refs = discover_refs
        self.connect = connect
        self.base_specs = NATIVE | LANDING if landing else NATIVE
        self.specs = self.base_specs
        self.aircraft_definitions = aircraft_definitions
        self.definition_error = 'CHECK TELEMETRY CONFIG' if definition_error else ''
        self.overrides = {}
        self.capture = LandingCapture() if landing else None
        self.routes = NativeRoutes(route_contracts)
        self.route_ids = {}
        self._ever_sampled = False
        self._available = False

    def snapshot(self):
        return self.store.snapshot()

    def landing_status(self):
        if self.capture is None:
            return 'OFF', 0
        if self.snapshot().state == State.CONNECTED:
            return self.capture.status(self.clock())
        return 'INACTIVE', 0

    def landing_window(self):
        if self.capture is not None and self.snapshot().state == State.CONNECTED:
            return self.capture.window(self.clock())

    def _status(self, state, error='', *, rebase=False):
        if rebase:
            self.routes.reset()
        else:
            self.routes.interrupt(self.clock())
        if self.capture is not None:
            self.capture.clear()
        previous = self.store.snapshot()
        if state == State.STALE:
            self.store.mark_stale(error)
        else:
            self.store.reset(state, error=error, new_context=rebase)
        if previous.state != state or previous.error != error or rebase:
            self.wake()

    def _unavailable(self, error):
        if self._available:
            event = 'disconnected' if error.state == State.DISCONNECTED else 'unavailable'
            self.event('telemetry', event, component='X-PLANE', error=error.reason, throttle=True)
        else:
            self.event('telemetry', 'acquisition_error', component='X-PLANE', error=error.reason, throttle=True)
        self._available = False
        self._status(error.state, error.reason)

    def _select_aircraft(self, encoded):
        path = text_field('aircraft_id', encoded)
        fields = self.aircraft_definitions.get(aircraft_key(path), {})
        overrides = {name: spec for name, spec in fields.items()
                     if name in self.base_specs or name in ENGINE_FIELDS}
        if overrides == self.overrides:
            return False
        self.overrides = overrides
        self.specs = self.base_specs | overrides if overrides else self.base_specs
        return True

    def _publish(self, raw, supported, sampled_at, aircraft_confirmed):
        label = 'AIRCRAFT OVERRIDE' if self.overrides and aircraft_confirmed else 'NATIVE DATAREFS'
        self.store.publish(normalize(raw, self.specs), supported, sampled_at, mapping=label,
                           error=self.definition_error)
        if not self._available:
            event = 'recovered' if self._ever_sampled else 'connected'
            self.event('telemetry', event, component='X-PLANE')
            self._available = self._ever_sampled = True
        self.wake()

    async def _receive(self, socket, selected):
        await socket.send(json.dumps({'type': 'dataref_subscribe_values', 'req_id': 1,
                                      'params': {'datarefs': [{'id': int(ident)} for ident in selected]}}))
        supported = set(selected.values()).intersection(FIELDS)
        capture = self.capture
        if capture is not None:
            capture.setup(supported, {name: spec.scale for name, spec in self.specs.items()},
                          self.store.generation)
        corrections = {field: self.specs[field].scale / NATIVE[field].scale for field in CONTEXT_NUMBERS
                       if field in self.overrides and self.specs[field].scale != NATIVE[field].scale}
        aircraft_confirmed = not self.overrides
        raw = {}
        last_update = self.clock()
        previous_publication = None
        while True:
            remaining = FRESH_SECONDS - (self.clock() - last_update)
            if remaining <= 0:
                raise AcquisitionError('NO NATIVE UPDATES', State.STALE)
            try:
                async with asyncio.timeout(remaining):
                    msg = json.loads(await socket.recv())
            except TimeoutError as error:
                raise AcquisitionError('NO NATIVE UPDATES', State.STALE) from error
            if not isinstance(msg, dict):
                raise AcquisitionError('INVALID NATIVE FRAME')
            if msg.get('type') == 'result' and msg.get('req_id') == 1 and msg.get('success') is not True:
                raise AcquisitionError('SUBSCRIPTION REJECTED', State.UNAVAILABLE)
            if msg.get('type') != 'dataref_update_values':
                continue
            data = msg.get('data')
            if not isinstance(data, dict):
                raise AcquisitionError('INVALID NATIVE FRAME')
            packet = {selected[ident]: value for ident, value in data.items() if ident in selected}
            if not packet:
                continue
            update = {name: value for name, value in packet.items() if name in self.specs}
            route_update = {self.route_ids[ident]: value for ident, value in data.items()
                            if ident in self.route_ids}
            route_update.update({name: value for name, value in packet.items() if name in self.routes.specs})
            now = self.clock()
            if now - last_update >= FRESH_SECONDS:
                raise AcquisitionError('NO NATIVE UPDATES', State.STALE)
            if corrections:
                # Discontinuity thresholds use the original native units.
                changed = context_change(_native_context(raw, corrections), _native_context(update, corrections),
                                         now - last_update)
            else:
                changed = context_change(raw, update, now - last_update)
            if self.aircraft_definitions and 'aircraft_id' in update:
                if self._select_aircraft(update['aircraft_id']):
                    changed = changed or 'AIRCRAFT MAPPING'
                aircraft_confirmed = True
            if changed:
                self._available = False
                self._status(State.CHANGED, changed, rebase=True)
                self.event('telemetry', 'context_changed', component='X-PLANE', outcome=changed,
                           throttle=True)
                raise ContextChange
            if not aircraft_confirmed:
                update = {field: value for field, value in update.items() if field not in self.overrides}
            raw.update(update)
            if self.routes.contracts:
                if raw.get('paused') == 0 and raw.get('replay') == 0:
                    if self.routes.ingest(route_update, text_field('aircraft_id', raw.get('aircraft_id')),
                                          self.store.generation, now):
                        self.wake()
                else:
                    self.routes.interrupt(now)
            if not update:
                continue  # Route traffic cannot refresh general telemetry health.
            if capture is not None:
                capture.observe(raw, update, now)
            last_update = now
            if previous_publication is None or now - previous_publication >= PUBLISH_INTERVAL:
                previous_publication = now
                self._publish(raw, supported, now, aircraft_confirmed)

    async def run(self):
        from importlib import import_module

        try:
            websockets = import_module('websockets')
        except ImportError:
            self._unavailable(AcquisitionError('WEBSOCKETS UNAVAILABLE', State.UNAVAILABLE))
            return
        connect = self.connect or websockets.connect
        self._status(State.CONNECTING)
        try:
            while True:
                try:
                    names = () if self.specs is NATIVE and not self.routes.specs else (
                        discovery_names(self.specs | self.routes.specs),)
                    records = await asyncio.to_thread(self.discover_refs, *names)
                    selected = mapping(records, self.specs)
                    self.route_ids = mapping(records, self.routes.specs)
                    for ident, name in self.route_ids.items():
                        selected.setdefault(ident, name)  # One subscription even for shared refs.
                    if not set(selected.values()).intersection(FIELDS):
                        raise AcquisitionError('NO NATIVE DATAREFS', State.UNAVAILABLE)
                    async with connect(f'ws://{HOST}:{PORT}{API}', proxy=None, open_timeout=3,
                                       close_timeout=1, max_size=WIRE_LIMIT, max_queue=2,
                                       ping_interval=10, ping_timeout=4) as socket:
                        self._status(State.CONNECTING, rebase=True)
                        await self._receive(socket, selected)
                except ContextChange:
                    await asyncio.sleep(REBASE_DELAY)
                    continue
                except AcquisitionError as error:
                    self._unavailable(error)
                except (OSError, HTTPException, websockets.WebSocketException):
                    self._unavailable(AcquisitionError('SIMULATOR UNREACHABLE'))
                except (TypeError, ValueError):
                    self._unavailable(AcquisitionError('INVALID NATIVE FRAME'))
                except Exception:
                    self._unavailable(AcquisitionError('ACQUISITION FAILED'))
                await asyncio.sleep(RETRY_SECONDS)
        finally:
            self._available = False
            self._status(State.DISCONNECTED)


def configure_telemetry(settings, wake, event):
    values = settings.get('telemetry', {})
    if not isinstance(values, dict) or type(values.get('enabled', False)) is not bool:
        return NullTelemetry(State.UNAVAILABLE, 'CHECK TELEMETRY CONFIG')
    if values.get('enabled', False):
        aircraft, invalid = definitions(values.get('aircraft_definitions', []))
        return XPlaneTelemetry(wake, event, landing=values.get('landing_capture') is True,
                               aircraft_definitions=aircraft,
                               definition_error=invalid or type(values.get('landing_capture', False)) is not bool)
    return NullTelemetry()
