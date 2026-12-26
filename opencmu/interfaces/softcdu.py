"""OpenCMU SoftCDU desktop adapter. Offline default; explicit live opt-in."""
import asyncio
import argparse
import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, font, simpledialog, messagebox
import webbrowser
from pathlib import Path
from ..core.keys import CHARS
from .maintenance import open_flight_history, open_maintenance
from .profile_dialog import open_profile_dialog
from ..core.configuration import (ROOT, initialize_settings, read_settings, resolve_credential, save_hoppie_code,
                                  save_settings_section, settings_snapshot)
from ..core.session import Session
from ..services.hoppie import Link
from .. import __version__
from ..aircraft.flightfactor_menu import enhance, synthetic_menu
from ..aircraft.xplane import XPlaneTelemetry, configure_telemetry
from ..pages.telemetry import TELEMETRY
from ..services.telemetry.fixtures import FLIGHT_STATES, SCENARIOS as TELEMETRY_SCENARIOS
from ..display.renderer import Frame
from ..pages.system import SYSTEM_MENU
from .development import ACTIONS, DevelopmentLab, disabled_flight, fixture_airline, fixture_flight
from ..services.weather.fixtures import SCENARIOS as WEATHER_SCENARIOS
from .startup import CONFIG, LAB, LIVE, PREVIEW, STANDALONE, Launch, choose_startup
from ..services.communications import Providers
from ..services.pac import server_origin


CDU_COLORS = {
    'g': '#68df86', 'a': '#ffbf62', 'w': '#e7ede7', 'r': '#f76d67',
    'c': '#72d6e5', 'm': '#e3a0ed', 'y': '#efdc73', 'o': '#75a7e5',
    'e': '#929b95', 'k': '#c5b98e',
}


def blocked_exchange(*args, **kwargs):
    raise RuntimeError('Network disabled in desktop emulator')


def open_config_directory(root):
    folder = Path(root).resolve()
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    if os.name == 'nt':
        os.startfile(str(folder))
    else:
        command = 'open' if sys.platform == 'darwin' else 'xdg-open'
        subprocess.Popen([command, str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class DemoLink(Link):
    async def request(self, kind, peer='SERVER', packet='', *, guard=None):
        if self.mode != 'demo':
            raise RuntimeError('Network disabled in desktop emulator')
        return await super().request(kind, peer, packet, guard=guard)


class Emulator:
    def __init__(self, root, loop, path, live=False, credential=None, exchange=None, integrated_preview=False, atc_history=None, mock_atc=False, protocol_lab=False, profile_root=None,
                 development=None, dev_airline=None, configuration_only=False, restart=None, journal=True, telemetry=None, standalone_offline=False,
                 hoppie_enabled=True, beyondatc_client=None):
        if (mock_atc or protocol_lab) and (live or atc_history) or (mock_atc and protocol_lab): raise ValueError('Mock ATC is offline and temporary only')
        if live and (development or configuration_only):
            raise ValueError('Offline modes cannot use a live exchange')
        if standalone_offline and (live or development or configuration_only or integrated_preview
                                   or mock_atc or protocol_lab):
            raise ValueError('Standalone Offline uses only local simulator telemetry')
        self.root, self.loop = root, loop
        self.settings_root = profile_root or path
        self.lab = DevelopmentLab(development, path, self.wake) if development else None
        self.restart = restart
        self.reset_allowed = not atc_history
        self.dirty = True
        self.closed = False
        self.live = live
        self.integrated_preview = integrated_preview
        self.native_page = 'MENU'
        self.native_frame = synthetic_menu()
        self.overlay = None
        self.frame = None
        self.cells = []
        self.glyphs = {}
        self.msg_lit = None
        if self.lab and self.lab.link is not None:
            self.link = self.lab.link
        elif live:
            options = {'exchange': exchange} if exchange is not None else {}
            self.link = Link(self.wake, root=path, credential=credential,
                             recipient_root=self.settings_root,
                             journal_root=(profile_root or path) if journal else None, **options)
            self.link.mode = 'live'
        else:
            self.link = DemoLink(self.wake, root=path, exchange=blocked_exchange)
            self.link.mode = 'demo'
        from ..services.mock_atc import MockNetworkATC
        from ..services.cpdlc_lab import ProtocolLabATC
        service = None
        providers = Providers.load(read_settings(self.settings_root)) if live else None
        if self.lab:
            service = self.lab.make_protocol_lab(self.link)
        elif protocol_lab:
            service = ProtocolLabATC(other_records=self.link.receive, structured_requests=True)
        elif mock_atc:
            service = MockNetworkATC(structured_requests=True)
        options = {}
        if self.lab:
            telemetry = self.lab.telemetry
        native_factory = (configure_telemetry if (live or configuration_only or standalone_offline)
                          and not (self.lab or integrated_preview or mock_atc or protocol_lab) else None)
        if not live:
            options['flight_factory'] = fixture_flight(path) if self.lab else disabled_flight(path)
        if self.lab:
            options['airline_override'] = fixture_airline(dev_airline)
        self.session = Session(self.wake, link=self.link, atc_history=atc_history,
                               atc_service=service, structured_requests=not live, telemetry=telemetry,
                               telemetry_factory=native_factory,
                               profile_root=profile_root or path, external_weather=live,
                               communications=providers, hoppie_enabled=hoppie_enabled,
                               legacy_hoppie=live, hoppie_history=self.settings_root / 'cpdlc_softcdu_history.json',
                               beyondatc_client=beyondatc_client, batc_history=self.settings_root / 'cpdlc_beyondatc_history.json',
                               record_root=(profile_root or path) if live or standalone_offline else None,
                               weather_fixture=self.lab.weather_fixture if self.lab else None, **options)
        if self.lab:
            self.lab.bind(self.session)
        self.cdu = self.session.cdu
        self.session.config() if configuration_only else self.session.menu()
        if integrated_preview:
            self.session.select(0)
        self.task = loop.create_task(self.session.run_links())
        provider = self.session.telemetry
        self.telemetry_task = loop.create_task(provider.run()) if isinstance(provider, XPlaneTelemetry) else None
        profile = ('LIVE SIMULATION' if live else self.lab.transport if self.lab else
                   'CPDLC LAB' if protocol_lab else 'MOCK ATC' if mock_atc else
                   'LOCAL SIMULATOR' if standalone_offline else 'OFFLINE')
        self.profile = profile
        mode = 'LIVE' if live else 'OFFLINE CONFIG' if configuration_only else 'OFFLINE'
        preview = ' | SYNTHETIC FF PREVIEW' if integrated_preview else ''
        root.title(f'OpenCMU SoftCDU {__version__} | {mode} | {profile}{preview}')
        self.desktop_menu()
        root.configure(bg='#59574e')
        root.resizable(False, False)
        self.large = font.Font(family='Consolas', size=16)
        if 'Consolas' not in font.families():
            self.large.configure(family='DejaVu Sans Mono')
        self.small = font.Font(family=self.large.actual('family'), size=11)
        self.cw = max(14,self.large.measure('M')+2)
        self.rh = 23
        self.canvas = tk.Canvas(root, width=24*self.cw+16, height=14*self.rh+12,
                                background='#07120c', highlightthickness=3, highlightbackground='#343831')
        self.canvas.grid(row=1,column=1,padx=8,pady=4)
        header = tk.Frame(root,bg='#59574e')
        header.grid(row=0,column=0,columnspan=3,sticky='ew',padx=12,pady=8)
        tk.Label(header,text='OPENCMU  /  SOFTCDU',fg='#f5f1e7',bg='#59574e',font=('TkDefaultFont',12,'bold')).pack(side='left')
        self.msg = tk.Label(header,text='MSG',bg='#252921',fg='#73776a',width=5,font=('TkDefaultFont',12,'bold'))
        self.msg.pack(side='right')
        for side,col in [('L',0),('R',2)]:
            frame=tk.Frame(root,bg='#59574e',height=14*self.rh+18,width=49)
            frame.grid(row=1,column=col,sticky='n',padx=4,pady=4)
            frame.grid_propagate(False)
            for i in range(6):
                code=i+1+(6 if side=='R' else 0)
                self.button(frame,f'{i+1}{side}',lambda c=code:self.key(c),width=4).place(x=3,y=9+(2*i+2)*self.rh-13)
        controls=tk.Frame(root,bg='#59574e')
        controls.grid(row=2,column=0,columnspan=3,pady=(5,4))
        for label,fn in [('MENU',self.menu),('ATC',lambda:self.mode(1)),('FMC COMM',lambda:self.mode(2)),('PREV PAGE',lambda:self.key(28)),('NEXT PAGE',lambda:self.key(29))]:
            self.button(controls,label,fn,width=9).pack(side='left',padx=2)
        keys=tk.Frame(root,bg='#59574e'); keys.grid(row=3,column=0,columnspan=3,padx=10,pady=5)
        numbers=tk.Frame(keys,bg='#59574e'); numbers.pack(side='left',anchor='n',padx=(0,10))
        for i,(label,code) in enumerate([(str(i),29+i) for i in range(1,10)]+[('.',39),('0',40),('+/-',41)]):
            self.button(numbers,label,lambda c=code:self.key(c),width=4).grid(row=i//3,column=i%3,padx=2,pady=2)
        letters=tk.Frame(keys,bg='#59574e'); letters.pack(side='left')
        for i,(label,code) in enumerate(list(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ',range(42,68)))+[('SP',68),('DEL',69),('/',70),('CLR',71)]):
            self.button(letters,label,lambda c=code:self.key(c),width=4).grid(row=i//5,column=i%5,padx=2,pady=2)
        footer=tk.Frame(root,bg='#59574e'); footer.grid(row=4,column=0,columnspan=3,padx=10,pady=7,sticky='ew')
        if not live and not configuration_only:
            self.button(footer,'INJECT DEMO MSG',self.inject,width=18).pack(side='left')
        elif live:
            tk.Label(footer,text='LIVE SIMULATION',fg='#ffcf78',bg='#59574e',font=('TkDefaultFont',10,'bold')).pack(side='left')
        tk.Label(footer,text=mode+'  |  F1-F6: LSK L  |  Shift+F1-F6: RSK',fg='#f5f1e7',bg='#59574e',font=('TkDefaultFont',9)).pack(side='right')
        root.bind('<KeyPress>',self.keyboard)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.next_oceanic = 0
        self.tick()

    def desktop_menu(self):
        menu = tk.Menu(self.root)
        session = tk.Menu(menu, tearoff=False)
        if self.restart:
            session.add_command(label='Back to startup selector', command=lambda: self.restart('selector'))
        session.add_command(label='Open configuration folder', command=self.open_settings)
        if not self.live and not self.lab:
            session.add_command(label='Avionics presentation',
                                command=lambda: open_profile_dialog(self.root, self.settings_root, self.cdu))
        session.add_command(label='Flight history', command=lambda: open_flight_history(self.root, self.settings_root))
        if not self.live and not self.lab:
            session.add_command(label='Installation maintenance',
                                command=lambda: open_maintenance(self.root, self.settings_root))
        if not self.lab and not self.live:
            session.add_command(label='Set private Hoppie code', command=self.configure_hoppie)
            session.add_command(label='Configure simulator telemetry', command=self.configure_telemetry)
            session.add_command(label='Configure PAC reporting', command=self.configure_pac)
        if self.live and (self.session.va or self.session.pac_reporting_selected or self.session.pac_company_selected):
            session.add_command(label='Connect to PAC', command=self.connect_pac)
            session.add_command(label='Disconnect from PAC', command=self.disconnect_pac)
        session.add_command(label='Export sanitized diagnostic summary', command=self.export_diagnostics)
        session.add_command(label='Close', command=self.close)
        menu.add_cascade(label='Session', menu=session)
        if self.lab:
            scenarios = tk.Menu(menu, tearoff=False)
            actions = list(ACTIONS.items())
            for group, items in (('Flight and airline', actions[:8]), ('ATC', actions[8:])):
                submenu = tk.Menu(scenarios, tearoff=False)
                for label, action in items:
                    submenu.add_command(label=label, command=lambda method=action: self.scenario(method))
                scenarios.add_cascade(label=group, menu=submenu)
            weather = tk.Menu(scenarios, tearoff=False)
            for label, scenario in WEATHER_SCENARIOS.items():
                weather.add_command(label=label, command=lambda chosen=scenario: self.weather_scenario(chosen))
            scenarios.add_cascade(label='Weather fixtures', menu=weather)
            for label, choices in (('Flight telemetry', FLIGHT_STATES),
                                   ('Telemetry edge cases', TELEMETRY_SCENARIOS[len(FLIGHT_STATES):])):
                telemetry = tk.Menu(scenarios, tearoff=False)
                for scenario in choices:
                    telemetry.add_command(label=scenario, command=lambda name=scenario: self.telemetry_scenario(name))
                scenarios.add_cascade(label=label, menu=telemetry)
            scenarios.add_command(label='Diagnostics', command=lambda: self.scenario('diagnostics'))
            if self.restart and self.reset_allowed:
                scenarios.add_command(label='Reset synthetic session', command=lambda: self.restart('reset'))
            menu.add_cascade(label='Development', menu=scenarios)
        docs = tk.Menu(menu, tearoff=False)
        base = Path(__file__).resolve().parents[2]
        for path in (base/'docs'/'opencmu-page-atlas.html', base/'dist'/'opencmu-page-atlas.html'):
            if path.is_file():
                docs.add_command(label='Open offline page atlas', command=lambda file=path: webbrowser.open(file.as_uri()))
                break
        else:
            docs.add_command(label='Offline page atlas unavailable', state='disabled')
        menu.add_cascade(label='Documentation', menu=docs)
        self.root.configure(menu=menu)

    def configure_hoppie(self):
        value = simpledialog.askstring('Private Hoppie code', 'Enter the code to save for Hoppie connections.',
                                       show='*', parent=self.root)
        if value is not None:
            try:
                save_hoppie_code(self.settings_root, value)
            except (OSError, ValueError):
                messagebox.showerror('Hoppie settings', 'The private credential could not be saved.',
                                     parent=self.root)

    def configure_telemetry(self):
        try:
            raw, settings = settings_snapshot(self.settings_root)
            previous = settings.get('telemetry', {})
            if not isinstance(previous, dict):
                raise ValueError('Check telemetry settings')
            enabled = messagebox.askyesnocancel('Simulator telemetry', 'Enable read-only X-Plane telemetry?',
                                                parent=self.root)
            if enabled is None:
                return
            landing = False
            if enabled:
                landing = messagebox.askyesnocancel('Landing observations',
                                                    'Enable optional landing observations?', parent=self.root)
                if landing is None:
                    return
            save_settings_section(self.settings_root, raw, 'telemetry', {'enabled': enabled,
                                                                         'landing_capture': landing})
            messagebox.showinfo('Simulator telemetry', 'Saved. Restart OpenCMU to apply.',
                                parent=self.root)
        except (OSError, ValueError):
            messagebox.showerror('Simulator telemetry', 'Telemetry settings could not be saved.',
                                 parent=self.root)

    def configure_pac(self):
        try:
            raw, settings = settings_snapshot(self.settings_root)
            previous = settings.get('va_reporting', {})
            if not isinstance(previous, dict):
                raise ValueError('CHECK VA REPORTING CONFIG')
            enabled = messagebox.askyesnocancel('PAC flight reporting',
                                                'Enable the PAC flight reporting provider?', parent=self.root)
            if enabled is None:
                return
            values = {'provider': 'pac' if enabled else 'off'}
            if enabled:
                address = simpledialog.askstring('PAC server', 'Enter your PAC server origin:',
                                                 initialvalue=previous.get('server', ''), parent=self.root)
                if address is None:
                    return
                values['server'] = server_origin(address.strip())
            save_settings_section(self.settings_root, raw, 'va_reporting', values)
            messagebox.showinfo('PAC reporting', 'Saved. Restart OpenCMU to apply.', parent=self.root)
        except (OSError, ValueError) as error:
            messagebox.showerror('PAC reporting', str(error) if isinstance(error, ValueError)
                                 else 'PAC settings could not be saved.', parent=self.root)

    def connect_pac(self):
        if not self.session.pac_available:
            messagebox.showerror('PAC sign-in', self.session.pac_config_error or 'Set the PAC server in Configuration.',
                                 parent=self.root)
            return
        provider = self.session.va
        if provider.busy:
            return
        pilot = simpledialog.askstring('PAC sign-in', f'Pilot ID for {provider.client.server}:', parent=self.root)
        if not pilot:
            return
        password = simpledialog.askstring('PAC sign-in', 'PAC password:', show='*', parent=self.root)
        if password:
            reason = provider.connect(pilot, password)
            if reason:
                messagebox.showerror('PAC sign-in', reason, parent=self.root)

    def disconnect_pac(self):
        if self.session.va:
            self.session.va.disconnect()

    def diagnostic_summary(self):
        snapshot = self.session.telemetry.snapshot()
        store = self.session.flight_store
        return {'version': __version__, 'live_mode': self.live, 'connected': bool(self.link.active),
                'telemetry_state': snapshot.state.value, 'supported_fields': snapshot.supported_count,
                'unavailable_fields': snapshot.unavailable_count, 'record_storage': store.status if store else 'OFF'}

    def export_diagnostics(self):
        target = filedialog.asksaveasfilename(parent=self.root, defaultextension='.json',
                                             initialfile='opencmu-diagnostics.json')
        if target:
            try:
                Path(target).write_text(json.dumps(self.diagnostic_summary(), indent=2) + '\n', encoding='utf-8')
            except OSError:
                messagebox.showerror('Diagnostic summary', 'The summary could not be saved.', parent=self.root)

    def open_settings(self):
        try:
            open_config_directory(self.settings_root)
        except OSError:
            messagebox.showerror('Configuration folder', 'Could not open the active configuration folder.',
                                 parent=self.root)

    def telemetry_scenario(self, scenario):
        if self.lab and not self.live:
            self.lab.telemetry.choose(scenario)
            self.session.observe_telemetry()
            self.session.config()
            self.session.key(5)
            self.cdu.go(TELEMETRY)
            self.draw()

    def weather_scenario(self, scenario):
        if self.lab and not self.live:
            messagebox.showinfo('Offline weather fixture', self.lab.weather_scenario(scenario),
                                parent=self.root)
            self.draw()

    def scenario(self, action):
        if not self.lab or self.live:
            return
        result = getattr(self.lab, action)()
        self.draw()
        messagebox.showinfo('Offline scenario', result, parent=self.root)

    def button(self,parent,label,fn,width):
        return tk.Button(parent,text=label,command=fn,width=width,bg='#252824',fg='#eae9e0',activebackground='#4c574a',activeforeground='white',font=('TkDefaultFont',10,'bold'),relief='raised',bd=2,takefocus=False)

    def wake(self): self.dirty=True
    def menu(self):
        if self.integrated_preview:
            self.native_page = 'MENU'
            self.session.select(0)
        else:
            self.session.menu()
        self.draw()

    def key(self,code):
        if self.integrated_preview and self.cdu.mode==0:
            if self.native_page=='MENU' and self.overlay:
                route=self.overlay.route(code,self.native_frame)
                if route=='acars': self.session.select(2)
                elif route=='atc': self.session.select(1)
                elif route=='config': self.session.config()
                elif route=='native' and code in (1,11):
                    self.native_page='FMC' if code==1 else 'SETTINGS'
        else:
            self.session.key(code)
            if self.integrated_preview and self.cdu.mode == SYSTEM_MENU and self.cdu.screen == 'SYSTEM MENU':
                self.session.select(0)
        self.draw()
    def mode(self,mode): self.session.select(mode); self.draw()
    def inject(self):
        if self.live: return
        if not self.link.active or self.link.busy:
            self.cdu.notice='CONNECT DEMO FIRST'
        else:
            self.link.record('RX','DEMO','TELEX','EMULATOR TEST MESSAGE. NO EXTERNAL NETWORK TRAFFIC.\nPLEASE REVIEW ALL PAGES.')
        self.draw()

    def keyboard(self,event):
        k=event.keysym
        if k in ('Prior','Next','BackSpace','Delete','Return'):
            self.key({'Prior':28,'Next':29,'BackSpace':71,'Delete':69,'Return':25}[k]); return 'break'
        if k.startswith('F') and k[1:].isdigit() and 1<=int(k[1:])<=6:
            self.key(int(k[1:])+(6 if event.state&1 else 0)); return 'break'
        char=event.char.upper()
        if char in ('+','-'): self.key(41); return 'break'
        for code,value in CHARS.items():
            if char==value: self.key(code); return 'break'

    def draw(self):
        if self.integrated_preview and self.cdu.mode==0:
            if self.native_page=='MENU':
                self.overlay=enhance(self.native_frame)
                raw=self.overlay.display
            else:
                self.overlay=None
                f=Frame(); f.heading(self.native_page)
                f.center(6,'NATIVE PAGE NOT EMULATED',1)
                f.center(8,'PRESS MENU TO RETURN',1)
                raw=f.encode()
        else:
            raw=self.session.render()
        if raw != self.frame:
            cells = json.loads(raw)['Data']
            for i, cell in enumerate(cells):
                if i < len(self.cells) and cell == self.cells[i]:
                    continue
                glyph = self.glyphs.get(i)
                if not cell:
                    if glyph is not None:
                        self.canvas.itemconfigure(glyph, state='hidden')
                    continue
                char, color, size = cell[:3]
                style = dict(text=char, fill=CDU_COLORS.get(color, CDU_COLORS['g']),
                             font=self.small if size else self.large)
                if glyph is None:
                    self.glyphs[i] = self.canvas.create_text(
                        8 + (i % 24 + .5) * self.cw, 6 + (i // 24 + .5) * self.rh, **style)
                else:
                    self.canvas.itemconfigure(glyph, state='normal', **style)
            self.frame, self.cells = raw, cells
        lit = self.session.msg
        if lit != self.msg_lit:
            self.msg.configure(fg='#ffc45b' if lit else '#73776a')
            self.msg_lit = lit
        self.dirty=False

    def tick(self):
        if self.closed: return
        self.loop.call_soon(self.loop.stop); self.loop.run_forever()
        if self.loop.time() >= self.next_oceanic:
            self.next_oceanic = self.loop.time() + 1
            self.session.update_oceanic()
        if self.dirty: self.draw()
        self.timer = self.root.after(20,self.tick)

    def close(self):
        self.closed=True
        self.root.after_cancel(self.timer)
        tasks = [task for task in (self.task, self.telemetry_task, self.session.flight.simbrief.task) if task]
        for task in tasks:
            task.cancel()
        self.loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
        self.loop.run_until_complete(self.session.close())
        self.root.destroy()


def parse_startup(argv=None):
    parser = argparse.ArgumentParser(description='OpenCMU SoftCDU (flight simulation only)')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--standalone-offline', action='store_true', help='Record flights from local simulator telemetry')
    modes.add_argument('--live', action='store_true', help='Request live simulation for this launch')
    modes.add_argument('--preview-integrated', action='store_true', help='Offline synthetic native MENU')
    modes.add_argument('--configuration', action='store_true', help='Open shared CDU CONFIG offline')
    modes.add_argument('--development-lab', action='store_true', help='Start the offline Development Lab')
    modes.add_argument('--offline', action='store_true', help='Start the offline local ATC profile')
    offline = parser.add_mutually_exclusive_group()
    offline.add_argument('--mock-atc', action='store_true', help='Offline in-process ATC transport')
    offline.add_argument('--protocol-lab', action='store_true', help='Offline Hoppie-format lab')
    parser.add_argument('--persist-atc', action='store_true', help='Keep local test ATC history')
    parser.add_argument('--settings-dir', type=Path, default=ROOT, help='OpenCMU private settings directory')
    args = parser.parse_args(argv)
    if ((args.mock_atc or args.protocol_lab) and (args.live or args.configuration or args.standalone_offline or args.persist_atc)
            or args.persist_atc and (args.live or args.configuration or args.development_lab or args.standalone_offline)):
        parser.error('Test transports and persistent local history require compatible offline modes')
    transport = ('Mock ATC' if args.mock_atc else 'Protocol Lab' if args.protocol_lab or args.development_lab
                 else 'Local ATC')
    if args.live:
        return args.settings_dir, Launch(LIVE)
    if args.standalone_offline:
        return args.settings_dir, Launch(STANDALONE)
    if args.configuration:
        return args.settings_dir, Launch(CONFIG)
    if args.preview_integrated:
        return args.settings_dir, Launch(PREVIEW, transport=transport, persist_atc=args.persist_atc)
    if any((args.development_lab, args.offline, args.mock_atc, args.protocol_lab, args.persist_atc)):
        return args.settings_dir, Launch(LAB, transport=transport, persist_atc=args.persist_atc)
    return args.settings_dir, None


def live_options(root, settings_root):
    """Collect this launch's consent and secret without starting a connection."""
    if not messagebox.askokcancel('Enable live simulation for this launch?',
        'Use your connected flight callsign and only services, stations and CPDLC exchanges your simulation network permits. Keep voice available and close other runtimes using that callsign. CONNECT starts the link.', parent=root):
        return None
    settings = read_settings(settings_root)
    providers = Providers.load(settings)
    if not providers.uses_hoppie:
        return {'live': True}
    credential = resolve_credential(None, settings_root)
    if not credential:
        credential = simpledialog.askstring('Hoppie logon', 'Enter your private Hoppie logon code for this session:',
                                            show='*', parent=root)
    if not credential or not credential.strip():
        pac = settings.get('va_reporting')
        if isinstance(pac, dict) and pac.get('server') and (pac.get('provider') == 'pac' or providers.aoc == 'pac'):
            return {'live': True, 'hoppie_enabled': False}
        if providers.uses_beyondatc:
            return {'live': True}
        return None
    return {'live': True, 'credential': credential.strip()}


def run_desktop(settings_root, selection):
    while True:
        root = tk.Tk()
        root.withdraw()
        config_error = initialize_settings(settings_root)
        if config_error:
            messagebox.showwarning(
                'OpenCMU configuration',
                f'{config_error}. Check config.json and folder permissions in {settings_root}. '
                'Offline modes are available. Repair the file to use Live Simulation.', parent=root)
        interactive = selection is None
        if interactive:
            selection = choose_startup(root, settings_root)
        if selection is None:
            root.destroy()
            return
        options = {}
        if selection.mode == LIVE:
            options = None if config_error else live_options(root, settings_root)
            if options is None:
                root.destroy()
                if not interactive:
                    return
                selection = None
                continue
        elif selection.mode == STANDALONE:
            options['standalone_offline'] = True
        elif selection.mode in (LAB, PREVIEW):
            options = {'integrated_preview': selection.mode == PREVIEW,
                       'development': selection.transport, 'dev_airline': selection.airline}
            if selection.persist_atc:
                options['atc_history'] = settings_root/'softcdu_atc_history.json'
        else:
            options['configuration_only'] = True
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        next_action = None
        try:
            with tempfile.TemporaryDirectory(prefix='opencmu_session_') as path:
                def restart(action):
                    nonlocal next_action
                    if app.live and (app.link.active or app.link.busy or app.cdu.atc.service.active
                                     or getattr(app.cdu.atc.service, 'locked', False)):
                        if not messagebox.askokcancel('Close current session?',
                                'Return only after reconciling ATC and disconnecting the current link. Close the local runtime now?', parent=root):
                            return
                    next_action = action
                    app.close()

                app = Emulator(root, loop, Path(path), profile_root=settings_root, restart=restart, **options)
                root.deiconify()
                root.mainloop()
                loop.run_until_complete(loop.shutdown_default_executor())
        finally:
            loop.close()
        if next_action is None:
            return
        if next_action == 'selector':
            selection = None


def main(argv=None):
    settings_root, selection = parse_startup(argv)
    try:
        run_desktop(settings_root, selection)
    except tk.TclError as error:
        raise SystemExit(f'OpenCMU could not open its desktop window. Check Tk and the display session. {error}') from None


if __name__ == '__main__':
    main()
