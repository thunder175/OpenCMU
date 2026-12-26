"""Terminal-independent application composition."""
import asyncio
from .cdu import CDU
from ..pages import oceanic
from .configuration import read_settings
from ..pages.atc import ATCPages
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
from ..services.pac import PAC, PACClient
from ..services.va_reporting import ReportingProvider
from ..services.beyondatc import BeyondATC, BeyondATCClient, BeyondATCLink
from ..services.communications import SelectedWeather
from ..services.live_atc import LiveATC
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
                 communications=None, beyondatc_client=None, hoppie_enabled=True, batc_history=None,
                 hoppie_history=None, legacy_hoppie=None, **options):
        self.link = link if link is not None else Link(wake,**options)
        root = profile_root or getattr(self.link, "root", None)
        self.settings = read_settings(root) if root is not None else {}
        self.wake = wake
        self.communications = communications
        self.hoppie_enabled = hoppie_enabled
        self.legacy_hoppie = isinstance(atc_service, LiveATC) if legacy_hoppie is None else legacy_hoppie
        self.hoppie_history, self.batc_history = hoppie_history, batc_history
        self.batc_client = beyondatc_client
        self.batc_link = None
        self.batc_ready = asyncio.Event()
        self.selected_weather = None
        local_atc = VirtualATC(atc_history, structured_requests=structured_requests and self.link.mode == 'demo')
        self.atc_services = {'local': local_atc}
        if communications is not None:
            if isinstance(atc_service, LiveATC):
                self.atc_services['hoppie'] = atc_service
            self.link.company_enabled = hoppie_enabled and communications.aoc == 'hoppie'
            atc_service = self.select_atc(communications.atc)
            self.apply_link_policy(communications, atc_service)
            self.selected_weather = self.create_weather(communications)
        self.flight_store = FlightStore(record_root, self.oooi_changed, journal=getattr(self.link, 'journal_event', None)) if record_root is not None else None
        self.lifecycle_observers = [self.oooi_changed]
        settings = self.settings.get('oooi')
        self.progress = None
        self.company_progress = None
        if lifecycle_owner is None:
            self.lifecycle = Detector(self.notify_lifecycle, on_record=self.record_changed, rules=Rules.load(settings), archive=self.flight_store.archive if self.flight_store else None,
                                      journal=getattr(self.link, 'journal_event', None),
                                      enhanced=isinstance(settings, dict) and settings.get('enhanced_diagnostics') is True)
            if self.flight_store:
                self.lifecycle.recover(self.flight_store.record)
                policy = Policy.load(self.settings.get('airline'))
                authorization = settings.get('authorized_recipient') if isinstance(settings, dict) else None
                if isinstance(self.link, Link) and self.link.mode == 'live' and policy:
                    self.company_progress = Progress(self.link, self.lifecycle, self.flight_store, policy, authorization)
                    if self.link.company_enabled:
                        self.progress = self.link.progress = self.company_progress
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
        self.va: ReportingProvider | None = None
        self.pac_config_error = ''
        self.pac_settings = self.settings.get('va_reporting')
        if lifecycle_owner is not None:
            self.va = lifecycle_owner.va
        elif communications is not None and isinstance(self.pac_settings, dict) and self.pac_settings.get('server'):
            try:
                self.va = PAC(PACClient(self.pac_settings['server'], root), wake)
            except ValueError as error:
                self.pac_config_error = str(error)
        self.owns_va = lifecycle_owner is None
        self.flight = FlightPages(flight_factory(root, self.settings.get("simbrief"), wake)) if root is not None else None
        airline = airline_override if airline_override is not None else AirlineProfile.from_settings(self.settings)
        self.company_loadsheet = None
        if airline and airline.has_service('loadsheet') and airline.load_control and airline.loadsheet_request:
            self.company_loadsheet = Loadsheet(airline)
            if getattr(self.link, 'company_enabled', True):
                self.link.loadsheet = self.company_loadsheet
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
                       selected_weather=self.selected_weather, atc_service=atc_service or local_atc,
                       communications=self)

        self.sync_oceanic_leg()

    def beyondatc_client(self):
        if self.batc_client is None:
            self.batc_client = BeyondATCClient()
        return self.batc_client

    @property
    def pac_reporting_selected(self):
        return isinstance(self.pac_settings, dict) and self.pac_settings.get('provider') == 'pac'

    @property
    def pac_company_selected(self):
        return self.communications is not None and self.communications.aoc == 'pac'

    @property
    def pac_available(self):
        return (self.va is not None and (self.pac_reporting_selected or self.pac_company_selected))

    def select_atc(self, choice):
        if choice == 'legacy':
            choice = 'hoppie' if self.legacy_hoppie else 'local'
        if choice == 'hoppie' and not self.hoppie_enabled:
            choice = 'off'
        if choice not in self.atc_services:
            if choice == 'hoppie':
                self.atc_services[choice] = LiveATC(self.link, history_path=self.hoppie_history)
            elif choice == 'beyondatc':
                config = self.settings.get('beyondatc')
                seconds = config.get('poll_seconds', 5) if isinstance(config, dict) else 5
                self.batc_link = BeyondATCLink(self.wake, self.beyondatc_client(), poll_seconds=seconds)
                service = BeyondATC(self.batc_link, history_path=self.batc_history)
                service.flight_fields = lambda: self.cdu.fields
                self.atc_services[choice] = service
                self.batc_ready.set()
            else:
                self.atc_services[choice] = DisabledATC()
        service = self.atc_services[choice]
        self.link.cpdlc_handler = service if choice == 'hoppie' else None
        return service

    def create_weather(self, choices):
        if (choices.metar, choices.datis, choices.taf) == ('legacy', 'legacy', 'legacy'):
            return None
        client = self.beyondatc_client() if choices.uses_beyondatc else None
        return SelectedWeather(choices, client, self.link, self.settings.get('weather'))

    def apply_link_policy(self, choices, atc):
        self.link.set_poll_enabled(self.link.company_enabled or getattr(atc, 'link', None) is self.link)
        legacy_weather = 'legacy' in (choices.metar, choices.datis, choices.taf)
        self.link.connect_enabled = self.hoppie_enabled and (self.link.poll_enabled or legacy_weather)

    def provider_change_block(self, choices):
        old = self.communications
        if old is None or old == choices:
            return ''
        atc = self.cdu.atc.service
        if isinstance(atc, LiveATC) and (atc.locked or atc.inflight):
            return 'END ATC SESSION FIRST'
        if old.atc != choices.atc and (atc.active or (self.batc_link is not None
                and getattr(atc, 'link', None) is self.batc_link and (self.batc_link.active or self.batc_link.busy))):
            return 'DISCONNECT ATC FIRST'
        if old.aoc != choices.aoc and self.link.company_enabled and (self.link.active or self.link.busy):
            return 'DISCONNECT AOC FIRST'
        if any(getattr(old, item) != getattr(choices, item) for item in ('metar', 'datis', 'taf')):
            if self.link.weather_pending or (self.selected_weather and self.selected_weather.busy):
                return 'WEATHER BUSY'
        return ''

    def apply_providers(self, choices):
        old = self.communications
        if old is None:
            return
        if old.atc != choices.atc:
            atc = self.select_atc(choices.atc)
            if atc is not self.cdu.atc.service:
                self.cdu.atc = ATCPages(service=atc, layout=self.presentation.atc)
                self.sync_oceanic_leg()
        if old.aoc != choices.aoc:
            enabled = self.hoppie_enabled and choices.aoc == 'hoppie'
            self.link.company_enabled = enabled
            self.link.loadsheet = self.company_loadsheet if enabled else None
            self.progress = self.link.progress = self.company_progress if enabled else None
            self.cdu.progress = self.progress
            if self.cdu.flight_log:
                self.cdu.flight_log.progress = self.progress
        if any(getattr(old, item) != getattr(choices, item) for item in ('metar', 'datis', 'taf')):
            self.selected_weather = self.cdu.selected_weather = self.create_weather(choices)
            if old.datis != choices.datis:
                self.link.weather.reset()
                self.cdu.atis.reset()
        self.communications = choices
        if self.owns_va and self.va and not self.pac_available:
            self.va.disconnect()
        self.apply_link_policy(choices, self.cdu.atc.service)
        self.wake()

    def sync_oceanic_leg(self):
        record = self.lifecycle.record
        routes = getattr(self.telemetry, 'routes', None)
        if routes is not None:
            routes.bind_leg(record.identifier if record and not record.complete and 'IN' not in record.events else None)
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
            service.update_oceanic(snapshot or cdu.telemetry.snapshot(), getattr(cdu.telemetry, 'routes', None))
        if cdu.mode == 1 and cdu.atc.screen in oceanic.SCREENS:
            self.wake()

    async def run_links(self):
        if self.communications is None:
            await self.link.run()
            return
        tasks = [asyncio.create_task(self.link.run()), asyncio.create_task(self.run_batc())]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run_batc(self):
        await self.batc_ready.wait()
        await self.batc_link.run()

    async def close(self):
        if self.owns_va and self.va:
            await self.va.close()
        if self.selected_weather:
            await self.selected_weather.close()
        lab = getattr(self.cdu.atc.service, 'periodic', None)
        if lab:
            lab.reset()
            self.cdu.atc.service.cancel_position()
        if self.flight_store:
            await self.flight_store.close()
        for service in self.atc_services.values():
            if isinstance(service, LiveATC):
                await service.flush_history()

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
