"""How much room the computer's screen has, so the phone preview fits on it.

Flet doesn't report the screen size, so this asks the operating system.
Every answer is in logical pixels (what Flutter's window sizes use). When the
size can't be found, None comes back and the preview keeps its full size.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys


def available_height() -> int | None:
    """Height of the usable screen area (without the taskbar or menu bar), or None."""
    env = os.environ.get("MOBIX_SCREEN_HEIGHT")
    if env and env.isdigit():
        return int(env)
    try:
        if sys.platform == "win32":
            return _windows()
        if sys.platform == "darwin":
            return _mac()
        return _linux()
    except Exception:
        return None


def _windows() -> int | None:
    import ctypes
    from ctypes import wintypes

    rect = wintypes.RECT()
    # SPI_GETWORKAREA: the desktop without the taskbar. Python isn't DPI-aware by
    # default, so Windows already answers in scaled (logical) pixels.
    if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
        return int(rect.bottom - rect.top)
    return None


def _mac() -> int | None:
    import ctypes
    import ctypes.util

    lib = ctypes.util.find_library("CoreGraphics") or ctypes.util.find_library("ApplicationServices")
    if not lib:
        return None
    cg = ctypes.cdll.LoadLibrary(lib)

    class CGRect(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]

    cg.CGMainDisplayID.restype = ctypes.c_uint32
    cg.CGDisplayBounds.restype = CGRect
    cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
    bounds = cg.CGDisplayBounds(cg.CGMainDisplayID())   # points (logical)
    return int(bounds.h) - 90 if bounds.h else None     # menu bar and Dock


def _linux() -> int | None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return None
    out = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=3).stdout
    m = re.search(r"current \d+ x (\d+)", out)
    if not m:
        return None
    scale = float(os.environ.get("GDK_SCALE") or os.environ.get("QT_SCALE_FACTOR") or 1)
    return int(int(m.group(1)) / scale) - 60    # panels
