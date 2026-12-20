"""Terminal-independent application composition."""
import asyncio
from .cdu import CDU
from ..pages import oceanic
from .configuration import read_settings
from ..pages.flight import FlightPages
from ..profiles.registry import resolve_profile
from ..services.simbrief import SimBrief
from ..services.airline import AirlineProfile, Loadsheet
from ..pages.system import SYSTEM_MENU
from ..pages.telemetry import TELEMETRY
from ..services.telemetry.model import NullTelemetry
from ..services.oooi import Detector, Rules
from ..services.progress import Policy, Progress
from ..services.flight_store import FlightStore
from ..services.hoppie import Link
from ..services.beyondatc import BeyondATC, BeyondATCClient, BeyondATCLink
from ..services.communications import SelectedWeather
from ..services.virtual_atc import DisabledATC, VirtualATC
from ..services.weather.datis import AtisInfo
from ..services.weather.diagnostics import diagnostics_for
from ..services.weather.providers import provider_choices
from ..services.weather.fixtures import FixtureWeather
from ..services.weather.hoppie import HoppieATIS
from ..services.weather.manager import Weather
from ..services.weather.models import Settings, utcnow

class Session:
    def __init__(self, wake, *, link=None, atc_service=None, atc_history=None, structured_requests=False,
                 profile_root=None, flight_factory=SimBrief, airline_override=None, weather_fixture=None,
                 external_weather=None, hardware_status=None, telemetry=None, telemetry_factory=None,
                 record_root=None, lifecycle_owner=None, presentation=None, native_adapter=None,
                 communications=None, beyondatc_client=None, hoppie_enabled=True, batc_history=None, **options):
        self.link = link if link is not None else Link(wake,**options)
        root = profile_root or getattr(self.link, "root", None)
        self.settings = read_settings(root) if root is not None else {}
        self.batc_link = None
        self.selected_weather = None
        if communications is not None:
            self.link.company_enabled = hoppie_enabled and communications.aoc == 'hoppie'
            client = (beyondatc_client or BeyondATCClient()) if communications.uses_beyondatc else None
            if communications.atc == 'beyondatc':
                self.batc_link = BeyondATCLink(wake, client)
                atc_service = BeyondATC(self.batc_link, history_path=batc_history)
            elif communications.atc == 'off':
                atc_service = DisabledATC()
            self.link.poll_enabled = self.link.company_enabled or getattr(atc_service, 'link', None) is self.link
            weather_choices = (communications.metar, communications.datis, communications.taf)
            self.link.connect_enabled = hoppie_enabled and (self.link.poll_enabled or 'legacy' in weather_choices)
            if any(source != 'legacy' for source in weather_choices):
                self.selected_weather = SelectedWeather(communications, client, self.link, self.settings.get('weather'))
        self.flight_store = FlightStore(record_root, self.oooi_changed, journal=getattr(self.link, 'journal_event', None)) if record_root is not None else None
        self.wake = wake
        self.lifecycle_observers = [self.oooi_changed]
        settings = self.settings.get('oooi')
        self.progress = None
        if lifecycle_owner is None:
            self.lifecycle = Detector(self.notify_lifecycle, on_record=self.record_changed, rules=Rules.load(settings), archive=self.flight_store.archive if self.flight_store else None,
                                      journal=getattr(self.link, 'journal_event', None),
                                      enhanced=isinstance(settings, dict) and settings.get('enhanced_diagnostics') is True)
            if self.flight_store:
                self.lifecycle.recover(self.flight_store.record)
                policy = Policy.load(self.settings.get('airline'))
                authorization = settings.get('authorized_recipient') if isinstance(settings, dict) else None
                if isinstance(self.link, Link) and self.link.mode == 'live' and self.link.company_enabled and policy:
                    self.progress = Progress(self.link, self.lifecycle, self.flight_store, policy, authorization)
                    self.link.progress = self.progress
        else:
            self.lifecycle = lifecycle_owner.lifecycle
            self.progress = lifecycle_owner.progress
            lifecycle_owner.lifecycle_observers.append(self.oooi_changed)
        if telemetry_factory is not None and telemetry is None:
            def telemetry_changed():
                provider = getattr(self, 'telemetry', None)
                if provider is not None:
                    self.observe_telemetry()
                cdu = getattr(self, 'cdu', None)
                if cdu is not None and cdu.screen == TELEMETRY and cdu.config.diagnostic_mode:
                    wake()
            telemetry = telemetry_factory(self.settings, telemetry_changed, self.link.journal_event)
        self.telemetry = telemetry if telemetry is not None else NullTelemetry()
        self.flight = FlightPages(flight_factory(root, self.settings.get("simbrief"), wake)) if root is not None else None
        airline = airline_override if airline_override is not None else AirlineProfile.from_settings(self.settings)
        if getattr(self.link, 'company_enabled', True) and airline and airline.has_service('loadsheet') and airline.load_control and airline.loadsheet_request:
            self.link.loadsheet = Loadsheet(airline)
        if isinstance(self.link, Link):
            weather_settings = self.settings.get('weather')
            external = self.link.mode == 'live' if external_weather is None else external_weather
            clock = utcnow
            trace = diagnostics_for(root, weather_settings)
            if not external:
                fixture = weather_fixture or FixtureWeather()
                providers, clock = fixture.providers(), fixture.clock
            else:
                providers = (HoppieATIS(self.link.request, diagnostics=trace), AtisInfo(root))
            self.link.weather = Weather(Settings.load(weather_settings), providers, clock=clock, live=external,
                                        choices=provider_choices(weather_settings) if external else None, diagnostics=trace)
        self.presentation = presentation or resolve_profile(self.settings).profile
        self.cdu = CDU(self.link, flight_pages=self.flight, airline=airline, config_root=root, hardware_status=hardware_status, telemetry=self.telemetry, lifecycle=self.lifecycle,
                       flight_store=lifecycle_owner.flight_store if lifecycle_owner else self.flight_store,
                       recovery_telemetry=lifecycle_owner.telemetry if lifecycle_owner else self.telemetry,
                       progress=self.progress, presentation=self.presentation, native_adapter=native_adapter,
                       selected_weather=self.selected_weather, atc_service=atc_service if atc_service is not None else
                       VirtualATC(atc_history, structured_requests=structured_requests and self.link.mode == 'demo'))

        self.sync_oceanic_leg()

    def sync_oceanic_leg(self):
        service = self.cdu.atc.service
        if getattr(service, 'periodic', None) is not None:
            return service.sync_leg(self.lifecycle.record)
        return False

    def record_changed(self, record):
        if self.progress:
            self.progress.consider(record)
        if self.flight_store:
            self.flight_store.update(record)
        if self.progress:
            self.progress.offer()

    def notify_lifecycle(self):
        for observer in self.lifecycle_observers:
            observer()

    def oooi_changed(self):
        cdu = getattr(self, 'cdu', None)
        if cdu is None:
            return
        leg_changed = self.sync_oceanic_leg()
        if cdu.screen == 'FLIGHT LOG' or (leg_changed and cdu.mode == 1):
            self.wake()

    def observe_telemetry(self):
        provider = self.telemetry
        snapshot = provider.snapshot()
        self.lifecycle.observe(snapshot, getattr(provider, 'landing_window', None))
        self.update_oceanic(snapshot)

    def update_oceanic(self, snapshot=None):
        cdu = getattr(self, 'cdu', None)
        if cdu is None:
            return
        service = cdu.atc.service
        if getattr(service, 'oceanic_pending', False):
            service.update_oceanic(snapshot or cdu.telemetry.snapshot())
        if cdu.mode == 1 and cdu.atc.screen in oceanic.SCREENS:
            self.wake()

    async def run_links(self):
        if self.batc_link is None:
            await self.link.run()
            return
        tasks = [asyncio.create_task(link.run()) for link in (self.link, self.batc_link)]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def close(self):
        if self.selected_weather:
            await self.selected_weather.close()
        lab = getattr(self.cdu.atc.service, 'periodic', None)
        if lab:
            lab.reset()
            self.cdu.atc.service.cancel_position()
        if self.flight_store:
            await self.flight_store.close()

    def key(self,code):
        self.cdu.key(code)

    def select(self,mode):
        self.cdu.select(mode)

    def menu(self):
        self.select(SYSTEM_MENU)
        # MENU from settings or link-status always returns to system root.
        self.cdu.config.discard()
        self.cdu.screen = 'SYSTEM MENU'
        self.cdu.stack = []
        self.cdu.scratch = self.cdu.notice = ''
        self.cdu.confirm = None
        self.cdu.page = self.cdu.detail = 0
        self.cdu.selected = None
        self.cdu.list_snapshot = []

    def config(self):
        self.menu()
        self.key(10)

    def render(self):
        return self.cdu.render()

    @property
    def msg(self):
        return bool(self.cdu.unread() or self.cdu.atc.service.unread)
