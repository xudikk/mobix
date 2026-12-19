"""Terminal helpers for the `mobix` command."""

from __future__ import annotations

import getpass
import sys


def ask_secret(prompt: str) -> str:
    """Read a password and show one * per character typed (Backspace works).

    Falls back to a hidden prompt when the terminal can't be put in raw mode
    (pipes, some IDE consoles).
    """
    if not sys.stdin.isatty():
        return getpass.getpass(prompt)
    if sys.platform == "win32":
        return _ask_windows(prompt)
    try:
        import termios
        import tty
    except ImportError:
        return getpass.getpass(prompt)
    fd = sys.stdin.fileno()
    try:
        old = termios.tcgetattr(fd)
    except termios.error:
        return getpass.getpass(prompt)
    sys.stdout.write(prompt)
    sys.stdout.flush()
    chars: list[str] = []
    try:
        tty.setraw(fd)
        while True:
            ch = sys.stdin.read(1)
            if ch in ("\r", "\n"):
                break
            if ch == "\x03":            # Ctrl+C
                raise KeyboardInterrupt
            if ch == "\x04" and not chars:  # Ctrl+D on an empty line
                raise EOFError
            if ch in ("\x7f", "\b"):
                if chars:
                    chars.pop()
                    sys.stdout.write("\b \b")
            elif ch == "\x1b":          # arrow keys and other escape sequences: ignore
                continue
            elif ch.isprintable():
                chars.append(ch)
                sys.stdout.write("*")
            sys.stdout.flush()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write("\n")
        sys.stdout.flush()
    return "".join(chars)


def _ask_windows(prompt: str) -> str:
    import msvcrt

    sys.stdout.write(prompt)
    sys.stdout.flush()
    chars: list[str] = []
    while True:
        ch = msvcrt.getwch()
        if ch in ("\r", "\n"):
            break
        if ch == "\x03":
            raise KeyboardInterrupt
        if ch == "\b":
            if chars:
                chars.pop()
                sys.stdout.write("\b \b")
        elif ch in ("\x00", "\xe0"):    # arrow and function keys come as two characters
            msvcrt.getwch()
        elif ch.isprintable():
            chars.append(ch)
            sys.stdout.write("*")
        sys.stdout.flush()
    sys.stdout.write("\n")
    sys.stdout.flush()
    return "".join(chars)


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    answer = input(prompt).strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes", "ha", "h", "да", "д")
