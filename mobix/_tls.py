"""The HTTPS certificates Mobix trusts when it downloads (the preview window, Flutter, Python)."""

from __future__ import annotations

import ssl


def context() -> ssl.SSLContext:
    """This computer's own certificates (and SSL_CERT_FILE / SSL_CERT_DIR), plus certifi's.

    certifi alone misses the certificate of a company or school network that inspects HTTPS,
    and the system store alone is empty on some Pythons (python.org's on macOS): use both.
    """
    ctx = ssl.create_default_context()
    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError, ssl.SSLError):
        pass
    return ctx
