"""Pilot-triggered ATIS policy, coverage, freshness and bounded caching."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from .models import KINDS, MAX_TEXT, Report, Request, Result, Settings, Station, utcnow


SPECIFIC = ('VATSIM ONLY', 'ATIS.INFO', 'ATIS.GURU')
CACHE_PERIOD = timedelta(minutes=2)
CACHE_SIZE = 32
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


class Weather:
    def __init__(self, settings: Settings, providers: tuple[Provider, ...], *, clock=utcnow, live=False):
        self.settings, self.providers, self.clock = settings, providers, clock
        self.live = live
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
        provider = next((item for item in self.providers if item.name == name), None)
        if provider is None:
            return 'DISABLED'
        if not self.live:
            return 'OFFLINE FIXTURE'
        coverage = getattr(provider, 'coverage', ())
        return f'ENABLED ({len(coverage)})' if coverage else 'NO OPT-IN AIRPORTS'

    def candidates(self, query, station=None):
        wanted = 'VATSIM' if query.policy == 'VATSIM ONLY' else query.policy
        for provider in self.providers:
            if station and provider.name != 'VATSIM':
                continue
            if query.policy in SPECIFIC and provider.name != wanted:
                continue
            if query.policy == 'REAL WORLD' and not provider.real_world:
                continue
            if query.policy == 'AUTO' and provider.real_world and not self.settings.real_world_fallback:
                continue
            yield provider

    async def fetch(self, provider, airport, guard, station=None):
        key = provider.name, airport
        now = self.clock()
        cached = self.cache.get(key)
        if provider.real_world and cached and now - cached[0] < CACHE_PERIOD:
            return cached[1]
        if station:
            fetch_station = getattr(provider, 'fetch_station', None)
            if fetch_station is None:
                return Result('MALFORMED')
            result = await fetch_station(airport, station, guard=guard)
        else:
            result = await provider.fetch(airport, guard=guard)
        return self.check_result(result, provider, airport, key)

    def check_result(self, result, provider, airport, key):
        if result.status == 'OK' and (not result.reports or any(
            report.airport != airport or report.kind not in KINDS or report.product != 'ATIS'
            or report.provider != provider.name or report.real_world != provider.real_world
            or not report.text.strip() or len(report.text) > MAX_TEXT for report in result.reports
        )):
            result = Result('MALFORMED')
        if provider.real_world and result.status != 'CANCELLED':
            self.cache.pop(key, None)
            self.cache[key] = self.clock(), result
            if len(self.cache) > CACHE_SIZE:
                self.cache.pop(next(iter(self.cache)))
        return result

    @staticmethod
    def select(reports, query):
        if query.report_type != 'BOTH':
            return tuple(reports[:1])
        combined = next((report for report in reports if report.kind == 'COMBINED'), None)
        split = tuple(next((report for report in reports if report.kind == kind), None)
                      for kind in ('ARRIVAL', 'DEPARTURE'))
        if combined and (reports[0] is combined or not all(split)):
            return (combined,)
        return tuple(sorted((report for report in split if report), key=reports.index)) or tuple(reports[:1])

    @staticmethod
    def complete(reports, query):
        if query.report_type != 'BOTH':
            return bool(reports)
        kinds = {report.kind for report in reports}
        return 'COMBINED' in kinds or {'ARRIVAL', 'DEPARTURE'} <= kinds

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
        supplement = supplement or next((item for item in real if item.kind == 'COMBINED'), None)
        return vatsim + (supplement,) if supplement else vatsim

    async def lookup(self, query: Request, *, guard=None, station=None):
        if query.historical and query.policy not in SPECIFIC and station is None:
            return Outcome('SELECT SPECIFIC SOURCE')
        attempts, real = [], []
        vatsim = stations = ()
        for provider in self.candidates(query, station):
            if guard and not guard():
                return Outcome('CANCELLED')
            if not provider.covers(query.airport):
                attempts.append((provider.name, 'OUT OF COVERAGE'))
                continue
            result = await self.fetch(provider, query.airport, guard, station)
            if not provider.real_world and station is None and result.stations:
                stations = self.available_stations(result.stations, query)
                exact = tuple(item for item in stations if item.kind == query.report_type)
                if len(exact) == 1 and (not guard or guard()):
                    result = await self.fetch(provider, query.airport, guard, exact[0])
                    if result.status not in ('AMBIGUOUS', 'MALFORMED'):
                        stations = ()
            if guard and not guard():
                return Outcome('CANCELLED')
            now = self.clock()
            reports = result.reports if result.status == 'OK' else ()
            typed = [report for report in reports if query.report_type == 'BOTH'
                     or report.kind in (query.report_type, 'COMBINED')]
            usable = [report for report in typed if self.age_is_usable(report, query, now)]
            state = result.status
            if state == 'OK' and not typed:
                state = 'TYPE UNAVAILABLE'
            elif state == 'OK' and not usable:
                state = 'AGE UNVERIFIED' if any(report.issued_at is None for report in typed) else 'STALE'
            attempts.append((provider.name, state))
            usable.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
            if provider.real_world:
                real.extend(usable)
            else:
                vatsim = self.select(usable, query)
                if self.complete(vatsim, query) or (vatsim and vatsim[0].kind == 'UNSPECIFIED'):
                    break
        real.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        selected = self.combine(vatsim, real, query)
        if selected:
            if query.historical:
                status = 'HISTORICAL REFERENCE'
            elif any(name == 'VATSIM' and value in UNVERIFIED for name, value in attempts):
                status = 'VATSIM UNVERIFIED'
            elif not self.complete(selected, query):
                status = 'TYPE UNSPECIFIED' if selected[0].kind == 'UNSPECIFIED' else 'PARTIAL ATIS'
            elif any(report.issued_at is None for report in selected):
                status = 'AGE UNVERIFIED'
            else:
                status = 'ATIS RECEIVED'
        elif stations:
            status = 'SELECT VATSIM STATION'
        elif query.policy == 'ATIS.GURU' and not attempts:
            status = 'ATIS.GURU DISABLED'
        elif query.policy in SPECIFIC and attempts:
            status = attempts[-1][1]
        else:
            status = 'NO USABLE ATIS'
        return Outcome(status, selected, tuple(attempts), stations)
