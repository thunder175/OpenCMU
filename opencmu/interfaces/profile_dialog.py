"""Graphical front end for the same staged profile settings as CONFIG AIRCRAFT."""
import tkinter as tk
from tkinter import ttk

from ..pages.profile_config import ProfileEditor, aircraft_label
from ..profiles.registry import PROFILES


def open_profile_dialog(parent, settings, cdu):
    editor = ProfileEditor(settings, cdu.presentation)
    editor.begin()
    window = tk.Toplevel(parent)
    window.title('OpenCMU avionics presentation')
    window.transient(parent)
    panel = ttk.Frame(window, padding=12)
    panel.pack(fill='both', expand=True)
    profiles = tuple(PROFILES.values())
    selected = tk.StringVar(window, value=editor.staged.label)
    ttk.Label(panel, text=f'Active on this terminal  {editor.active.label}').pack(anchor='w')
    ttk.Label(panel, text='Presentation for the next launch').pack(anchor='w', pady=(8, 0))
    choices = ttk.Combobox(panel, textvariable=selected, values=[profile.label for profile in profiles],
                           state='readonly' if editor.ready else 'disabled', width=34)
    choices.pack(anchor='w')
    details = tk.StringVar(window)
    status = tk.StringVar(window, value=editor.issue)
    ttk.Label(panel, textvariable=details, wraplength=380, justify='left').pack(anchor='w', pady=8)
    ttk.Label(panel, textvariable=status, wraplength=380).pack(anchor='w')

    def update(_event=None):
        profile = editor.staged
        coverage = ('Shared simulator pages with a provisional FMC COMM entry.'
                    if profile.identifier == 'boeing-747-400' else 'Default Pegasus presentation.')
        details.set(f'ATC  {profile.atc.label}\nAOC  {profile.aoc.label}\n'
                    f'{coverage}\nSimulator aircraft / adapter  {aircraft_label(cdu)}\n'
                    'Presentation selection does not install a native aircraft adapter.')
        save.configure(state='normal' if editor.dirty else 'disabled')
        if editor.issue:
            status.set(editor.issue)
        elif editor.original != editor.active:
            status.set('Restart OpenCMU to apply the saved presentation.')

    def stage(_event=None):
        index = choices.current()
        if index >= 0:
            editor.select(profiles[index].identifier)
            update()

    def commit():
        try:
            editor.save()
        except (OSError, ValueError):
            status.set('Could not save. Reopen the selector and try again.')
        else:
            status.set('CDU presentation saved.')
            update()

    controls = ttk.Frame(panel)
    controls.pack(anchor='e', pady=(12, 0))
    ttk.Button(controls, text='Close', command=window.destroy).pack(side='right')
    save = ttk.Button(controls, text='Save', command=commit)
    save.pack(side='right', padx=6)
    choices.bind('<<ComboboxSelected>>', stage)
    update()
    return window
