"""Aircraft-independent system menu for dedicated communications terminals."""
from ..display.renderer import Frame

SYSTEM_MENU = 3  # internal Python mode only; not a new Lua bridge mode


def render_menu(config=False):
    frame = Frame()
    if config:
        frame.heading('OPENCMU CONFIG')
        frame.pair(2, '<LINK STATUS')
        frame.pair(12, '<RETURN')
    else:
        frame.heading('MENU')
        frame.pair(4, '<ACARS')
        frame.pair(6, '<ATC')
        frame.pair(8, '', 'CONFIG>')
    return frame
