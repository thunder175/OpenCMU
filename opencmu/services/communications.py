"""Independent provider selections for an authorized simulation launch."""
import asyncio
from dataclasses import dataclass

from .weather.manager import Outcome, Weather
from .weather.models import Settings
from .telex import CALL

CHOICES = {
    'atc': ('legacy', 'local', 'hoppie', 'beyondatc', 'off'),
    'aoc': ('hoppie', 'off', 'pac'),
    'metar': ('legacy', 'beyondatc', 'off'),
    'datis': ('legacy', 'beyondatc', 'off'),
    'taf': ('legacy', 'off'),
}


@dataclass(frozen=True)
class Providers:
    atc: str = 'legacy'
    aoc: str = 'hoppie'
    metar: str = 'legacy'
    datis: str = 'legacy'
    taf: str = 'legacy'

    @classmethod
    def load(cls, settings):
        block = settings.get('communications', {})
        if not isinstance(block, dict):
            block = dict.fromkeys(('atc', 'aoc', 'weather'))
        weather = block.get('weather', {})
        if not isinstance(weather, dict):
            weather = dict.fromkeys(('metar', 'datis', 'taf'))

        def choice(values, name, default):
            value = values.get(name, default)
            return value if value in CHOICES[name] else 'off'

        return cls(choice(block, 'atc', 'legacy'), choice(block, 'aoc', 'hoppie'),
                   choice(weather, 'metar', 'legacy'), choice(weather, 'datis', 'legacy'),
                   choice(weather, 'taf', 'legacy'))

    @property
    def uses_beyondatc(self):
        return 'beyondatc' in (self.atc, self.metar, self.datis)

    @property
    def uses_hoppie(self):
        return (self.atc in ('legacy', 'hoppie') or self.aoc == 'hoppie'
                or 'legacy' in (self.metar, self.datis, self.taf))


class AtisProvider:
    name = 'BEYONDATC'
    real_world = False

    def __init__(self, client):
        self.client = client

    def covers(self, airport):
        return True  # Coverage is reported by the local endpoint.

    async def fetch(self, airport, *, guard):
        return await self.client.weather('atis', airport, guard)


class SelectedWeather:
    """Independent on-demand weather actions using the existing report and history model."""
    def __init__(self, selections, client, link, settings):
        self.sources, self.client, self.link = selections, client, link
        self.task = None
        self.atis = (Weather(Settings.load(settings), (AtisProvider(client),), live=True)
                     if selections.datis == 'beyondatc' else None)

    def source(self, product):
        return getattr(self.sources, 'datis' if product == 'atis' else product)

    @property
    def busy(self):
        return self.task is not None and not self.task.done()

    def submit(self, cdu, product, request):
        if self.source(product) == 'off':
            return 'WEATHER DISABLED'
        flight = cdu.fields['flight']
        if not CALL.fullmatch(flight):
            return 'ENTER CALLSIGN'
        if self.busy:
            return 'WEATHER BUSY'
        airport = request.airport if product == 'atis' else request
        airports = {cdu.fields[key] for key in ('origin', 'destination')} - {''}
        if cdu.fields['origin'] and cdu.fields['destination'] and airport not in airports:
            return 'AIRPORT UNAVAILABLE'
        revision = cdu.flight_revision
        if product == 'atis':
            self.atis.begin(request, (flight, revision))
        self.task = asyncio.get_event_loop().create_task(self.fetch(cdu, flight, revision, product, request))
        self.link.wake()
        return ''

    async def fetch(self, cdu, flight, revision, product, request):
        def current():
            return cdu.fields['flight'] == flight and cdu.flight_revision == revision

        try:
            if product == 'atis':
                result = await self.atis.lookup(request, guard=current)
                if not result.reports and result.attempts:
                    result = Outcome(result.attempts[-1][1], attempts=result.attempts)
            else:
                result = await self.client.weather(product, request, current)
            if current():
                if product == 'atis':
                    self.atis.outcome = result
                elif not result.reports:
                    cdu.notice = result.status
                for report in result.reports:
                    self.link.record('RX', report.provider, 'INFO', report.text, save=False,
                                     weather=report.metadata(), owner=flight)
                if result.reports:
                    self.link.save()
        finally:
            self.link.wake()

    async def close(self):
        if self.busy:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
