"""`mobix new`: create a ready-to-run project."""

from __future__ import annotations

import os
import re
import shutil
import struct
import zlib
from pathlib import Path

TEMPLATES_DIR = Path(__file__).parent / "templates"
TEMPLATE_DIR = TEMPLATES_DIR  # backwards compatibility

TEMPLATES = {
    "blank": "An empty app: home and settings tabs, accounts and admin turned on.",
    "notes": "Notes with a detail screen, search-free and simple.",
    "todo": "A to-do list with priorities and All / Active / Done tabs.",
    "crud": "A contacts book: list, search, create, edit, delete (ModelForm).",
    "shop": "Catalog with categories, product page, cart, checkout and orders.",
    "chat": "A chat screen with replies from a server or a demo bot (background work).",
}
DEFAULT_TEMPLATE = "blank"
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,48}$")


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _render(text: str, values: dict[str, str]) -> str:
    for key, val in values.items():
        text = text.replace("{{" + key + "}}", val)
    return text


def _copy_tree(src_root: Path, target: Path, values: dict[str, str]) -> None:
    for src in sorted(src_root.rglob("*")):
        if "__pycache__" in src.parts or src.suffix == ".pyc":
            continue
        rel = src.relative_to(src_root)
        if rel.name == "settings_extra.py":
            continue
        dest = target / ("." + rel.name if rel.name == "gitignore" else rel)
        if src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".json" and "locale" in rel.parts and dest.exists():
            import json  # merge translations: template strings on top of the base ones
            merged = json.loads(dest.read_text(encoding="utf-8"))
            merged.update(json.loads(src.read_text(encoding="utf-8")))
            dest.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
            continue
        try:
            dest.write_text(_render(src.read_text(encoding="utf-8"), values), encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copy2(src, dest)


def create_project(name: str, directory: str | None = None, app_id: str | None = None,
                   org: str | None = None, template: str = DEFAULT_TEMPLATE) -> Path:
    if template not in TEMPLATES:
        raise ValueError(f"Unknown template '{template}'. Choose one of: {', '.join(TEMPLATES)}")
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
        "template": template,
    }
    target.mkdir(parents=True, exist_ok=True)
    _copy_tree(TEMPLATES_DIR / "_base", target, values)
    _copy_tree(TEMPLATES_DIR / template, target, values)
    extra = TEMPLATES_DIR / template / "settings_extra.py"
    if extra.exists():
        with open(target / "settings.py", "a", encoding="utf-8") as fh:
            fh.write(_render(extra.read_text(encoding="utf-8"), values))
    (target / "assets").mkdir(exist_ok=True)
    icon = target / "assets" / "icon.png"
    if not icon.exists():
        icon.write_bytes(make_icon_png())
    return target


_APP_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
RESERVED_APP_NAMES = {"mobix", "models", "views", "urls", "settings", "main", "assets", "locale", "test", "build", "dist"}


def create_app(project: Path, name: str) -> list[str]:
    """`mobix startapp <name>`: a package with models, views and urls, wired into the project.

    Returns the list of changes made to settings.py and urls.py (empty items are
    left for the user to do by hand, with instructions printed by the CLI).
    """
    import importlib.util
    import keyword

    if not _APP_RE.match(name) or keyword.iskeyword(name) or name in RESERVED_APP_NAMES:
        raise ValueError("App name must be lowercase letters, digits or '_', start with a letter, "
                         "and not be a Python keyword or a reserved name")
    if importlib.util.find_spec(name) is not None and not (project / name).exists():
        raise ValueError(f"'{name}' clashes with an installed Python module; pick another name")
    target = project / name
    if target.exists():
        raise FileExistsError(f"{target} already exists")
    values = {"app": name, "App": "".join(p.title() for p in name.split("_")),
              "Title": name.replace("_", " ").title()}
    target.mkdir()
    _copy_tree(TEMPLATES_DIR / "_app", target, values)
    done = []
    settings_py = project / "settings.py"
    text = settings_py.read_text(encoding="utf-8")
    m = re.search(r"^INSTALLED_APPS\s*=\s*\[(.*?)\]", text, re.S | re.M)
    if m and f'"{name}"' not in m.group(1):
        inner = m.group(1).rstrip()
        new_inner = (inner + ", " if inner.strip() else "") + f'"{name}"'
        text = text[:m.start(1)] + new_inner + text[m.end(1):]
        settings_py.write_text(text, encoding="utf-8")
        done.append(f'Added "{name}" to INSTALLED_APPS in settings.py')
    elif not m:
        settings_py.write_text(text + f'\nINSTALLED_APPS = ["{name}"]\n', encoding="utf-8")
        done.append(f'Added INSTALLED_APPS = ["{name}"] to settings.py')
    urls_py = project / "urls.py"
    if urls_py.exists():
        text = urls_py.read_text(encoding="utf-8")
        m = re.search(r"^urlpatterns\s*=\s*\[(.*?)^\]", text, re.S | re.M)
        if m and f'include("{name}.urls")' not in text:
            insert = f'    *include("{name}.urls"),\n'
            text = text[:m.end(1)] + insert + text[m.end(1):]
            if not re.search(r"^from mobix import .*\binclude\b", text, re.M):
                text = re.sub(r"^from mobix import (.*)$", lambda mm: f"from mobix import {mm.group(1)}, include",
                              text, count=1, flags=re.M)
            urls_py.write_text(text, encoding="utf-8")
            done.append(f'Added *include("{name}.urls") to urls.py')
    return done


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
