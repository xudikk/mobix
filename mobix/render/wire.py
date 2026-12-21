"""Mobix's wire format between Python and the Flutter client.

The bytes are MessagePack (a compact binary JSON), written and read here without
any third-party package. Every message is a 4-byte big-endian length followed by
one encoded value. A reference to a control is the extension type 1 holding its
id, so a parent points at its children without copying them.
"""

from __future__ import annotations

import struct
from typing import Any

REF = 1          # extension type: a control id


class Ref:
    __slots__ = ("id",)

    def __init__(self, id: int) -> None:
        self.id = id

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Ref) and other.id == self.id

    def __hash__(self) -> int:
        return hash(("ref", self.id))

    def __repr__(self) -> str:
        return f"Ref({self.id})"


_pack_d = struct.Struct(">d").pack
_pack_B = struct.Struct(">B").pack
_pack_H = struct.Struct(">H").pack
_pack_I = struct.Struct(">I").pack
_pack_Q = struct.Struct(">Q").pack
_pack_b = struct.Struct(">b").pack
_pack_h = struct.Struct(">h").pack
_pack_i = struct.Struct(">i").pack
_pack_q = struct.Struct(">q").pack


def _int(n: int, out: list[bytes]) -> None:
    if 0 <= n < 128:
        out.append(bytes((n,)))
    elif -32 <= n < 0:
        out.append(bytes((n & 0xFF,)))
    elif 0 <= n <= 0xFF:
        out.append(b"\xcc" + _pack_B(n))
    elif 0 <= n <= 0xFFFF:
        out.append(b"\xcd" + _pack_H(n))
    elif 0 <= n <= 0xFFFFFFFF:
        out.append(b"\xce" + _pack_I(n))
    elif n > 0:
        out.append(b"\xcf" + _pack_Q(n))
    elif n >= -128:
        out.append(b"\xd0" + _pack_b(n))
    elif n >= -32768:
        out.append(b"\xd1" + _pack_h(n))
    elif n >= -(2 ** 31):
        out.append(b"\xd2" + _pack_i(n))
    else:
        out.append(b"\xd3" + _pack_q(n))


def _str(s: str, out: list[bytes]) -> None:
    b = s.encode("utf-8")
    n = len(b)
    if n < 32:
        out.append(bytes((0xA0 | n,)))
    elif n <= 0xFF:
        out.append(b"\xd9" + _pack_B(n))
    elif n <= 0xFFFF:
        out.append(b"\xda" + _pack_H(n))
    else:
        out.append(b"\xdb" + _pack_I(n))
    out.append(b)


def _enc(v: Any, out: list[bytes]) -> None:
    t = type(v)
    if t is str:
        _str(v, out)
    elif v is None:
        out.append(b"\xc0")
    elif t is bool:
        out.append(b"\xc3" if v else b"\xc2")
    elif t is int:
        _int(v, out)
    elif t is float:
        if v.is_integer() and -(2 ** 31) <= v < 2 ** 31:
            _int(int(v), out)     # 16.0 -> 16: smaller, and Dart reads both as num
        else:
            out.append(b"\xcb" + _pack_d(v))
    elif t is list or t is tuple:
        n = len(v)
        if n < 16:
            out.append(bytes((0x90 | n,)))
        elif n <= 0xFFFF:
            out.append(b"\xdc" + _pack_H(n))
        else:
            out.append(b"\xdd" + _pack_I(n))
        for x in v:
            _enc(x, out)
    elif t is dict:
        n = len(v)
        if n < 16:
            out.append(bytes((0x80 | n,)))
        elif n <= 0xFFFF:
            out.append(b"\xde" + _pack_H(n))
        else:
            out.append(b"\xdf" + _pack_I(n))
        for k, x in v.items():
            _enc(k, out)
            _enc(x, out)
    elif t is Ref:
        out.append(b"\xd6" + bytes((REF,)) + _pack_I(v.id))   # fixext 4
    elif t is bytes or t is bytearray:
        n = len(v)
        out.append((b"\xc4" + _pack_B(n)) if n <= 0xFF else (b"\xc5" + _pack_H(n)) if n <= 0xFFFF
                   else (b"\xc6" + _pack_I(n)))
        out.append(bytes(v))
    elif isinstance(v, str):          # str enums
        _str(str.__str__(v), out)
    elif isinstance(v, bool):
        out.append(b"\xc3" if v else b"\xc2")
    elif isinstance(v, int):          # int enums / flags
        _int(int(v), out)
    elif isinstance(v, float):
        _enc(float(v), out)
    else:
        raise TypeError(f"Can't send {t.__name__} to the client")


def encode(value: Any) -> bytes:
    out: list[bytes] = []
    _enc(value, out)
    return b"".join(out)


def frame(value: Any) -> bytes:
    body = encode(value)
    return _pack_I(len(body)) + body


class _Reader:
    __slots__ = ("b", "i")

    def __init__(self, b: bytes) -> None:
        self.b = b
        self.i = 0

    def take(self, n: int) -> bytes:
        s = self.b[self.i:self.i + n]
        self.i += n
        return s

    def read(self) -> Any:  # noqa: C901 - one branch per MessagePack type
        b = self.b
        c = b[self.i]
        self.i += 1
        if c <= 0x7F:
            return c
        if c >= 0xE0:
            return c - 0x100
        if 0xA0 <= c <= 0xBF:
            return self.take(c & 0x1F).decode("utf-8")
        if 0x90 <= c <= 0x9F:
            return [self.read() for _ in range(c & 0x0F)]
        if 0x80 <= c <= 0x8F:
            return {self.read(): self.read() for _ in range(c & 0x0F)}
        if c == 0xC0:
            return None
        if c == 0xC2:
            return False
        if c == 0xC3:
            return True
        fmt = {0xCC: ">B", 0xCD: ">H", 0xCE: ">I", 0xCF: ">Q", 0xD0: ">b", 0xD1: ">h", 0xD2: ">i",
               0xD3: ">q", 0xCA: ">f", 0xCB: ">d"}.get(c)
        if fmt:
            size = struct.calcsize(fmt)
            return struct.unpack(fmt, self.take(size))[0]
        if c in (0xD9, 0xDA, 0xDB):
            n = struct.unpack({0xD9: ">B", 0xDA: ">H", 0xDB: ">I"}[c], self.take({0xD9: 1, 0xDA: 2, 0xDB: 4}[c]))[0]
            return self.take(n).decode("utf-8")
        if c in (0xC4, 0xC5, 0xC6):
            n = struct.unpack({0xC4: ">B", 0xC5: ">H", 0xC6: ">I"}[c], self.take({0xC4: 1, 0xC5: 2, 0xC6: 4}[c]))[0]
            return self.take(n)
        if c in (0xDC, 0xDD):
            n = struct.unpack(">H" if c == 0xDC else ">I", self.take(2 if c == 0xDC else 4))[0]
            return [self.read() for _ in range(n)]
        if c in (0xDE, 0xDF):
            n = struct.unpack(">H" if c == 0xDE else ">I", self.take(2 if c == 0xDE else 4))[0]
            return {self.read(): self.read() for _ in range(n)}
        if c == 0xD6:
            kind = self.take(1)[0]
            data = self.take(4)
            return Ref(struct.unpack(">I", data)[0]) if kind == REF else data
        raise ValueError(f"Unknown byte 0x{c:02x} in a message")


def decode(data: bytes) -> Any:
    return _Reader(data).read()
