"""Pilot-triggered ATIS policy, coverage, freshness and bounded caching."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from .providers import REGISTRATIONS
from .models import KINDS, MAX_TEXT, TYPES, Report, Request, Result, Settings, Station, utcnow


CACHE_PERIOD = timedelta(minutes=2)
CACHE_SIZE = 32
MAX_REPORT_AGE_MINUTES = 120
GENERAL_KINDS = ('COMBINED', 'UNSPECIFIED')
UNVERIFIED = {'TIMEOUT', 'AUTH FAILED', 'MALFORMED', 'AMBIGUOUS', 'PROVIDER ERROR', 'RATE LIMITED'}


class Provider(Protocol):
    name: str
    real_world: bool

    def covers(self, airport: str) -> bool: ...
    async def fetch(self, airport: str, *, guard=None) -> Result: ...


@dataclass(frozen=True)
class Outcome:
    status: str
    reports: tuple[Report, ...] = ()
    attempts: tuple[tuple[str, str], ...] = ()
    stations: tuple[Station, ...] = ()
    unknown_coverage: tuple[str, ...] = ()
    selector_attempts: tuple[tuple[str, str], ...] = ()


class Weather:
    def __init__(self, settings: Settings, providers: tuple[Provider, ...], *, clock=utcnow, live=False, choices=None, registrations=REGISTRATIONS, diagnostics=None):
        self.settings, self.providers, self.clock = settings, providers, clock
        self.live = live
        self.choices = choices
        self.registrations = {item.name: item for item in registrations}
        self.diagnostics = diagnostics
        self.cache = {}
        self.request_context = None
        self.last_request = None
        self.outcome = Outcome('READY')

    def reset(self):
        self.request_context = None
        self.last_request = None
        self.outcome = Outcome('READY')

    def begin(self, query, context):
        self.last_request = query
        self.request_context = context
        self.outcome = Outcome('ATIS PENDING')

    def provider_availability(self, name):
        supplied = any(item.name == name for item in self.providers)
        if self.choices is None:
            return ('ENABLED' if self.live else 'OFFLINE FIXTURE') if supplied else 'PROVIDER DISABLED'
        registration = self.registrations.get(name)
        if not registration:
            return 'ACCESS UNVERIFIED'
        if not self.choices.get(registration.key, registration.default_enabled):
            return 'PROVIDER DISABLED'
        if not registration.access_verified:
            return 'ACCESS UNVERIFIED'
        return 'ENABLED' if supplied else 'PROVIDER DISABLED'

    def candidates(self, query, station=None):
        candidates = [(provider.name, provider.real_world, provider) for provider in self.providers]
        if self.choices is not None:
            installed = {name for name, _, _ in candidates}
            candidates.extend((rule.name, rule.real_world, None) for rule in self.registrations.values()
                              if rule.name not in installed)
        for name, real_world, provider in sorted(candidates, key=lambda item: item[1]):
            if (station or query.policy == 'VATSIM') and name != 'VATSIM':
                continue
            if query.policy == 'REAL' and not real_world:
                continue
            if query.policy == 'AUTO' and real_world and not self.settings.real_world_fallback:
                continue
            yield name, provider

    def log(self, event, **fields):
        if self.diagnostics:
            self.diagnostics.emit(event, **fields)

    async def fetch(self, provider, airport, guard, station=None):
        key = provider.name, airport
        now = self.clock()
        cached = self.cache.get(key)
        if provider.real_world and cached and now - cached[0] < CACHE_PERIOD:
            self.log('cache-hit', provider=provider.name, airport=airport, status=cached[1].status)
            return cached[1]
        if station:
            fetch_station = getattr(provider, 'fetch_station', None)
            if fetch_station is None:
                return Result('MALFORMED')
            result = await fetch_station(airport, station, guard=guard)
        else:
            result = await provider.fetch(airport, guard=guard)
        if guard and not guard():
            return Result('CANCELLED')
        return self.check_result(result, provider, airport, key)

    def check_result(self, result, provider, airport, key):
        if result.status == 'OK' and (not result.reports or any(
            report.airport != airport or report.kind not in KINDS or report.product != 'ATIS'
            or report.provider != provider.name or report.real_world != provider.real_world
            or not report.text.strip() or len(report.text) > MAX_TEXT for report in result.reports
        )):
            result = Result('MALFORMED')
        if provider.real_world and result.status in ('OK', 'NO DATA', 'OUT OF COVERAGE'):
            self.cache.pop(key, None)
            self.cache[key] = self.clock(), result
            if len(self.cache) > CACHE_SIZE:
                self.cache.pop(next(iter(self.cache)))
        return result

    @staticmethod
    def select(reports, query):
        preferred = next((report for report in reports if report.kind == query.report_type), None)
        return (preferred,) if preferred else tuple(reports[:1])

    @staticmethod
    def age_is_usable(report, now):
        if report.issued_at is not None:
            age = report.age(now)
            return age is not None and age <= MAX_REPORT_AGE_MINUTES
        return not report.real_world

    @staticmethod
    def available_stations(stations, query):
        return tuple(station for station in stations if station.kind in (query.report_type, 'UNSPECIFIED'))

    async def resolve_vatsim(self, provider, query, initial, selector_attempts, guard):
        """Resolve only the preferred direction after the common query."""
        if any(report.kind in (*GENERAL_KINDS, query.report_type) and self.age_is_usable(report, self.clock())
               for report in initial.reports):
            return initial
        offered = self.available_stations(initial.stations, query)
        if initial.stations and not offered:
            return Result('TYPE UNAVAILABLE')
        opposite = any(report.kind in TYPES and report.kind != query.report_type for report in initial.reports)
        matching = [station for station in offered if station.kind == query.report_type]
        if not hasattr(provider, 'fetch_station'):
            return initial
        if initial.status == 'NO DATA' or opposite:
            station = Station(f'{query.airport}_{query.report_type[0]}', selector_only=True)
        elif len(matching) == 1:
            station, = matching
        else:
            return Result(initial.status, initial.reports, offered)
        if guard and not guard():
            return Result('CANCELLED')
        reply = await self.fetch(provider, query.airport, guard, station)
        selector_attempts.append((station.selector, reply.status))
        self.log('directional', airport=query.airport, provider=provider.name,
                 selector=station.selector, status=reply.status)
        unresolved = tuple(item for item in offered if item != station)
        stations = tuple(dict.fromkeys((*unresolved, *self.available_stations(reply.stations, query))))
        reports = initial.reports + reply.reports
        return Result('OK' if reports else reply.status, reports, stations)

    async def lookup(self, query: Request, *, guard=None, station=None):
        attempts, real, unknown_coverage, selector_attempts = [], [], [], []
        directional_failure = None
        real_available = False
        vatsim = stations = ()
        self.log('lookup', airport=query.airport, product='ATIS', policy=query.policy,
                 report_type=query.report_type)
        for name, provider in self.candidates(query, station):
            if guard and not guard():
                return Outcome('CANCELLED')
            availability = self.provider_availability(name)
            if availability not in ('OFFLINE FIXTURE', 'ENABLED'):
                attempts.append((name, availability))
                self.log('availability', airport=query.airport, provider=name, status=availability)
                continue
            real_available |= provider.real_world
            if not provider.covers(query.airport):
                attempts.append((name, 'OUT OF COVERAGE'))
                self.log('availability', airport=query.airport, provider=name, status='OUT OF COVERAGE')
                continue
            coverage = getattr(provider, 'coverage_status', None)
            coverage_state = coverage(query.airport) if coverage else None
            if coverage_state:
                self.log('availability', airport=query.airport, provider=name, status=coverage_state)
            result = await self.fetch(provider, query.airport, guard, station)
            if name == 'VATSIM':
                selector_attempts.append((station.selector if station else query.airport, result.status))
                if station is None:
                    result = await self.resolve_vatsim(provider, query, result, selector_attempts, guard)
                    stations = result.stations
                    directional_failure = next((state for _, state in selector_attempts[1:] if state in UNVERIFIED), None)
            if guard and not guard():
                return Outcome('CANCELLED')
            now = self.clock()
            reports = result.reports if result.status == 'OK' else ()
            typed = [report for report in reports if report.kind in (*GENERAL_KINDS, query.report_type)]
            usable = [report for report in typed if self.age_is_usable(report, now)]
            state = result.status
            if coverage_state == 'COVERAGE UNKNOWN' and state not in ('OK', 'OUT OF COVERAGE'):
                unknown_coverage.append(name)
            if state == 'OK' and name == 'VATSIM' and not usable and directional_failure:
                state = directional_failure
            elif state == 'OK' and not typed:
                state = 'TYPE UNAVAILABLE'
            elif state == 'OK' and not usable:
                state = 'AGE UNVERIFIED' if any(report.issued_at is None for report in typed) else 'STALE'
            attempts.append((provider.name, state))
            self.log('evaluation', provider=provider.name, airport=query.airport, status=state,
                     reports=[{'kind': report.kind, 'age_minutes': report.age(now), 'usable': report in usable}
                              for report in typed])
            usable.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
            if provider.real_world:
                real.extend(usable)
            else:
                vatsim = self.select(usable, query)
                if vatsim:
                    break
        real.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        selected = vatsim or self.select(real, query)
        if selected:
            status = ('VATSIM UNVERIFIED' if not vatsim and
                      any(name == 'VATSIM' and state in UNVERIFIED for name, state in attempts)
                      else 'ATIS RECEIVED')
        elif stations:
            status = 'SELECT VATSIM STATION'
        elif query.policy == 'REAL' and not real_available:
            status = 'REAL UNAVAILABLE'
        elif query.policy == 'VATSIM' and attempts:
            status = attempts[-1][1]
        else:
            status = 'NO USABLE ATIS'
        self.log('outcome', airport=query.airport, status=status, attempts=attempts,
                 selector_attempts=selector_attempts,
                 selected=[{'provider': report.provider, 'kind': report.kind} for report in selected])
        return Outcome(status, selected, tuple(attempts), stations, tuple(unknown_coverage), tuple(selector_attempts))
