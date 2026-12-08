"""OpenCMU SoftCDU desktop adapter. Offline default; explicit live opt-in."""
import asyncio
import argparse
import json
import tempfile
import tkinter as tk
from tkinter import font, simpledialog, messagebox
import webbrowser
from pathlib import Path
from ..core.keys import CHARS
from ..core.configuration import ROOT, read_settings, resolve_credential
from ..core.session import Session
from ..services.hoppie import Link
from .. import __version__
from ..aircraft.flightfactor_menu import enhance, synthetic_menu
from ..display.renderer import Frame
from ..pages.system import SYSTEM_MENU
from .development import ACTIONS, DevelopmentLab, disabled_flight, fixture_airline, fixture_flight
from ..services.weather.fixtures import SCENARIOS as WEATHER_SCENARIOS
from .startup import CONFIG, LAB, LIVE, LIVE_CPDLC, PREVIEW, Launch, choose_startup
from ..services.live_atc import LiveATC, MANUAL_PROFILES


def blocked_exchange(*args, **kwargs):
    raise RuntimeError('Network disabled in desktop emulator')


class DemoLink(Link):
    async def request(self, kind, peer='SERVER', packet='', *, guard=None):
        if self.mode != 'demo':
            raise RuntimeError('Network disabled in desktop emulator')
        return await super().request(kind, peer, packet, guard=guard)


class Emulator:
    def __init__(self, root, loop, path, live=False, credential=None, exchange=None, integrated_preview=False, atc_history=None, mock_atc=False, protocol_lab=False, trial_peer=None, kusa_trial=False, manual_cpdlc=False, response_config=None, profile_root=None,
                 development=None, dev_airline=None, configuration_only=False, restart=None):
        if (mock_atc or protocol_lab) and (live or atc_history) or (mock_atc and protocol_lab): raise ValueError('Mock ATC is offline and temporary only')
        if trial_peer and (not live or mock_atc or protocol_lab or atc_history or integrated_preview): raise ValueError('Live trial requires separate live SoftCDU session')
        if kusa_trial and trial_peer!='KUSA': raise ValueError('KUSA trial requires KUSA peer')
        if (manual_cpdlc or response_config is not None) and (not live or trial_peer or mock_atc or protocol_lab or atc_history or integrated_preview):
            raise ValueError('Experimental CPDLC requires a separate live SoftCDU session')
        if live and (development or configuration_only):
            raise ValueError('Offline modes cannot use a live exchange')
        self.root, self.loop = root, loop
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
        if self.lab and self.lab.link is not None:
            self.link = self.lab.link
        elif live:
            options = {'exchange': exchange} if exchange is not None else {}
            self.link = Link(self.wake, root=path, credential=credential, **options)
            self.link.mode = 'live'
        else:
            self.link = DemoLink(self.wake, root=path, exchange=blocked_exchange)
            self.link.mode = 'demo'
        from ..services.mock_atc import MockNetworkATC
        from ..services.cpdlc_lab import ProtocolLabATC
        service = None
        if self.lab:
            service = self.lab.make_protocol_lab(self.link)
        elif response_config is not None:
            service = LiveATC.from_config(self.link, response_config)
        elif manual_cpdlc:
            service = LiveATC(self.link, manual=True)
        elif trial_peer:
            service = LiveATC(self.link, trial_peer, kusa_trial=kusa_trial)
        elif protocol_lab:
            service = ProtocolLabATC(other_records=self.link.receive, structured_requests=True)
        elif mock_atc:
            service = MockNetworkATC(structured_requests=True)
        options = {}
        if not live:
            options['flight_factory'] = fixture_flight(path) if self.lab else disabled_flight(path)
        if self.lab:
            options['airline_override'] = fixture_airline(dev_airline)
        self.session = Session(self.wake, link=self.link, atc_history=atc_history,
                               atc_service=service, structured_requests=not live,
                               profile_root=profile_root or path, external_weather=live,
                               weather_fixture=self.lab.weather_fixture if self.lab else None, **options)
        if self.lab:
            self.lab.bind(self.session)
        self.cdu = self.session.cdu
        self.session.config() if configuration_only else self.session.menu()
        if integrated_preview:
            self.session.select(0)
        self.task = loop.create_task(self.link.run())
        profile = ('KUSA LOGON PROBE' if kusa_trial else
                   'CPDLC RESPONSE VALIDATION' if response_config is not None else
                   'LIVE CPDLC REVIEW' if manual_cpdlc else 'LIVE CPDLC TRIAL' if trial_peer else
                   'LIVE HOPPIE / LOCAL ATC' if live else self.lab.transport if self.lab else
                   'CPDLC LAB' if protocol_lab else 'MOCK ATC' if mock_atc else 'OFFLINE')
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
            tk.Label(footer,text='LIVE HOPPIE',fg='#ffcf78',bg='#59574e',font=('TkDefaultFont',10,'bold')).pack(side='left')
        tk.Label(footer,text=mode+'  |  F1-F6: LSK L  |  Shift+F1-F6: RSK',fg='#f5f1e7',bg='#59574e',font=('TkDefaultFont',9)).pack(side='right')
        root.bind('<KeyPress>',self.keyboard)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.tick()

    def desktop_menu(self):
        menu = tk.Menu(self.root)
        session = tk.Menu(menu, tearoff=False)
        if self.restart:
            session.add_command(label='Back to startup selector', command=lambda: self.restart('selector'))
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
        self.canvas.delete('all')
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
        cells=json.loads(raw)['Data']
        colors={'g':'#68df86','a':'#ffbf62','w':'#e7ede7','r':'#f76d67','c':'#72d6e5','m':'#e3a0ed','y':'#efdc73','o':'#75a7e5','e':'#929b95','k':'#c5b98e'}
        for i,cell in enumerate(cells):
            if cell:
                c,color,size=cell[:3]
                self.canvas.create_text(8+(i%24+.5)*self.cw,6+(i//24+.5)*self.rh,text=c,fill=colors.get(color,colors['g']),font=self.small if size else self.large)
        self.msg.configure(fg='#ffc45b' if self.session.msg else '#73776a')
        self.dirty=False

    def tick(self):
        if self.closed: return
        self.loop.call_soon(self.loop.stop); self.loop.run_forever()
        if self.dirty: self.draw()
        self.timer = self.root.after(20,self.tick)

    def close(self):
        self.closed=True
        self.root.after_cancel(self.timer)
        self.task.cancel()
        ofp_task = self.session.flight.simbrief.task
        if ofp_task:
            ofp_task.cancel()
        self.loop.run_until_complete(asyncio.gather(self.task, *([ofp_task] if ofp_task else []), return_exceptions=True))
        self.root.destroy()


def choose_trial_peer(root, configured=None):
    """Validate the controlled trial destination without silently closing."""
    from ..services.hoppie import CALL
    while True:
        peer = simpledialog.askstring(
            'Controlled CPDLC trial',
            'Enter the unique Hoppie callsign of a cooperating test peer. Do not use KUSA or active ATC stations.',
            parent=root, initialvalue=configured or '')
        if peer is None:
            return None
        peer = peer.strip().upper()
        if peer in ('KUSA', 'DEMO', 'SERVER'):
            messagebox.showerror('Unavailable trial destination',
                f'{peer} is not supported in this controlled-peer trial. Use a cooperating test endpoint, or Cancel to exit. No message has been sent.', parent=root)
            continue
        if not CALL.fullmatch(peer):
            messagebox.showerror('Invalid test callsign',
                'Enter 1–8 letters or digits, or Cancel to exit. No message has been sent.', parent=root)
            continue
        if messagebox.askokcancel('Confirm test peer',
            f'Only proceed if {peer} is a test endpoint you control or whose operator has agreed to test. No unsolicited traffic to active controllers. Continue?', parent=root):
            return peer
        return None


def parse_startup(argv=None):
    parser = argparse.ArgumentParser(description='OpenCMU SoftCDU (flight simulation only)')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--live', action='store_true', help='Request live simulation for this launch')
    modes.add_argument('--preview-integrated', action='store_true', help='Offline synthetic native MENU')
    modes.add_argument('--configuration', action='store_true', help='Open shared CDU CONFIG offline')
    modes.add_argument('--development-lab', action='store_true', help='Start the offline Development Lab')
    modes.add_argument('--offline', action='store_true', help='Start the offline local ATC profile')
    offline = parser.add_mutually_exclusive_group()
    offline.add_argument('--mock-atc', action='store_true', help='Offline in-process ATC transport')
    offline.add_argument('--protocol-lab', action='store_true', help='Offline Hoppie-format lab')
    parser.add_argument('--persist-atc', action='store_true', help='Keep local test ATC history')
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument('--live-cpdlc', dest='live_profile', action='store_const', const='Controlled peer')
    profiles.add_argument('--kusa-trial', dest='live_profile', action='store_const', const='KUSA probe')
    profiles.add_argument('--live-sim-cpdlc', '--manual-cpdlc', dest='live_profile',
                          action='store_const', const=LIVE_CPDLC)
    profiles.add_argument('--response-validation', dest='live_profile', action='store_const', const='Response validation')
    profiles.add_argument('--local-atc', dest='live_profile', action='store_const', const='Local ATC')
    parser.add_argument('--settings-dir', type=Path, default=ROOT, help='OpenCMU private settings directory')
    args = parser.parse_args(argv)
    config = read_settings(args.settings_dir)
    experimental = config.get('experimental_atc', {})
    if args.live_profile and not args.live:
        parser.error('Live ATC profiles require explicit --live')
    if ((args.mock_atc or args.protocol_lab) and (args.live or args.configuration or args.persist_atc)
            or args.persist_atc and (args.live or args.configuration or args.development_lab)):
        parser.error('Test transports and persistent local history require compatible offline modes')
    transport = ('Mock ATC' if args.mock_atc else 'Protocol Lab' if args.protocol_lab or args.development_lab
                 else 'Local ATC')
    if args.live:
        profile = args.live_profile
        if not profile:
            configured = (isinstance(experimental, dict) and experimental.get('profile') in MANUAL_PROFILES
                          and 'peer' not in experimental)
            profile = LIVE_CPDLC if configured else 'Local ATC'
        return args.settings_dir, Launch(LIVE, live_atc=profile)
    if args.configuration:
        return args.settings_dir, Launch(CONFIG)
    if args.preview_integrated:
        return args.settings_dir, Launch(PREVIEW, transport=transport, persist_atc=args.persist_atc)
    if any((args.development_lab, args.offline, args.mock_atc, args.protocol_lab, args.persist_atc)):
        return args.settings_dir, Launch(LAB, transport=transport, persist_atc=args.persist_atc)
    return args.settings_dir, None


def live_options(root, settings_root, selection):
    """Collect this launch's consent and secret without starting a connection."""
    config = read_settings(settings_root).get('experimental_atc', {})
    profile = selection.live_atc
    options = {'live': True}
    if profile == 'KUSA probe':
        if not messagebox.askokcancel('KUSA simulation logon probe',
            'Use your own simulated flight callsign with an authorized KUSA service. This is an experimental logon and review probe. Keep normal voice communications available.', parent=root):
            return None
        options.update(kusa_trial=True, trial_peer='KUSA')
    elif profile == 'Controlled peer':
        configured = config.get('peer') if isinstance(config, dict) and config.get('profile') == 'controlled-peer' else None
        peer = choose_trial_peer(root, configured)
        if peer is None:
            return None
        options['trial_peer'] = peer
    elif profile == LIVE_CPDLC:
        options['manual_cpdlc'] = True
    elif profile == 'Response validation':
        if not isinstance(config, dict) or config.get('profile') != 'response-validation':
            messagebox.showerror('Validation profile unavailable',
                                 'Configure the private consenting-peer response-validation profile first.', parent=root)
            return None
        # Validate without starting or dispatching anything.
        from types import SimpleNamespace
        try:
            LiveATC.from_config(SimpleNamespace(mode='live'), config)
        except ValueError as error:
            messagebox.showerror('Validation profile unavailable', str(error), parent=root)
            return None
        options['response_config'] = config
    if not messagebox.askokcancel('Enable live simulation for this launch?',
        'Use only authorized simulation services and your own test callsign. Close other SoftCDU or hardware runtimes using that callsign before connecting. No connection starts until you select CONNECT.', parent=root):
        return None
    credential = resolve_credential(None, settings_root)
    if not credential:
        credential = simpledialog.askstring('Hoppie login', 'Enter your private Hoppie logon code (not saved):',
                                            show='*', parent=root)
    if not credential or not credential.strip():
        return None
    options['credential'] = credential
    return options


def run_desktop(settings_root, selection):
    while True:
        root = tk.Tk()
        root.withdraw()
        interactive = selection is None
        if interactive:
            selection = choose_startup(root, settings_root)
        if selection is None:
            root.destroy()
            return
        options = {}
        if selection.mode == LIVE:
            options = live_options(root, settings_root, selection)
            if options is None:
                root.destroy()
                if not interactive:
                    return
                selection = None
                continue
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
