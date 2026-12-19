"""`mobix new`: create a ready-to-run project."""

from __future__ import annotations

import os
import re
import shutil
import struct
import zlib
from pathlib import Path

TEMPLATE_DIR = Path(__file__).parent / "project_template"
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,48}$")


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def create_project(name: str, directory: str | None = None, app_id: str | None = None,
                   org: str | None = None) -> Path:
    if not _NAME_RE.match(name):
        raise ValueError("Project name must start with a letter and use only letters, digits, '-' or '_'")
    target = Path(directory or name).resolve()
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"{target} already exists and is not empty")
    slug = slugify(name)
    app_id = app_id or f"com.example.{slug.replace('_', '')}"
    if not re.match(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$", app_id):
        raise ValueError(f"'{app_id}' is not a valid Android package name (e.g. com.mycompany.notes)")
    values = {
        "project_name": slug,
        "app_name": name.replace("_", " ").replace("-", " ").title(),
        "app_id": app_id,
        "org_name": org or app_id.split(".")[1].title(),
    }
    target.mkdir(parents=True, exist_ok=True)
    for src in TEMPLATE_DIR.rglob("*"):
        if "__pycache__" in src.parts:
            continue
        rel = src.relative_to(TEMPLATE_DIR)
        dest = target / ("." + rel.name if rel.name == "gitignore" else rel)
        if src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            text = src.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copy2(src, dest)
            continue
        for key, val in values.items():
            text = text.replace("{{" + key + "}}", val)
        dest.write_text(text, encoding="utf-8")
    (target / "assets").mkdir(exist_ok=True)
    icon = target / "assets" / "icon.png"
    if not icon.exists():
        icon.write_bytes(make_icon_png())
    return target


def make_icon_png(size: int = 512) -> bytes:
    """A simple default app icon (indigo square, white ring) without Pillow."""
    rows = []
    c = (size - 1) / 2
    r_out, r_in = size * 0.30, size * 0.19
    for y in range(size):
        row = bytearray(b"\x00")
        for x in range(size):
            t = (x + y) / (2 * size)
            bg = (int(79 - 40 * t), int(70 - 30 * t), int(229 - 60 * t))
            d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            row += bytes((255, 255, 255)) if r_in <= d <= r_out else bytes(bg)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def find_project(start: str | None = None) -> Path:
    """The folder with main.py and settings.py, at or above `start`."""
    here = Path(start or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "main.py").exists() and (folder / "settings.py").exists():
            return folder
    raise FileNotFoundError("Not inside a Mobix project (no main.py + settings.py found). "
                            "Run 'mobix new <name>' first, or cd into your project.")
