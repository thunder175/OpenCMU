"""Pilot-triggered ATIS policy, coverage, freshness and bounded caching."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from .models import KINDS, MAX_TEXT, Report, Request, Result, Settings, utcnow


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


class Weather:
    def __init__(self, settings: Settings, providers: tuple[Provider, ...], *, clock=utcnow):
        self.settings, self.providers, self.clock = settings, providers, clock
        self.cache = {}
        self.last_request = None
        self.outcome = Outcome('READY')

    def reset(self):
        self.last_request = None
        self.outcome = Outcome('READY')

    def candidates(self, query):
        wanted = 'VATSIM' if query.policy == 'VATSIM ONLY' else query.policy
        for provider in self.providers:
            if query.policy in SPECIFIC and provider.name != wanted:
                continue
            if query.policy == 'REAL WORLD' and not provider.real_world:
                continue
            if query.policy == 'AUTO' and provider.real_world and not self.settings.real_world_fallback:
                continue
            yield provider

    async def fetch(self, provider, airport, guard):
        key = provider.name, airport
        now = self.clock()
        cached = self.cache.get(key)
        if provider.real_world and cached and now - cached[0] < CACHE_PERIOD:
            return cached[1]
        result = await provider.fetch(airport, guard=guard)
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

    def select(self, reports, query):
        if not reports:
            return ()
        if query.report_type != 'BOTH':
            return tuple(report for report in reports if report.kind in (query.report_type, 'COMBINED'))[:1]
        selected = []
        remaining = {'ARRIVAL', 'DEPARTURE'}
        for report in reports:
            if report.kind == 'COMBINED' and not selected:
                return (report,)
            if report.kind in remaining:
                selected.append(report)
                remaining.remove(report.kind)
            if not remaining:
                break
        return tuple(selected) or tuple(report for report in reports if report.kind == 'UNSPECIFIED')[:1]

    def complete(self, reports, query):
        if query.report_type != 'BOTH':
            return bool(reports)
        return (len(reports) == 2
                or bool(reports and reports[0].kind == 'COMBINED'))

    async def lookup(self, query: Request, *, guard=None):
        if query.historical and query.policy not in SPECIFIC:
            return Outcome('SELECT SPECIFIC SOURCE')
        attempts, real = [], []
        vatsim = ()
        for provider in self.candidates(query):
            if guard and not guard():
                return Outcome('CANCELLED')
            if not provider.covers(query.airport):
                attempts.append((provider.name, 'OUT OF COVERAGE'))
                continue
            result = await self.fetch(provider, query.airport, guard)
            if guard and not guard():
                return Outcome('CANCELLED')
            now = self.clock()
            reports = result.reports if result.status == 'OK' else ()
            typed = [report for report in reports if query.report_type == 'BOTH'
                     or report.kind in (query.report_type, 'COMBINED')]
            usable = []
            for report in typed:
                age = report.age(now)
                if query.historical or (age is not None and age <= self.settings.max_auto_minutes):
                    usable.append(report)
            state = result.status
            if state == 'OK' and not typed:
                state = 'TYPE UNAVAILABLE'
            elif state == 'OK' and not usable:
                state = 'AGE UNVERIFIED' if any(report.age(now) is None for report in typed) else 'STALE'
            attempts.append((provider.name, state))
            usable.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
            if provider.real_world:
                real.extend(usable)
            else:
                vatsim = self.select(usable, query)
                if self.complete(vatsim, query) or (vatsim and vatsim[0].kind == 'UNSPECIFIED'):
                    break
        real.sort(key=lambda item: item.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        if not vatsim:
            selected = self.select(real, query) or vatsim
        elif len(vatsim) == 1 and query.report_type == 'BOTH' and vatsim[0].kind in ('ARRIVAL', 'DEPARTURE'):
            missing = 'DEPARTURE' if vatsim[0].kind == 'ARRIVAL' else 'ARRIVAL'
            selected = vatsim + tuple(report for report in real if report.kind == missing)[:1]
        else:
            selected = vatsim
        if selected:
            if query.historical:
                status = 'HISTORICAL REFERENCE'
            elif any(name == 'VATSIM' and value in UNVERIFIED for name, value in attempts):
                status = 'VATSIM UNVERIFIED'
            elif not self.complete(selected, query):
                status = 'TYPE UNSPECIFIED' if selected[0].kind == 'UNSPECIFIED' else 'PARTIAL ATIS'
            else:
                status = 'ATIS RECEIVED'
        elif query.policy == 'ATIS.GURU' and not attempts:
            status = 'ATIS.GURU DISABLED'
        elif query.policy in SPECIFIC and attempts:
            status = attempts[-1][1]
        else:
            status = 'NO USABLE ATIS'
        return Outcome(status, selected, tuple(attempts))
