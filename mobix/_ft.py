"""The renderer Mobix draws with: its own client (default once built) or Flet (the old one).

``MOBIX_RENDERER=native`` uses Mobix's own Flutter client, ``flet`` the Flet
renderer. Without it, Mobix uses its own client when it is installed (``mobix
runserver`` downloads it once) and Flet otherwise. Everything in Mobix imports
controls through this module.
"""

from __future__ import annotations

import os



def _default() -> str:
    """Mobix's own client when it is on this computer, else Flet (if installed)."""
    try:
        from .render.server import client_path
        if client_path() is not None:
            return "native"
    except Exception:
        pass
    try:
        import importlib.util
        if importlib.util.find_spec("flet") is not None:
            return "flet"
    except Exception:
        pass
    return "native"


RENDERER = (os.environ.get("MOBIX_RENDERER") or _default()).lower()

if RENDERER == "native":
    from .render import *  # noqa: F401,F403
    from .render import canvas  # noqa: F401
    from .render import run  # noqa: F401
else:
    RENDERER = "flet"
    from flet import *  # noqa: F401,F403
    import flet.canvas as canvas  # noqa: F401
    from flet import run  # noqa: F401
