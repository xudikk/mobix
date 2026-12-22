"""`mobix runserver --phone` and `--usb`: the messages in the terminal, the QR code, the firewall question.

A phone that can't connect must never end in silence. The terminal says when a phone arrives, and
when none does it says what to check, in the order that solves it most often.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from typing import Any, Callable

from . import __version__

HINT_AFTER = 45.0        # seconds without a phone before the terminal helps


def _bold(text: str) -> str:
    return f"\033[1m{text}\033[0m"


def _code(url: str) -> None:
    try:
        import segno

        segno.make(url, error="l").terminal(compact=True, border=2)
    except Exception:     # no QR library, or a terminal that can't draw it: the address is enough
        pass


def firewall_help(port: int, status: str) -> list[str]:
    """What to do about Windows Firewall, in words, when the question was not answered with yes."""
    from ._net import firewall_commands

    return ["Windows Firewall stops the phone. Open a terminal as administrator (Start → type cmd → Run as administrator) "
            "and run:"] + [f"  {c}" for c in firewall_commands(port, status == "block")]


def check_firewall(port: int, status: str) -> str:
    """Windows only: ask before changing anything. Returns the status after it."""
    from . import _net
    from .term import ask_yes_no

    if status not in ("block", "none"):
        return status
    print("\n  " + _bold("Windows Firewall blocks your phone from reaching this computer."))
    if status == "block":
        print("    It has a rule that forbids Python to accept connections (made when its window was closed or cancelled).")
        print("    Yes removes the firewall rules of this python.exe and opens the port below instead.")
    if not sys.stdin.isatty():
        print("\n".join("    " + line for line in firewall_help(port, status)))
        return status
    if ask_yes_no(f"  Open port {port} for devices on your own Wi-Fi? Windows will ask you to confirm. [y/N]: "):
        if _net.open_firewall(port, status == "block") and _net.firewall_status(port) in ("allow", "unknown"):
            print("  ✔ The phone can reach this computer now.")
            return "allow"
        print("  ! The firewall was not changed.")
    print("\n".join("    " + line for line in firewall_help(port, status)))
    print("    Or use the cable, which needs no Wi-Fi and no firewall: mobix runserver --usb")
    return status


def print_address(port: int, token: str) -> str:
    """The QR code and the address to type. Returns the address."""
    from ._net import UNLIKELY, addresses

    found = addresses()
    if not found:
        print("\n  ! This computer is on no network. Connect it to the same Wi-Fi as the phone, or use the cable: "
              "mobix runserver --usb")
        return ""
    best = found[0]
    url = f"http://{best.ip}:{port}/{token}"
    print(f"\n  {_bold('📱 On your phone')} (on the same Wi-Fi as this computer{f': {best.name}' if best.name else ''}) "
          "scan this with the camera:")
    _code(url)
    print(f"     \033[1;36m{url}\033[0m")
    others = [a for a in found[1:] if a.score >= UNLIKELY][:3]
    if others:
        print("     Doesn't open? This computer has other addresses too: "
              + ", ".join(f"{a.ip}:{port}/{token}" + (f" ({a.name})" if a.name else "") for a in others))
    print("     The page that opens leads into Mobix Preview, and to its download the first time.")
    print("     Every save reloads the phone too. Without the code after the / nobody else on the Wi-Fi gets in.\n")
    return f"{best.ip}:{port}/{token}"


def no_phone_help(port: int, address: str, firewall: str) -> list[str]:
    """Said once, when no phone has arrived for a while."""
    lines = ["No phone has reached this computer yet. If you are trying, check in this order:",
             f"1. Open http://{address} in the phone's browser. If the page opens, the connection is fine and "
             "only Mobix Preview is missing.",
             "2. The phone is on the same Wi-Fi, not on mobile data or a guest network, and its VPN is off."]
    if os.name == "nt" and firewall != "allow":
        lines.append(f"3. Windows Firewall lets port {port} in (Mobix asks about it when it can tell).")
        lines.append("4. Some routers keep devices apart. Use the USB cable instead: mobix runserver --usb")
    else:
        lines.append(f"3. This computer's firewall lets port {port} in.")
        lines.append("4. Some routers keep devices apart. Use the USB cable instead: mobix runserver --usb")
    return lines


def watcher(port: int) -> Callable[[str, str, str], None]:
    """Called by the server when it listens, and when a phone opens the page, connects or leaves."""
    seen = threading.Event()
    state: dict[str, Any] = {"browser": 0.0}
    address = os.environ.get("MOBIX_PHONE_ADDRESS", "")
    usb = os.environ.get("MOBIX_USB") == "1"

    def remind() -> None:
        if seen.wait(HINT_AFTER) or usb or not address:
            return
        print("\n  " + "\n    ".join(no_phone_help(port, address, os.environ.get("MOBIX_FIREWALL", ""))) + "\n", flush=True)

    def event(what: str, who: str, detail: str) -> None:
        if what == "listening":
            threading.Thread(target=remind, daemon=True).start()
        elif what == "browser":
            seen.set()
            if time.monotonic() - state["browser"] > 5:
                print(f"  ✔ {who} opened the page in its browser: the connection works.", flush=True)
            state["browser"] = time.monotonic()
        elif what == "connected":
            seen.set()
            print(f"  ✔ Phone connected: {'USB cable' if usb and who.startswith('127.') else who}"
                  + (f" ({detail})" if detail else ""), flush=True)
        elif what == "left":
            print(f"  • Phone left: {'USB cable' if usb and who.startswith('127.') else who}", flush=True)
    return event


def start_usb(port: int, token: str) -> str:
    """The cable: forward the port, install Mobix Preview if it is missing or old. Returns the phone's serial."""
    from . import _net

    adb = _net.find_adb()
    if not adb:
        raise SystemExit("  The USB mode needs Android's adb, which comes with the Android tools: run "
                         "'mobix build apk' once, or install Android platform-tools, and try again.")
    try:
        serial = _net.usb_device(adb)
        _net.usb_forward(adb, serial, port)
        installed = _net.has_app(adb, serial, _net.PREVIEW_ID)
        if installed != __version__:
            try:
                _net.install_apk(adb, serial, _net.preview_apk(__version__), _net.PREVIEW_ID)
                print("  ✔ Mobix Preview installed on the phone.")
            except (_net.UsbError, OSError) as e:
                if not installed:
                    raise
                print(f"  ! Mobix Preview {installed} stays on the phone: {e}")
    except (_net.UsbError, OSError) as e:
        raise SystemExit(f"  {e}") from None
    print(f"  ✔ Phone on the cable: {serial}")

    def open_app() -> None:        # when the server is up
        import socket

        for _ in range(150):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.1)
        if not _net.open_link(adb, serial, f"mobix://127.0.0.1:{port}/{token}"):
            print(f"  ! Open Mobix Preview on the phone and connect to 127.0.0.1:{port}/{token}", flush=True)
    threading.Thread(target=open_app, daemon=True).start()
    return serial


__all__ = ["watcher", "print_address", "check_firewall", "start_usb", "no_phone_help"]
