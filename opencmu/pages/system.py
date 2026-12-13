"""Aircraft-independent system menu for dedicated communications terminals."""
from ..display.renderer import Frame
from ..profiles.base import render_menu_items
from ..profiles.boeing import PEGASUS

SYSTEM_MENU = 3  # internal Python mode only; not a new Lua bridge mode


def render_menu(profile=PEGASUS):
    frame = Frame()
    frame.heading('MENU')
    render_menu_items(frame, profile.system_menu)
    return frame
