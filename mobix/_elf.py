"""Removes debug symbols from an Android .so, the job Gradle needs the 2 GB Android NDK for.

Flutter's engine comes with its symbols (about 165 MB, 11 MB without). A shared library keeps what
the phone loads in its segments; symbols and debug data are extra sections after them. This writes the
file again with the loaded sections only and a new, short section table (Android checks that one is there).
"""

from __future__ import annotations

import struct

SHF_ALLOC = 0x2
SHT_NOBITS = 8


def strip(data: bytes) -> bytes:
    """``data`` without its debug sections, or unchanged when it isn't a little-endian ELF library we know."""
    if data[:4] != b"\x7fELF" or data[5] != 1 or data[4] not in (1, 2):
        return data
    big = data[4] == 2                       # 64-bit
    if big:
        phoff, shoff = struct.unpack_from("<QQ", data, 32)
        phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<HHHHH", data, 54)
        fmt, offs = "<IIQQQQIIQQ", (40, 60, 62)
    else:
        phoff, shoff = struct.unpack_from("<II", data, 28)
        phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<HHHHH", data, 42)
        fmt, offs = "<IIIIIIIIII", (32, 48, 50)
    if not shoff or not shnum or shentsize != struct.calcsize(fmt) or shoff + shnum * shentsize > len(data):
        return data
    # name, type, flags, addr, offset, size, link, info, align, entsize
    sections = [list(struct.unpack_from(fmt, data, shoff + i * shentsize)) for i in range(shnum)]
    names = data[sections[shstrndx][4]:sections[shstrndx][4] + sections[shstrndx][5]]
    keep = [0] + [i for i in range(1, shnum) if sections[i][2] & SHF_ALLOC]
    if len(keep) == shnum - 1:               # only the names' own section is extra: nothing to remove
        return data
    end = phoff + phnum * phentsize
    for i in range(phnum):                   # everything a segment covers stays where it is
        p = phoff + i * phentsize
        offset, size = (struct.unpack_from("<Q", data, p + 8)[0], struct.unpack_from("<Q", data, p + 32)[0]) if big \
            else (struct.unpack_from("<I", data, p + 4)[0], struct.unpack_from("<I", data, p + 16)[0])
        end = max(end, offset + size)
    for i in keep[1:]:
        if sections[i][1] != SHT_NOBITS:
            end = max(end, sections[i][4] + sections[i][5])
    if end > len(data):
        return data
    number = {old: new for new, old in enumerate(keep)}
    table, new_names = [], bytearray(b"\0")
    for i in keep:
        s = list(sections[i])
        if i:
            text = names[s[0]:names.index(b"\0", s[0])]
            s[0] = len(new_names)
            new_names += text + b"\0"
            s[6] = number.get(s[6], 0)                              # link: the string / symbol table it uses
            if s[1] in (4, 9):                                       # RELA, REL: the section they apply to
                s[7] = number.get(s[7], 0)
        table.append(s)
    name_at = len(new_names)
    new_names += b".shstrtab\0"
    out = bytearray(data[:end])
    strings = len(out)
    out += new_names
    out += b"\0" * (-len(out) % 8)
    new_shoff = len(out)
    table.append([name_at, 3, 0, 0, strings, len(new_names), 0, 0, 1, 0])
    for s in table:
        out += struct.pack(fmt, *s)
    struct.pack_into("<Q" if big else "<I", out, offs[0], new_shoff)
    struct.pack_into("<HH", out, offs[1], len(table), len(table) - 1)
    return bytes(out)
