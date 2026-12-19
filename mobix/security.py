"""Security helpers: password hashing, password rules, login throttling, tokens.

Only the Python standard library is used, so this works the same on the
desktop and inside the APK.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

from .i18n import gettext as _

# scrypt is memory-hard (resists GPU cracking). Parameters follow OWASP's
# minimum recommendation and take roughly 50–150 ms on a phone.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
PBKDF2_ITERATIONS = 600_000

COMMON_PASSWORDS = frozenset("""
123456 123456789 12345678 password qwerty 12345 111111 1234567 123123 abc123 password1
1234567890 000000 iloveyou qwerty123 1q2w3e4r admin welcome letmein monkey dragon
football sunshine princess 654321 superman qazwsx 123qwe passw0rd master hello
""".split())


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    """Return a salted, encoded hash safe to store in the database."""
    if not isinstance(password, str) or password == "":
        raise ValueError("Password must be a non-empty string")
    salt = secrets.token_bytes(16)
    try:
        digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
        return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"
    except (AttributeError, ValueError):  # Python built without OpenSSL scrypt
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
        return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64(salt)}${_b64(digest)}"


def check_password(password: str, encoded: str | None) -> bool:
    """Constant-time check of a password against a stored hash."""
    if not password or not encoded:
        return False
    try:
        algo, *parts = encoded.split("$")
        if algo == "scrypt":
            n, r, p, salt, digest = parts
            calc = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p),
                                  dklen=len(_unb64(digest)))
        elif algo == "pbkdf2_sha256":
            iterations, salt, digest = parts
            calc = hashlib.pbkdf2_hmac("sha256", password.encode(), _unb64(salt), int(iterations))
        else:
            return False
        return hmac.compare_digest(calc, _unb64(digest))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH: str | None = None


def burn_time() -> None:
    """Spend as long as a real check, so a missing account can't be detected by timing."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_hex(8))
    check_password("not-the-password", _DUMMY_HASH)


def validate_password(password: str, username: str = "", min_length: int | None = None) -> list[str]:
    """Return a list of problems (empty list = good password).

    Which checks run follows ``AUTH_PASSWORD_VALIDATORS`` in settings, like Django
    (``[]`` turns them all off); without that setting all four run with
    ``PASSWORD_MIN_LENGTH``.
    """
    checks = {"UserAttributeSimilarityValidator": {}, "MinimumLengthValidator": {},
              "CommonPasswordValidator": {}, "NumericPasswordValidator": {}}
    try:
        from .conf import settings

        configured = getattr(settings, "AUTH_PASSWORD_VALIDATORS", None)
        default_length = int(settings.PASSWORD_MIN_LENGTH)
    except Exception:
        configured, default_length = None, 8
    if configured is not None:
        checks = {}
        for item in configured:
            name = str(item.get("NAME", "")).rsplit(".", 1)[-1]
            checks[name] = dict(item.get("OPTIONS") or {})
    length = min_length if min_length is not None else int(
        checks.get("MinimumLengthValidator", {}).get("min_length", default_length))
    problems = []
    if "MinimumLengthValidator" in checks and len(password) < length:
        problems.append(_("Use at least {n} characters.", n=length))
    if "NumericPasswordValidator" in checks and password.isdigit():
        problems.append(_("Don't use only numbers."))
    if "CommonPasswordValidator" in checks and password.lower() in COMMON_PASSWORDS:
        problems.append(_("This password is too common."))
    if ("UserAttributeSimilarityValidator" in checks and username and len(username) >= 3
            and username.lower() in password.lower()):
        problems.append(_("Don't put your username in the password."))
    return problems


def token(nbytes: int = 32) -> str:
    """A random URL-safe token (sessions, reset codes)."""
    return secrets.token_urlsafe(nbytes)


def token_hash(value: str) -> str:
    """Store only the hash of a token, never the token itself."""
    return hashlib.sha256(value.encode()).hexdigest()


class RateLimiter:
    """Allow at most `limit` failures per key within `window` seconds."""

    def __init__(self, limit: int = 5, window: float = 300.0) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        return hits

    def blocked(self, key: str) -> float:
        """Seconds to wait before trying again (0 if allowed)."""
        now = time.monotonic()
        with self._lock:
            hits = self._trim(key, now)
            if len(hits) < self.limit:
                return 0.0
            return max(0.0, self.window - (now - hits[0]))

    def fail(self, key: str) -> None:
        with self._lock:
            self._trim(key, time.monotonic()).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)
