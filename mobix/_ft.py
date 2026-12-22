"""The renderer Mobix draws with: its own client (default once built) or Flet (the old one).

``MOBIX_RENDERER=native`` (the default) uses Mobix's own Flutter client, which
``mobix runserver`` downloads once; ``flet`` the old Flet renderer, which needs
``pip install "mobix[flet]"``. Everything in Mobix imports controls through this module.
"""

from __future__ import annotations

import os



def _default() -> str:
    """Mobix's own client, always. Flet only when asked for (MOBIX_RENDERER=flet, --web --phone, --flet).

    0.7.0 fell back to Flet whenever the own client was not downloaded yet and Flet happened to
    be installed (an old venv): the app then ran in another renderer, with Flet's own problems.
    """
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
