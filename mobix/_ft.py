"""The renderer Mobix draws with: its own client (default once built) or Flet (the old one).

``MOBIX_RENDERER=flet`` keeps the Flet renderer; ``native`` uses Mobix's own
Flutter client. Everything in Mobix imports controls through this module.
"""

from __future__ import annotations

import os

RENDERER = os.environ.get("MOBIX_RENDERER", "flet").lower()

if RENDERER == "native":
    from .render import *  # noqa: F401,F403
    from .render import canvas  # noqa: F401
    from .render import run  # noqa: F401
else:
    RENDERER = "flet"
    from flet import *  # noqa: F401,F403
    import flet.canvas as canvas  # noqa: F401
    from flet import run  # noqa: F401
