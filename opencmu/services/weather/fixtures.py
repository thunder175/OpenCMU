"""Original offline bulletins exercising the production weather manager."""
from datetime import timedelta

from .models import Report, Result, Station, utcnow

SCENARIOS = {
    'VATSIM ATIS available': 'vatsim',
    'VATSIM no data / real-world fallback': 'fallback',
    'VATSIM timeout': 'timeout',
    'VATSIM ambiguous stations': 'ambiguous',
    'Combined D-ATIS': 'combined',
    'Separate arrival and departure': 'split',
    'Requested type unavailable': 'arrival',
    'Unsupported airport': 'unsupported',
    'Invalid provider response': 'malformed',
    'Stale reports': 'stale',
    'Unknown report age': 'unknown',
    'Both providers unavailable': 'none',
    'International multi-provider fallback': 'international',
}


class FixtureWeather:
    def __init__(self, *, clock=utcnow):
        self.clock = clock
        self.scenario = 'vatsim'

    def providers(self):
        return (FixtureProvider(self, 'VATSIM'), FixtureProvider(self, 'ATIS.INFO', ('KJFK', 'KORD')),
                FixtureProvider(self, 'ATIS.GURU', ('EGLL', 'EDDF', 'KJFK')))


class FixtureProvider:
    def __init__(self, source, name, coverage=()):
        self.source, self.name = source, name
        self.coverage = coverage
        self.real_world = name != 'VATSIM'

    def covers(self, airport):
        if self.source.scenario == 'unsupported':
            return False
        return not self.real_world or airport in self.coverage

    async def fetch(self, airport, *, guard=None):
        scenario = self.source.scenario
        if self.name == 'VATSIM':
            if scenario == 'ambiguous':
                return Result('AMBIGUOUS', stations=(Station(airport + '_ATIS'), Station(airport + '_A'), Station(airport + '_D')))
            if scenario == 'vatsim':
                return self.reports(airport, ('COMBINED',))
            return Result({'timeout': 'TIMEOUT'}.get(scenario, 'NO DATA'))
        if scenario in ('none', 'vatsim'):
            return Result('NO DATA')
        if scenario == 'malformed':
            return Result('MALFORMED')
        if scenario == 'international' and self.name == 'ATIS.INFO':
            return Result('NO DATA')
        if scenario == 'arrival':
            return self.reports(airport, ('ARRIVAL',))
        if scenario == 'split':
            return self.reports(airport, ('ARRIVAL', 'DEPARTURE'))
        return self.reports(airport, ('COMBINED',), 150 if scenario == 'stale' else None if scenario == 'unknown' else 12)

    async def fetch_station(self, airport, station, *, guard=None):
        if self.name != 'VATSIM' or station.airport != airport:
            return Result('MALFORMED')
        if guard and not guard():
            return Result('CANCELLED')
        if self.source.scenario != 'ambiguous':
            return Result('NO DATA')
        if station.kind != 'UNSPECIFIED':
            return Result('AMBIGUOUS', stations=(Station(airport + '_ATIS'),))
        return self.reports(airport, ('COMBINED',), age=None, station=station.ident)

    def reports(self, airport, kinds, age=12, station=''):
        now = self.source.clock()
        issued = now - timedelta(minutes=age) if age is not None else None
        return Result('OK', tuple(
            Report(self.name, airport, kind, f'{airport} {kind} ATIS SIMULATION FIXTURE\n'
                   'TEST BULLETIN ONLY', now, issued_at=issued, received_at=now-timedelta(minutes=2),
                   code='F', real_world=self.real_world, synthetic=True, station=station)
            for kind in kinds
        ))
