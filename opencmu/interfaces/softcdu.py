"""OpenCMU SoftCDU desktop adapter. Offline default; explicit live opt-in."""
import asyncio
import argparse
import json
import tempfile
import tkinter as tk
from tkinter import font, simpledialog, messagebox
from pathlib import Path
from ..core.keys import CHARS
from ..core.configuration import ROOT, read_settings
from ..core.session import Session
from ..services.hoppie import Link
from .. import __version__
from ..aircraft.flightfactor_menu import enhance, synthetic_menu
from ..display.renderer import Frame
from ..pages.system import SYSTEM_MENU


def blocked_exchange(*args, **kwargs):
    raise RuntimeError('Network disabled in desktop emulator')


class DemoLink(Link):
    async def request(self, kind, peer='SERVER', packet=''):
        if self.mode != 'demo':
            raise RuntimeError('Network disabled in desktop emulator')
        return await super().request(kind, peer, packet)


class Emulator:
    def __init__(self, root, loop, path, live=False, credential=None, exchange=None, integrated_preview=False, atc_history=None, mock_atc=False, protocol_lab=False, trial_peer=None, kusa_trial=False, manual_cpdlc=False, response_config=None, profile_root=None):
        if (mock_atc or protocol_lab) and (live or atc_history) or (mock_atc and protocol_lab): raise ValueError('Mock ATC is offline and temporary only')
        if trial_peer and (not live or mock_atc or protocol_lab or atc_history or integrated_preview): raise ValueError('Live trial requires separate live SoftCDU session')
        if kusa_trial and trial_peer!='KUSA': raise ValueError('KUSA trial requires KUSA peer')
        if (manual_cpdlc or response_config is not None) and (not live or trial_peer or mock_atc or protocol_lab or atc_history or integrated_preview):
            raise ValueError('Experimental CPDLC requires a separate live SoftCDU session')
        self.root, self.loop = root, loop
        self.dirty = True
        self.closed = False
        self.live = live
        self.integrated_preview = integrated_preview
        self.native_page = 'MENU'
        self.native_frame = synthetic_menu()
        self.overlay = None
        if live:
            options = {'exchange': exchange} if exchange is not None else {}
            self.link = Link(self.wake, root=path, credential=credential, **options)
            self.link.mode = 'live'
        else:
            self.link = DemoLink(self.wake, root=path, exchange=blocked_exchange)
            self.link.mode = 'demo'
        from ..services.mock_atc import MockNetworkATC
        from ..services.cpdlc_lab import ProtocolLabATC
        from ..services.live_atc import LiveATC
        service = None
        if response_config is not None:
            service = LiveATC.from_config(self.link, response_config)
        elif manual_cpdlc:
            service = LiveATC(self.link, manual=True)
        elif trial_peer:
            service = LiveATC(self.link, trial_peer, kusa_trial=kusa_trial)
        elif protocol_lab:
            service = ProtocolLabATC(other_records=self.link.receive, structured_requests=True)
        elif mock_atc:
            service = MockNetworkATC(structured_requests=True)
        self.session = Session(self.wake, link=self.link, atc_history=atc_history,
                               atc_service=service, structured_requests=not live, profile_root=profile_root or path)
        self.cdu = self.session.cdu
        self.session.menu()
        if integrated_preview: self.session.select(0)
        self.task = loop.create_task(self.link.run())
        root.title(f'OpenCMU SoftCDU {__version__} | ' + ('KUSA LOGON PROBE' if kusa_trial else 'CPDLC RESPONSE VALIDATION' if response_config is not None else 'MANUAL CPDLC REVIEW' if manual_cpdlc else 'LIVE CPDLC TRIAL' if trial_peer else 'LIVE HOPPIE' if live else 'CPDLC LAB' if protocol_lab else 'MOCK ATC' if mock_atc else 'OFFLINE DEMO') + (' | SYNTHETIC FF PREVIEW' if integrated_preview else ''))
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
        if not live:
            self.button(footer,'INJECT DEMO MSG',self.inject,width=18).pack(side='left')
        else:
            tk.Label(footer,text='LIVE HOPPIE',fg='#ffcf78',bg='#59574e',font=('TkDefaultFont',10,'bold')).pack(side='left')
        tk.Label(footer,text=('LIVE' if live else 'OFFLINE DEMO')+'  |  F1-F6: LSK L  |  Shift+F1-F6: RSK',fg='#f5f1e7',bg='#59574e',font=('TkDefaultFont',9)).pack(side='right')
        root.bind('<KeyPress>',self.keyboard)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.tick()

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


def choose_trial_peer(root):
    """Validate the controlled trial destination without silently closing."""
    from ..services.hoppie import CALL
    while True:
        peer = simpledialog.askstring(
            'Controlled CPDLC trial',
            'Enter the unique Hoppie callsign of a cooperating test peer. Do not use KUSA or active ATC stations.',
            parent=root)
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


def main():
    parser=argparse.ArgumentParser(description='OpenCMU SoftCDU (flight simulation only)')
    parser.add_argument('--live',action='store_true',help='Explicitly enable Hoppie networking')
    parser.add_argument('--preview-integrated',action='store_true',help='Synthetic FlightFactor menu; offline only')
    parser.add_argument('--persist-atc',action='store_true',help='Keep local test ATC history in private application data')
    parser.add_argument('--mock-atc',action='store_true',help='Offline in-process ATC transport test')
    parser.add_argument('--protocol-lab',action='store_true',help='Offline Hoppie-format CPDLC protocol lab')
    parser.add_argument('--live-cpdlc',action='store_true',help='Explicit controlled-peer live CPDLC trial')
    parser.add_argument('--kusa-trial',action='store_true',help='Experimental KUSA simulation logon probe')
    parser.add_argument('--manual-cpdlc', action='store_true', help='Explicit response-disabled station selection')
    parser.add_argument('--response-validation', action='store_true',
                        help='Enable the configured consenting-peer response-validation profile')
    args=parser.parse_args()
    config = read_settings(ROOT).get('experimental_atc')
    if (args.live and not (args.kusa_trial or args.live_cpdlc)
            and isinstance(config, dict) and config.get('profile') == 'manual' and 'peer' not in config):
        args.manual_cpdlc = True
    if args.response_validation and (not args.live or args.manual_cpdlc or args.live_cpdlc or args.kusa_trial
                                     or args.persist_atc or args.preview_integrated
                                     or not isinstance(config, dict) or config.get('profile') != 'response-validation'):
        parser.error('Response validation requires --live, private response-validation settings, and a separate temporary session')
    if args.manual_cpdlc and (not args.live or args.live_cpdlc or args.kusa_trial or args.persist_atc or args.preview_integrated):
        parser.error('Manual CPDLC requires --live and a separate temporary session')
    if args.kusa_trial and (not args.live or args.live_cpdlc or args.persist_atc or args.preview_integrated): parser.error('KUSA probe requires --live and a separate temporary session')
    if args.live_cpdlc and (not args.live or args.persist_atc or args.preview_integrated): parser.error('Live CPDLC trial requires --live and temporary standalone mode')
    if (args.mock_atc or args.protocol_lab) and (args.live or args.persist_atc) or (args.mock_atc and args.protocol_lab): parser.error('Mock ATC requires offline temporary mode')
    if args.live and args.preview_integrated: parser.error('Integrated preview is offline only')
    root=tk.Tk(); root.withdraw()
    credential=None; trial_peer=None
    if args.kusa_trial:
        if not messagebox.askokcancel('KUSA simulation logon probe',
            'Use only your own currently connected simulated flight callsign, where KUSA service is offered. Experimental logon-only probe: no pilot clearance responses or synthetic test messages. Keep normal voice communications available. Send only one logon; use voice if the session is not usable. Continue?',parent=root):
            root.destroy(); return
        trial_peer='KUSA'
    elif args.live_cpdlc:
        trial_peer=choose_trial_peer(root)
        if trial_peer is None:
            root.destroy(); return
    if args.live:
        if not messagebox.askokcancel('Live Hoppie',
            'Live mode sends real messages on the flight simulation network. Use only on an approved network and with your own test callsign. Do not enter workplace or sensitive information. Continue?',parent=root):
            root.destroy(); return
        credential=simpledialog.askstring('Hoppie login','Enter your private Hoppie logon code (not saved):',show='*',parent=root)
        if not credential or not credential.strip():
            root.destroy(); return
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    try:
        with tempfile.TemporaryDirectory(prefix='opencmu_session_') as path:
            Emulator(root,loop,Path(path),live=args.live,credential=credential,integrated_preview=args.preview_integrated,atc_history=ROOT / 'softcdu_atc_history.json' if args.persist_atc else None,mock_atc=args.mock_atc,protocol_lab=args.protocol_lab,trial_peer=trial_peer,kusa_trial=args.kusa_trial,manual_cpdlc=args.manual_cpdlc,response_config=config if args.response_validation else None,profile_root=ROOT)
            root.deiconify(); root.mainloop()
    finally:
        # A request already in progress may complete before process shutdown.
        loop.run_until_complete(loop.shutdown_default_executor())
        loop.close()

if __name__=='__main__': main()
