"""Local SoftCDU views for install maintenance and read-only flight records."""
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..display.units import pounds
from ..services.flight_store import archived_flight
from ..services.integration import registered_xplane, repair_installation, rollback_installation, verify_installation
from ..services.oooi import EVENTS, utc_text


def open_maintenance(parent, settings):
    local = Path(os.environ.get('LOCALAPPDATA', Path.home()))
    window = tk.Toplevel(parent)
    window.title('OpenCMU installation maintenance')
    defaults = (local / 'MobiFlight' / 'MobiFlight Connector', registered_xplane(local))
    locations = [tk.StringVar(window, value=str(path or '')) for path in defaults]
    for row, (label, value) in enumerate(zip(('MobiFlight folder', 'X-Plane folder'), locations)):
        ttk.Label(window, text=label).grid(row=row, column=0, padx=6)
        ttk.Entry(window, textvariable=value, width=58).grid(row=row, column=1, sticky='ew')

        def choose(target=value):
            selected = filedialog.askdirectory(parent=window)
            if selected:
                target.set(selected)

        ttk.Button(window, text='Browse', command=choose).grid(row=row, column=2, padx=6)
    output = tk.Text(window, height=14, width=90, state='disabled')
    output.grid(row=2, columnspan=3, sticky='nsew', padx=6, pady=6)
    window.columnconfigure(1, weight=1)
    window.rowconfigure(2, weight=1)

    def show(lines):
        output.configure(state='normal')
        output.delete('1.0', 'end')
        output.insert('end', '\n'.join(lines))
        output.configure(state='disabled')

    def action(operation):
        labels = [value.get().strip() for value in locations]
        if not all(labels):
            show(['Choose the MobiFlight and X-Plane installation folders.'])
            return
        roots = Path(labels[0]), Path(labels[1]), Path(settings)
        try:
            if operation == 'verify':
                show([f'{label} — {status}' for label, status in verify_installation(*roots)])
            elif operation == 'repair':
                if messagebox.askyesno('Repair associations',
                                       'Change the 757 and 767 associations after backing up the current mapping?',
                                       parent=window):
                    backup = repair_installation(*roots)
                    show([f'Repair complete. Backup saved to {backup}' if backup else 'Already configured.'])
            else:
                backup = filedialog.askopenfilename(parent=window,
                                                    initialdir=Path(settings) / 'integration_backups',
                                                    filetypes=[('Mapping backups', '*.json')])
                if backup and messagebox.askyesno('Restore associations', 'Restore the selected backup?',
                                                  parent=window):
                    rollback_installation(*roots, Path(backup))
                    show(['Original associations restored.'])
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            show([str(error)])

    ttk.Button(window, text='Verify', command=lambda: action('verify')).grid(row=3, column=0, pady=6)
    ttk.Button(window, text='Repair', command=lambda: action('repair')).grid(row=3, column=1, pady=6)
    ttk.Button(window, text='Rollback', command=lambda: action('rollback')).grid(row=3, column=2, pady=6)
    return window


def historical_records(settings):
    directory = Path(settings) / 'flight_history'
    candidates = []
    for path in directory.glob('*.json'):
        try:
            candidates.append((path.stat().st_mtime, path.stem))
        except OSError:
            continue
    for _, identifier in sorted(candidates, reverse=True):
        try:
            yield archived_flight(settings, identifier)
        except (OSError, ValueError, TypeError, KeyError):
            continue


def history_detail(record):
    rows = [f'{record.flight}  {record.origin} → {record.destination}',
            record.archive_status, f'Leg ID  {record.identifier}', '']
    for name in EVENTS:
        event = record.events.get(name)
        if event is None:
            rows.append(f'{name}   MISSING')
        else:
            rows.append(f'{name}   {utc_text(event.at, precise=True)}  {event.method}  {pounds(event.fuel_kg)} LB')
    if record.reports:
        rows.extend(('', 'Reports', *(f'{name}  {status}' for name, status in record.reports.items())))
    return '\n'.join(rows)


def open_flight_history(parent, settings):
    window = tk.Toplevel(parent)
    window.title('OpenCMU flight history')
    entries = tk.Listbox(window, width=52, height=14, exportselection=False)
    entries.grid(row=0, column=0, sticky='nsew', padx=6, pady=6)
    scroll = ttk.Scrollbar(window, command=entries.yview)
    scroll.grid(row=0, column=1, sticky='ns')
    entries.configure(yscrollcommand=scroll.set)
    output = tk.Text(window, width=54, height=14, state='disabled')
    output.grid(row=0, column=2, sticky='nsew', padx=6, pady=6)
    window.columnconfigure(2, weight=1)
    window.rowconfigure(0, weight=1)
    identifiers = []
    for record in historical_records(settings):
        identifiers.append(record.identifier)
        entries.insert('end', f'{record.flight}  {record.origin}–{record.destination}  {record.archive_status}')

    def display(_event=None):
        index = entries.curselection()
        try:
            detail = history_detail(archived_flight(settings, identifiers[index[0]])) if index else 'No archived flight selected.'
        except (OSError, ValueError, TypeError, KeyError):
            detail = 'The selected record could not be read.'
        output.configure(state='normal')
        output.delete('1.0', 'end')
        output.insert('end', detail)
        output.configure(state='disabled')

    entries.bind('<<ListboxSelect>>', display)
    if identifiers:
        entries.selection_set(0)
    display()
    return window
