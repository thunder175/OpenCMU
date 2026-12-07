"""Aircraft-independent system menu for dedicated communications terminals."""
from ..display.renderer import Frame

SYSTEM_MENU = 3  # internal Python mode only; not a new Lua bridge mode


def render_menu():
    frame = Frame()
    frame.heading('MENU')
    frame.pair(4, '<ACARS')
    frame.pair(6, '<ATC')
    frame.pair(8, '', 'CONFIG>')
    return frame
