"""On the phone: Python's print() and tracebacks go to logcat (``adb logcat -s python.stderr``).

An app that embeds CPython on Android gets stdout and stderr pointed at nothing, so an error
screen's traceback, or a print() while debugging, was lost. This sends them to Android's log
(tags ``python.stdout`` and ``python.stderr``, like CPython's own Android test app).
"""

from __future__ import annotations

import io
import sys
from typing import Any, Callable

INFO, WARN = 4, 5
MAX = 4000   # logcat cuts longer lines


class LogcatStream(io.TextIOBase):
    def __init__(self, write: Callable[[int, bytes, bytes], Any], prio: int, tag: str) -> None:
        self._write, self._prio, self._tag = write, prio, tag.encode()
        self._buf = ""

    @property
    def encoding(self) -> str:   # type: ignore[override]
        return "utf-8"

    def writable(self) -> bool:
        return True

    def write(self, s: str) -> int:
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._emit(line)
        if len(self._buf) > MAX:
            self._emit(self._buf)
            self._buf = ""
        return len(s)

    def flush(self) -> None:
        if self._buf:
            self._emit(self._buf)
            self._buf = ""

    def _emit(self, line: str) -> None:
        data = line.encode("utf-8", "replace") or b" "
        for i in range(0, len(data), MAX):
            self._write(self._prio, self._tag, data[i:i + MAX])


def log_to_logcat(cdll: Callable[[str], Any] | None = None) -> bool:
    """Point sys.stdout and sys.stderr at logcat when running on Android. True if it did."""
    if not hasattr(sys, "getandroidapilevel"):
        return False
    if type(sys.stderr).__module__ == "_android_support":   # CPython already does it
        return False
    try:
        import ctypes

        liblog = (cdll or ctypes.CDLL)("liblog.so")
        write = liblog.__android_log_write
        write.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p]
    except (OSError, AttributeError, ImportError):
        return False
    sys.stdout = LogcatStream(write, INFO, "python.stdout")
    sys.stderr = LogcatStream(write, WARN, "python.stderr")
    return True
