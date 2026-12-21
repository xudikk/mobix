"""Mobix's own renderer: Python controls drawn by Mobix's own Flutter client.

It has the same names as the controls Mobix apps already use (``ui.Text``,
``ui.Column``, ``ui.Container`` ...), so apps don't change. Underneath, only
the properties that changed travel to the client, as compact binary patches.
"""

from . import canvas
from .colors import Colors
from .controls import *  # noqa: F401,F403

from .core import Control, Event, PropList, Value
from .enums import *  # noqa: F401,F403
from .icons import Icons
from .page import Page, Session, Window
from .server import run
from .values import *  # noqa: F401,F403

ControlEvent = Event
KeyboardEvent = Event
__version__ = "native"
