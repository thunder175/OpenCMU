"""Pilot-triggered ATIS policy, coverage, freshness and bounded caching."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from .providers import REGISTRATIONS
from .models import KINDS, MAX_TEXT, NAMED_POLICIES, Report, Request, Result, Settings, Station, utcnow


CACHE_PERIOD = timedelta(minutes=2)
CACHE_SIZE = 32
DIRECTIONS = ('ARRIVAL', 'DEPARTURE')
GENERAL_KINDS = ('COMBINED', 'UNSPECIFIED')
STOP_DIRECTIONAL = {'TIMEOUT', 'AUTH FAILED', 'PROVIDER ERROR', 'RATE LIMITED', 'CANCELLED'}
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
        wanted = 'VATSIM' if query.policy == 'VATSIM ONLY' else query.policy
        candidates = [(provider.name, provider.real_world, provider) for provider in self.providers]
        if self.choices is not None:
            installed = {name for name, _, _ in candidates}
            candidates.extend((rule.name, rule.real_world, None) for rule in self.registrations.values()
                              if rule.name not in installed)
        for name, real_world, provider in sorted(candidates, key=lambda item: item[1]):
            if station and name != 'VATSIM':
                continue
            if query.policy in NAMED_POLICIES and name != wanted:
                continue
            if query.policy == 'REAL WORLD' and not real_world:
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
        if query.report_type != 'BOTH':
            preferred = next((report for report in reports if report.kind == query.report_type), None)
            return (preferred,) if preferred else tuple(reports[:1])
        general = next((report for report in reports if report.kind in GENERAL_KINDS), None)
        split = tuple(next((report for report in reports if report.kind == kind), None)
                      for kind in ('ARRIVAL', 'DEPARTURE'))
        if general and (reports[0] is general or not all(split)):
            return (general,)
        return tuple(sorted((report for report in split if report), key=reports.index)) or tuple(reports[:1])

    @staticmethod
    def complete(reports, query):
        if query.report_type != 'BOTH':
            return bool(reports)
        kinds = {report.kind for report in reports}
        return bool(kinds.intersection(GENERAL_KINDS)) or {'ARRIVAL', 'DEPARTURE'} <= kinds

    def age_is_usable(self, report, query, now):
        if query.historical:
            return True
        if report.issued_at is not None:
            age = report.age(now)
            return age is not None and age <= self.settings.max_auto_minutes
        return not report.real_world or self.settings.allow_age_unverified_real_weather

    @staticmethod
    def available_stations(stations, query):
        if query.report_type == 'BOTH':
            return stations
        return tuple(station for station in stations if station.kind in (query.report_type, 'UNSPECIFIED'))

    def combine(self, vatsim, real, query):
        if not vatsim:
            return self.select(real, query)
        if len(vatsim) != 1 or query.report_type != 'BOTH' or vatsim[0].kind not in ('ARRIVAL', 'DEPARTURE'):
            return vatsim
        missing = 'DEPARTURE' if vatsim[0].kind == 'ARRIVAL' else 'ARRIVAL'
        supplement = next((item for item in real if item.kind == missing), None)
        supplement = supplement or next((item for item in real if item.kind in GENERAL_KINDS), None)
        return vatsim + (supplement,) if supplement else vatsim

    async def resolve_vatsim(self, provider, query, initial, selector_attempts, guard):
        """One airport lookup plus at most one request for each direction."""
        offered = self.available_stations(initial.stations, query)
        directions = DIRECTIONS if query.report_type == 'BOTH' else (query.report_type,)
        reports, unresolved = list(initial.reports), list(offered)
        supplied = {report.kind for report in reports}
        if any(report.kind in GENERAL_KINDS and self.age_is_usable(report, query, self.clock())
               for report in reports):
            return initial
        probe_missing = initial.status == 'NO DATA' or (
            bool(supplied.intersection(DIRECTIONS)) and 'COMBINED' not in supplied
        )
        if initial.stations and not offered:
            return Result('TYPE UNAVAILABLE')
        if not (probe_missing or offered) or not hasattr(provider, 'fetch_station'):
            return initial
        for direction in directions:
            if direction in supplied:
                continue
            if guard and not guard():
                return Result('CANCELLED')
            matching = [item for item in offered if item.kind == direction]
            if probe_missing:
                station = Station(f'{query.airport}_{direction[0]}', selector_only=True)
            elif len(matching) == 1:
                station = matching[0]
            else:
                continue
            reply = await self.fetch(provider, query.airport, guard, station)
            selector_attempts.append((station.selector, reply.status))
            self.log('directional', airport=query.airport, provider=provider.name,
                     selector=station.selector, status=reply.status)
            if reply.status not in ('AMBIGUOUS', 'MALFORMED') and station in unresolved:
                unresolved.remove(station)
            for option in self.available_stations(reply.stations, query):
                if option not in unresolved:
                    unresolved.append(option)
            reports.extend(reply.reports)
            if reply.status in STOP_DIRECTIONAL or any(item.kind in GENERAL_KINDS and self.age_is_usable(
                    item, query, self.clock()) for item in reply.reports):
                break
        if reports:
            return Result('OK', tuple(reports), tuple(unresolved))
        failed = next((state for _, state in selector_attempts[1:] if state != 'NO DATA'), None)
        status = failed or ('AMBIGUOUS' if unresolved else 'NO DATA')
        return Result(status, stations=tuple(unresolved))

    async def lookup(self, query: Request, *, guard=None, station=None):
        if query.historical and query.policy not in NAMED_POLICIES and station is None:
            return Outcome('SELECT SPECIFIC SOURCE')
        attempts, real, unknown_coverage, selector_attempts = [], [], [], []
        directional_failure = None
        vatsim = stations = ()
        self.log('lookup', airport=query.airport, product='ATIS', policy=query.policy,
                 report_type=query.report_type, historical=query.historical)
        for name, provider in self.candidates(query, station):
            if guard and not guard():
                return Outcome('CANCELLED')
            availability = self.provider_availability(name)
            if availability not in ('OFFLINE FIXTURE', 'ENABLED'):
                attempts.append((name, availability))
                self.log('availability', airport=query.airport, provider=name, status=availability)
                continue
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
            typed = [report for report in reports if query.report_type == 'BOTH'
                     or report.kind == query.report_type or report.kind in GENERAL_KINDS]
            usable = [report for report in typed if self.age_is_usable(report, query, now)]
            state = result.status
            if coverage_state == 'COVERAGE UNKNOWN' and state not in ('OK', 'OUT OF COVERAGE'):
                unknown_coverage.append(name)
            if state == 'OK' and name == 'VATSIM' and not usable and directional_failure:
                state = directional_failure
            elif state == 'OK' and not typed:
                state = 'TYPE UNAVAILABLE'
            elif state == 'OK' and not usable:
                state = 'AGE UNVERIFIED' if any(report.issued_at is None for report in typed) else 'STALE'
            elif state == 'OK' and name == 'VATSIM' and not self.complete(usable, query) and any(
                    report.kind in DIRECTIONS for report in usable):
                state = 'PARTIAL ATIS'
            attempts.append((provider.name, state))
            self.log('evaluation', provider=provider.name, airport=query.airport, status=state,
                     reports=[{'kind': report.kind, 'age_minutes': report.age(now), 'usable': report in usable}
                              for report in typed])
            usable.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
            if provider.real_world:
                real.extend(usable)
            else:
                vatsim = self.select(usable, query)
                if self.complete(vatsim, query):
                    break
        real.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        selected = self.combine(vatsim, real, query)
        if selected:
            if query.historical:
                status = 'HISTORICAL REFERENCE'
            elif selected[0].kind == 'UNSPECIFIED':
                status = 'TYPE UNSPECIFIED'
            elif not self.complete(selected, query):
                status = 'PARTIAL ATIS'
            elif (any(name == 'VATSIM' and value in UNVERIFIED for name, value in attempts)
                  or (directional_failure and not self.complete(vatsim, query))):
                status = 'VATSIM UNVERIFIED'
            elif any(report.issued_at is None for report in selected):
                status = 'AGE UNVERIFIED'
            else:
                status = 'ATIS RECEIVED'
        elif stations:
            status = 'SELECT VATSIM STATION'
        elif query.policy == 'ATIS.GURU' and not attempts:
            status = 'ATIS.GURU DISABLED'
        elif query.policy in NAMED_POLICIES and attempts:
            status = attempts[-1][1]
        else:
            status = 'NO USABLE ATIS'
        self.log('outcome', airport=query.airport, status=status, attempts=attempts,
                 selector_attempts=selector_attempts,
                 selected=[{'provider': report.provider, 'kind': report.kind} for report in selected])
        return Outcome(status, selected, tuple(attempts), stations, tuple(unknown_coverage), tuple(selector_attempts))
