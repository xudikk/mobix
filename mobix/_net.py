"""Finding this computer from a phone: its Wi-Fi address, Windows' firewall, a USB cable.

`mobix runserver --phone` needs the phone to open a connection to this computer. Three things stop
that quietly: the wrong address (a computer with VirtualBox, WSL or a VPN has several), Windows
Firewall, and a Wi-Fi that keeps its devices apart. This module finds the first two and offers a way
around the third (`runserver --usb`).
"""

from __future__ import annotations

import ipaddress
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

VIRTUAL = re.compile(r"virtual|vmware|vbox|hyper-v|vethernet|wsl|docker|br-|veth|loopback|tap|tun|vpn|wireguard|tailscale|"
                     r"zerotier|hamachi|radmin|bluetooth|npcap|utun|warp|nordlynx|proton", re.I)


UNLIKELY = 40       # scores below it: a virtual network or a VPN, not the Wi-Fi


class Address(NamedTuple):
    ip: str
    name: str           # "Wi-Fi", "Ethernet 2", "wlan0"
    score: int          # higher: more likely the network the phone is on


def score(ip: str, name: str = "", wifi: bool = False, gateway: bool = False, routed: bool = False) -> int:
    """How likely a phone on the same Wi-Fi reaches this address. Below 0: never."""
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return -1
    if a.is_loopback or a.is_link_local or a.is_unspecified:
        return -1
    points = 10 if a.is_private else 1
    points += 20 if gateway else 0          # a network with a way out: a home router, not a virtual switch
    points += 8 if wifi or re.search(r"wi-?fi|wlan|wlp|беспровод", name, re.I) else 0
    points += 4 if routed else 0
    if VIRTUAL.search(name):
        points -= 40
    return points + UNLIKELY


def _routed_ip() -> str:
    """The address this computer uses to go out (no packet is sent)."""
    for target in ("192.168.255.255", "8.8.8.8", "10.255.255.255"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((target, 9))
            ip = s.getsockname()[0]
            if not ip.startswith(("127.", "0.")):
                return ip
        except OSError:
            pass
        finally:
            s.close()
    return ""


def _windows_adapters() -> list[tuple[str, str, bool, bool]]:
    """(ip, name, is Wi-Fi, has a gateway) of each connected adapter, from Windows itself."""
    import ctypes
    from ctypes import wintypes as w

    class SockAddr(ctypes.Structure):
        _fields_ = [("addr", ctypes.c_void_p), ("length", ctypes.c_int)]

    class Unicast(ctypes.Structure):
        pass
    Unicast._fields_ = [("length", w.ULONG), ("flags", w.DWORD), ("next", ctypes.POINTER(Unicast)), ("address", SockAddr)]

    class Gateway(ctypes.Structure):
        pass
    Gateway._fields_ = [("length", w.ULONG), ("reserved", w.DWORD), ("next", ctypes.POINTER(Gateway)), ("address", SockAddr)]

    class Adapter(ctypes.Structure):
        pass
    Adapter._fields_ = [
        ("length", w.ULONG), ("index", w.DWORD), ("next", ctypes.POINTER(Adapter)), ("adapter_name", ctypes.c_char_p),
        ("unicast", ctypes.POINTER(Unicast)), ("anycast", ctypes.c_void_p), ("multicast", ctypes.c_void_p),
        ("dns", ctypes.c_void_p), ("dns_suffix", ctypes.c_wchar_p), ("description", ctypes.c_wchar_p),
        ("friendly_name", ctypes.c_wchar_p), ("physical", ctypes.c_ubyte * 8), ("physical_length", w.DWORD),
        ("flags", w.DWORD), ("mtu", w.DWORD), ("if_type", w.DWORD), ("oper_status", ctypes.c_int),
        ("ipv6_index", w.DWORD), ("zone_indices", w.DWORD * 16), ("prefix", ctypes.c_void_p),
        ("transmit_speed", ctypes.c_uint64), ("receive_speed", ctypes.c_uint64), ("wins", ctypes.c_void_p),
        ("gateway", ctypes.POINTER(Gateway))]

    def ipv4(sa: SockAddr) -> str:
        raw = ctypes.string_at(sa.addr, 8)
        return socket.inet_ntoa(raw[4:8]) if int.from_bytes(raw[:2], "little") == socket.AF_INET else ""

    call = ctypes.WinDLL("iphlpapi").GetAdaptersAddresses
    call.argtypes = [w.ULONG, w.ULONG, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(w.ULONG)]
    size = w.ULONG(32768)
    for _ in range(4):
        buf = ctypes.create_string_buffer(size.value)
        code = call(socket.AF_INET, 0x80, None, buf, ctypes.byref(size))      # 0x80: gateways too
        if code != 111:                                                        # 111: buffer too small
            break
    if code != 0:
        return []
    found = []
    a = ctypes.cast(buf, ctypes.POINTER(Adapter))
    while a:
        ad = a.contents
        if ad.oper_status == 1:
            gateways, g = [], ad.gateway
            while g:
                gateways.append(ipv4(g.contents.address))
                g = g.contents.next
            u = ad.unicast
            while u:
                ip = ipv4(u.contents.address)
                if ip:
                    label = ad.friendly_name or ""
                    if VIRTUAL.search(ad.description or "") and not VIRTUAL.search(label):
                        label += f" ({ad.description})"
                    found.append((ip, label, ad.if_type == 71, any(gateways)))
                u = u.contents.next
        a = ad.next
    return found


def _unix_adapters() -> list[tuple[str, str, bool, bool]]:
    found = []
    try:
        if shutil.which("ip"):
            routes = subprocess.run(["ip", "-4", "route", "show", "default"], capture_output=True, text=True, timeout=3).stdout
            out = subprocess.run(["ip", "-4", "-o", "addr"], capture_output=True, text=True, timeout=3).stdout
            for m in re.finditer(r"^\d+:\s+(\S+)\s+inet ([\d.]+)", out, re.M):
                found.append((m[2], m[1], m[1].startswith("wl"), f"dev {m[1]} " in routes + " "))
        elif shutil.which("ifconfig"):
            name = ""
            for line in subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=3).stdout.splitlines():
                if line and not line[0].isspace():
                    name = line.split(":")[0]
                elif m := re.search(r"inet (?:addr:)?([\d.]+)", line):
                    found.append((m[1], name, False, False))
    except (OSError, subprocess.SubprocessError):
        pass
    return found


def addresses() -> list[Address]:
    """This computer's addresses a phone could use, the most likely first."""
    try:
        adapters = _windows_adapters() if os.name == "nt" else _unix_adapters()
    except Exception:       # never a reason not to start
        adapters = []
    routed = _routed_ip()
    if routed and routed not in [a[0] for a in adapters]:
        adapters.append((routed, "", False, False))
    found = [Address(ip, name, score(ip, name, wifi, gateway, ip == routed)) for ip, name, wifi, gateway in adapters]
    return sorted((a for a in found if a.score >= 0), key=lambda a: -a.score)


def free_port(port: int, host: str = "0.0.0.0", tries: int = 20) -> int:
    """``port``, or the next one nobody listens on (another runserver may still be open)."""
    for p in range(port, port + tries):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if os.name == "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, p))
            return p
        except OSError:
            continue
        finally:
            s.close()
    return port


# --------------------------------------------------------------- Windows Firewall

_FIREWALL = r"""
$ErrorActionPreference = 'Stop'
$fw = New-Object -ComObject HNetCfg.FwPolicy2
$now = $fw.CurrentProfileTypes
$on = $false
foreach ($p in 1, 2, 4) { if (($now -band $p) -and $fw.FirewallEnabled($p)) { $on = $true } }
if (-not $on) { 'off'; exit }
$allow = $false; $block = $false
foreach ($r in $fw.Rules) {
  if (-not $r.Enabled -or $r.Direction -ne 1 -or -not ($r.Profiles -band $now)) { continue }
  if ($r.Protocol -ne 6 -and $r.Protocol -ne 256) { continue }
  $app = $r.ApplicationName
  $ports = $r.LocalPorts
  $any = (-not $ports) -or ($ports -eq '*')
  if (-not $app -and $any) { continue }
  if ($app -and ([Environment]::ExpandEnvironmentVariables($app) -ne $env:MOBIX_FW_EXE)) { continue }
  if (-not $any -and -not (($ports -split ',') -contains $env:MOBIX_FW_PORT)) { continue }
  if ($r.Action -eq 0) { $block = $true } else { $allow = $true }
}
if ($block) { 'block' } elseif ($allow) { 'allow' } else { 'none' }
"""


def _python_exe() -> str:
    """The python.exe that really runs (a venv's is a starter for it): the one the firewall sees."""
    return os.path.realpath(getattr(sys, "_base_executable", None) or sys.executable)


def firewall_status(port: int, timeout: float = 12) -> str:
    """What Windows Firewall does with phones calling this Python on ``port``:
    'off', 'allow', 'block' (a rule forbids it), 'none' (no rule: blocked), or 'unknown'."""
    if os.name != "nt":
        return "unknown"
    env = dict(os.environ, MOBIX_FW_EXE=_python_exe(), MOBIX_FW_PORT=str(port))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _FIREWALL], env=env,
                           capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    words = r.stdout.split()
    return words[-1] if words and words[-1] in ("off", "allow", "block", "none") else "unknown"


def firewall_commands(port: int, blocked: bool) -> list[str]:
    """The netsh commands that let phones of this network (and nobody else) reach ``port``."""
    commands = []
    if blocked:   # a rule that forbids wins over one that allows, so it has to go
        commands.append(f'netsh advfirewall firewall delete rule name=all dir=in program="{_python_exe()}"')
    commands.append(f'netsh advfirewall firewall add rule name="Mobix {port}" dir=in action=allow protocol=TCP '
                    f"localport={port} remoteip=localsubnet profile=any")
    return commands


def open_firewall(port: int, blocked: bool) -> bool:
    """Run ``firewall_commands`` as administrator: Windows asks the user first (the UAC window)."""
    line = " & ".join(firewall_commands(port, blocked))
    script = ("$p = Start-Process cmd.exe -ArgumentList $env:MOBIX_FW_LINE -Verb RunAs -WindowStyle Hidden -Wait -PassThru; "
              "exit $p.ExitCode")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script], timeout=120, capture_output=True,
                           env=dict(os.environ, MOBIX_FW_LINE=f'/c "{line}"'))
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


# --------------------------------------------------------------------------- USB

PREVIEW_ID = "dev.mobix.preview"


class UsbError(Exception):
    pass


def find_adb() -> str | None:
    """Android's adb: from the SDK Mobix builds with, or on PATH."""
    from .toolchain import find_sdk

    sdk = find_sdk()
    exe = "adb.exe" if os.name == "nt" else "adb"
    if sdk and (sdk / "platform-tools" / exe).exists():
        return str(sdk / "platform-tools" / exe)
    return shutil.which("adb")


def _adb(adb: str, *args: str, timeout: float = 60) -> tuple[int, str]:
    try:
        r = subprocess.run([adb, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, (r.stdout + r.stderr).strip()


def usb_device(adb: str) -> str:
    """The serial of the phone on the cable; a UsbError that says what to do when there is none."""
    _, out = _adb(adb, "devices")
    rows = [line.split("\t") for line in out.splitlines() if "\t" in line]
    ready = [r[0] for r in rows if r[1].strip() == "device"]
    if ready:
        real = [s for s in ready if not s.startswith("emulator-")]
        return (real or ready)[0]
    if any("unauthorized" in r[1] for r in rows):
        raise UsbError("The phone asks whether to trust this computer: tap Allow on its screen and run this again.")
    raise UsbError("No phone found on the USB cable. On the phone: Settings → About phone → tap Build number 7 times, "
                   "then Settings → Developer options → turn on USB debugging. Plug the cable in and run this again.")


def install_apk(adb: str, serial: str, apk: Path, app_id: str) -> None:
    """Install over what is there. An app signed with another key can't be updated: say so."""
    code, out = _adb(adb, "-s", serial, "install", "-r", str(apk), timeout=300)
    if code == 0 and "Failure" not in out:
        return
    if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in out or "signatures do not match" in out:
        raise UsbError(f"The phone has {app_id} signed with another key, and Android won't update it. "
                       "Remove that app from the phone (its data goes too) and run this again.")
    if "INSTALL_FAILED_VERSION_DOWNGRADE" in out:
        raise UsbError(f"The phone has a newer version of {app_id}. Raise BUILD_NUMBER in settings.py, or remove the app.")
    if "USER_RESTRICTED" in out:
        raise UsbError("The phone refused the install. On Xiaomi / Redmi / POCO turn on Developer options → "
                       "Install via USB, then run this again.")
    raise UsbError(f"Installing on the phone failed: {out[-400:]}")


def phone_abi(adb: str, serial: str) -> str:
    """The phone's CPU type: arm64-v8a, armeabi-v7a, x86_64."""
    return _adb(adb, "-s", serial, "shell", "getprop", "ro.product.cpu.abi")[1].strip()


def phone_name(adb: str, serial: str) -> str:
    return _adb(adb, "-s", serial, "shell", "getprop", "ro.product.model")[1].strip() or serial


def usb_forward(adb: str, serial: str, port: int) -> None:
    """The phone's own 127.0.0.1:port becomes this computer's, through the cable."""
    code, out = _adb(adb, "-s", serial, "reverse", f"tcp:{port}", f"tcp:{port}")
    if code != 0:
        raise UsbError(f"adb could not forward port {port}: {out[-300:]}")


def has_app(adb: str, serial: str, app_id: str) -> str:
    """The installed version of an app on the phone, or an empty string."""
    code, out = _adb(adb, "-s", serial, "shell", "dumpsys", "package", app_id)
    m = re.search(r"versionName=(\S+)", out) if code == 0 else None
    return m[1] if m else ""


def open_link(adb: str, serial: str, link: str, app_id: str = PREVIEW_ID) -> bool:
    code, out = _adb(adb, "-s", serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", link, app_id)
    return code == 0 and "Error" not in out


def start_app(adb: str, serial: str, app_id: str) -> bool:
    code, out = _adb(adb, "-s", serial, "shell", "monkey", "-p", app_id, "-c", "android.intent.category.LAUNCHER", "1")
    return code == 0 and "No activities" not in out


def preview_apk(version: str) -> Path:
    """Mobix Preview of this Mobix version, downloaded once from its GitHub release."""
    from ._download import fetch_archive
    from .cli import PREVIEW_APK

    dest = Path.home() / ".mobix" / "preview" / version / "mobix-preview.zip"
    apk = dest.with_suffix(".apk")
    if not apk.exists():
        print("  Downloading Mobix Preview for the phone (once) …", flush=True)
        fetch_archive(PREVIEW_APK.format(version=version), dest, "Mobix Preview").replace(apk)
    return apk


__all__ = ["addresses", "free_port", "firewall_status", "open_firewall", "firewall_commands", "find_adb", "usb_device"]
