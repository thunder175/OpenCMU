"""Explicit desktop startup choices and harmless presentation preferences."""
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk

from .development import AIRLINES, TRANSPORTS

LAB = 'Development Lab'
LIVE = 'Live Simulation'
PREVIEW = 'Integrated Preview'
CONFIG = 'Configuration'
LIVE_CPDLC = 'Live CPDLC'
MODES = {
    LAB: 'Offline flight, airline and ATC fixtures with desktop scenario controls.',
    LIVE: 'Use Hoppie and configured flight services after explicit confirmation.',
    PREVIEW: 'Offline synthetic native MENU with shared ACARS, ATC and CONFIG.',
    CONFIG: 'Edit the shared CDU settings offline and return here when finished.',
}
LIVE_ATC = {
    'Local ATC': 'Live ACARS with local simulator ATC.',
    LIVE_CPDLC: 'Select an authorized simulation station. Uplink review only.',
    'Controlled peer': 'One explicitly authorized test peer for this launch.',
    'KUSA probe': 'Experimental logon and message review. Responses are disabled.',
    'Response validation': 'Uses the private consenting-peer allowlist. Experimental.',
}


@dataclass(frozen=True)
class Launch:
    mode: str = LAB
    transport: str = TRANSPORTS[0]
    airline: str = AIRLINES[0]
    live_atc: str = 'Local ATC'
    persist_atc: bool = False


def load_preferences(root):
    try:
        data = json.loads((Path(root)/'desktop_preferences.json').read_text())
        if isinstance(data, dict):
            transport, airline = data.get('transport'), data.get('airline')
            return Launch(transport=transport if transport in TRANSPORTS else TRANSPORTS[0],
                          airline=airline if airline in AIRLINES else AIRLINES[0])
    except (OSError, ValueError):
        pass
    return Launch()


def save_preferences(root, launch):
    # Deliberately store no startup mode, network profile, peer or identity.
    root = Path(root)
    temp = None
    try:
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root, delete=False) as output:
            temp = Path(output.name)
            json.dump({'transport': launch.transport, 'airline': launch.airline}, output)
        temp.replace(root/'desktop_preferences.json')
    except OSError:
        pass
    finally:
        if temp:
            temp.unlink(missing_ok=True)


class StartupSelector:
    def __init__(self, root, settings_root):
        self.result = None
        self.settings_root = settings_root
        saved = load_preferences(settings_root)
        self.window = tk.Toplevel(root)
        self.window.title('Start OpenCMU')
        self.window.protocol('WM_DELETE_WINDOW', self.window.destroy)
        self.mode = tk.StringVar(self.window, value=LAB)
        self.transport = tk.StringVar(self.window, value=saved.transport)
        self.airline = tk.StringVar(self.window, value=saved.airline)
        self.live_atc = tk.StringVar(self.window, value='Local ATC')
        main = ttk.Frame(self.window, padding=18)
        main.pack(fill='both', expand=True)
        ttk.Label(main, text='OpenCMU', font=('TkDefaultFont', 18, 'bold')).pack(anchor='w')
        for mode, description in MODES.items():
            ttk.Radiobutton(main, text=mode, value=mode, variable=self.mode, command=self.refresh).pack(anchor='w', pady=(8, 0))
            ttk.Label(main, text=description, padding=(19, 0, 0, 0)).pack(anchor='w')
        self.advanced = ttk.LabelFrame(main, text='Advanced options', padding=8)
        self.advanced_widgets = []
        for row, (label, var, choices) in enumerate((
                ('Offline ATC transport', self.transport, TRANSPORTS),
                ('Offline airline data', self.airline, AIRLINES),
                ('Live ATC profile', self.live_atc, tuple(LIVE_ATC)))):
            ttk.Label(self.advanced, text=label).grid(row=row, column=0, sticky='w', padx=(0, 8), pady=2)
            widget = ttk.Combobox(self.advanced, values=choices, textvariable=var, state='readonly', width=26)
            widget.grid(row=row, column=1, sticky='ew', pady=2)
            widget.bind('<<ComboboxSelected>>', lambda _: self.refresh())
            self.advanced_widgets.append(widget)
        self.live_hint = ttk.Label(self.advanced, wraplength=400)
        self.live_hint.grid(row=3, column=0, columnspan=2, sticky='w', pady=4)
        self.show_advanced = tk.BooleanVar(self.window)
        ttk.Checkbutton(main, text='Advanced options', variable=self.show_advanced,
                        command=self.refresh).pack(anchor='w', pady=(10, 0))
        self.buttons = ttk.Frame(main)
        self.buttons.pack(fill='x', pady=(10, 0))
        ttk.Button(self.buttons, text='Exit', command=self.window.destroy).pack(side='right')
        ttk.Button(self.buttons, text='Start', command=self.start).pack(side='right', padx=8)
        self.refresh()

    def refresh(self):
        mode = self.mode.get()
        if self.show_advanced.get():
            self.advanced.pack(fill='x', pady=6, before=self.buttons)
        else:
            self.advanced.pack_forget()
        for index, widget in enumerate(self.advanced_widgets):
            enabled = mode == LIVE if index == 2 else mode in (LAB, PREVIEW)
            widget.configure(state='readonly' if enabled else 'disabled')
        self.live_hint.configure(text=LIVE_ATC[self.live_atc.get()] if mode == LIVE else '')

    def start(self):
        mode = self.mode.get()
        self.result = Launch(mode, self.transport.get(), self.airline.get(),
                             self.live_atc.get() if mode == LIVE else 'Local ATC')
        if mode in (LAB, PREVIEW):
            save_preferences(self.settings_root, self.result)
        self.window.destroy()


def choose_startup(root, settings_root):
    selector = StartupSelector(root, settings_root)
    root.wait_window(selector.window)
    return selector.result
