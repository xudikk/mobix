"""`mobix new` and `mobix startapp`: projects and apps laid out like Django's.

    mysite/
    ├── manage.py            python manage.py runserver (or: mobix runserver)
    ├── mysite/
    │   ├── __init__.py
    │   ├── settings.py
    │   └── urls.py
    ├── notes/               an app: mobix startapp notes
    │   ├── __init__.py
    │   ├── admin.py
    │   ├── apps.py
    │   ├── models.py
    │   ├── tests.py
    │   ├── urls.py
    │   └── views.py
    ├── locale/              uz.json, ru.json
    └── assets/              icon.png
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import zlib
from pathlib import Path

TEMPLATES_DIR = Path(__file__).parent / "templates"
TEMPLATE_DIR = TEMPLATES_DIR  # backwards compatibility

# The app each template brings, by template name.
TEMPLATE_APPS = {"blank": "home", "notes": "notes", "todo": "tasks", "crud": "contacts", "shop": "shop", "chat": "chat",
                 "finance": "wallet", "news": "news"}

TEMPLATES = {
    "blank": "A home screen, a profile and settings with light/dark and theme switches.",
    "shop": "A store: banners, categories, product grid, product page, cart, checkout, orders.",
    "chat": "A messenger: chats list, chat bubbles, typing dots, replies from a server or a demo bot.",
    "finance": "A wallet: balance card, spending chart, budgets, transactions, add an expense.",
    "news": "A news reader: top story carousel, topics, article page, bookmarks.",
    "notes": "Notes with a detail screen, simple and calm.",
    "todo": "A to-do list with priorities and All / Active / Done tabs.",
    "crud": "A contacts book: list, search, create, edit, delete (ModelForm).",
}

# The look each template starts with (THEME, THEME_COLOR); change them in settings.py.
TEMPLATE_STYLE = {
    "blank": ("clean", "indigo"), "shop": ("clean", "orange"), "chat": ("soft", "blue"),
    "finance": ("glass", "violet"), "news": ("clean", "rose"), "notes": ("soft", "amber"),
    "todo": ("clean", "teal"), "crud": ("material", "indigo"),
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
        rel = Path(*(_render(part, values) for part in src.relative_to(src_root).parts))
        if rel.name in ("settings_extra.py", "template_tests.py") or (rel.parts and rel.parts[0] == "app"):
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
                   org: str | None = None, template: str = DEFAULT_TEMPLATE, theme: str | None = None,
                   color: str | None = None) -> Path:
    """`mobix new <name>`: like `django-admin startproject`, plus one app from the template.

    ``theme`` and ``color`` set THEME and THEME_COLOR (default: the template's own look).
    """
    from . import __version__
    from .theme import ACCENTS, THEMES

    if template not in TEMPLATES:
        raise ValueError(f"Unknown template '{template}'. Choose one of: {', '.join(TEMPLATES)}")
    if not _NAME_RE.match(name):
        raise ValueError("Project name must start with a letter and use only letters, digits, '-' or '_'")
    target = Path(directory or name).resolve()
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"{target} already exists and is not empty")
    slug = slugify(name)
    if slug in RESERVED_APP_NAMES or keyword_or_module(slug):
        raise ValueError(f"'{name}' can't be a project name: it clashes with a Python module or a Mobix name")
    app_id = app_id or f"com.example.{slug.replace('_', '')}"
    if not re.match(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$", app_id):
        raise ValueError(f"'{app_id}' is not a valid Android package name (e.g. com.mycompany.notes)")
    style_theme, style_color = TEMPLATE_STYLE.get(template, ("clean", "indigo"))
    theme = theme or style_theme
    color = color or style_color
    if theme not in THEMES:
        raise ValueError(f"Unknown theme '{theme}'. Choose one of: {', '.join(THEMES)}")
    if color not in ACCENTS and not re.match(r"^#[0-9A-Fa-f]{6}$", color):
        raise ValueError(f"Unknown color '{color}'. Use one of {', '.join(ACCENTS)} or a hex like #0ea5e9")
    main_app = TEMPLATE_APPS[template]
    if main_app == slug:  # Django doesn't allow an app named like the project either
        main_app = f"{main_app}_app"
    values = {
        "project_name": slug,
        "app_name": name.replace("_", " ").replace("-", " ").title(),
        "app_id": app_id,
        "org_name": org or app_id.split(".")[1].title(),
        "template": template,
        "main_app": main_app,
        "mobix_version": __version__,
        "theme": theme,
        "theme_color": color,
    }
    target.mkdir(parents=True, exist_ok=True)
    _copy_tree(TEMPLATES_DIR / "_base", target, values)
    _copy_tree(TEMPLATES_DIR / template, target, values)   # locale and other shared files
    app_values = {"app": main_app, "App": "".join(p.title() for p in main_app.split("_")),
                  "Title": main_app.replace("_", " ").title(), **values}
    app_dir = target / main_app
    app_dir.mkdir()
    for f in ("__init__.py", "apps.py"):
        (app_dir / f).write_text(_render((TEMPLATES_DIR / "_app" / f).read_text(encoding="utf-8"), app_values),
                                 encoding="utf-8")
    (app_dir / "tests.py").write_text(
        _render((TEMPLATES_DIR / "_app" / "template_tests.py").read_text(encoding="utf-8"), app_values),
        encoding="utf-8")
    for src in sorted((TEMPLATES_DIR / template / "app").glob("*.py")):
        (app_dir / src.name).write_text(_render(src.read_text(encoding="utf-8"), app_values), encoding="utf-8")
    extra = TEMPLATES_DIR / template / "settings_extra.py"
    if extra.exists():
        with open(target / slug / "settings.py", "a", encoding="utf-8") as fh:
            fh.write("\n" + _render(extra.read_text(encoding="utf-8"), values))
    (target / "assets").mkdir(exist_ok=True)
    icon = target / "assets" / "icon.png"
    if not icon.exists():
        a, a2 = ACCENTS.get(color, (color, color))
        icon.write_bytes(make_icon_png(colors=(a, a2)))
    _copy_fonts(target / "assets", theme)
    try:
        (target / "manage.py").chmod(0o755)
    except OSError:
        pass
    return target


def keyword_or_module(name: str) -> bool:
    import importlib.util
    import keyword

    if keyword.iskeyword(name):
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


_APP_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
RESERVED_APP_NAMES = {"mobix", "models", "views", "urls", "settings", "main", "assets", "locale", "test", "tests",
                      "build", "dist", "manage", "admin", "apps"}


def settings_file(project: Path) -> Path:
    """The project's settings.py (Django layout: <project>/<package>/settings.py)."""
    module = settings_module(project)
    return project.joinpath(*module.split(".")).with_suffix(".py")


def settings_module(project: Path) -> str:
    """MOBIX_SETTINGS_MODULE from manage.py, like Django reads DJANGO_SETTINGS_MODULE."""
    env = os.environ.get("MOBIX_SETTINGS_MODULE")
    manage = project / "manage.py"
    if manage.exists():
        m = re.search(r"MOBIX_SETTINGS_MODULE[\"']\s*,\s*[\"']([\w.]+)[\"']", manage.read_text(encoding="utf-8"))
        if m:
            return env if env and project.joinpath(*env.split(".")).with_suffix(".py").exists() else m.group(1)
    return env or "settings"


def create_app(project: Path, name: str) -> list[str]:
    """`mobix startapp <name>`: like Django's, with urls.py too, wired into the project.

    Returns the changes made to settings.py and the project's urls.py.
    """
    import importlib.util
    import keyword

    if not _APP_RE.match(name) or keyword.iskeyword(name) or name in RESERVED_APP_NAMES:
        raise ValueError("App name must be lowercase letters, digits or '_', start with a letter, "
                         "and not be a Python keyword or a reserved name")
    settings_py = settings_file(project)
    if name == settings_py.parent.name and settings_py.parent != project:
        raise ValueError(f"'{name}' is the project's own package; pick another app name")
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
    text = settings_py.read_text(encoding="utf-8")
    m = re.search(r"^INSTALLED_APPS\s*=\s*\[(.*?)\]", text, re.S | re.M)
    if m and f'"{name}"' not in m.group(1):
        inner = m.group(1)
        if "\n" in inner:  # one app per line, Django style
            body = inner.rstrip()
            new_inner = body + ("," if body.strip() and not body.endswith(",") else "") + f'\n    "{name}",\n'
        else:
            new_inner = (inner.rstrip() + ", " if inner.strip() else "") + f'"{name}"'
        text = text[:m.start(1)] + new_inner + text[m.end(1):]
        settings_py.write_text(text, encoding="utf-8")
        done.append(f'Added "{name}" to INSTALLED_APPS in {settings_py.relative_to(project)}')
    elif not m:
        settings_py.write_text(text + f'\nINSTALLED_APPS = ["{name}"]\n', encoding="utf-8")
        done.append(f'Added INSTALLED_APPS = ["{name}"] to {settings_py.relative_to(project)}')
    urls_py = settings_py.parent / "urls.py"
    if urls_py.exists():
        text = urls_py.read_text(encoding="utf-8")
        m = re.search(r"^urlpatterns\s*=\s*\[(.*?)^\]", text, re.S | re.M)
        if m and f'include("{name}.urls")' not in m.group(1):
            insert = f'    path("{name}/", include("{name}.urls")),\n'
            text = text[:m.end(1)] + insert + text[m.end(1):]
            if not re.search(r"^from mobix(\.urls)? import .*\binclude\b", text, re.M):
                if re.search(r"^from mobix\.urls import ", text, re.M):
                    text = re.sub(r"^from mobix\.urls import (.*)$", lambda mm: f"from mobix.urls import include, {mm.group(1)}",
                                  text, count=1, flags=re.M)
                else:
                    text = re.sub(r"^from mobix import (.*)$", lambda mm: f"from mobix import {mm.group(1)}, include",
                                  text, count=1, flags=re.M)
            urls_py.write_text(text, encoding="utf-8")
            done.append(f'Added path("{name}/", include("{name}.urls")) to {urls_py.relative_to(project)}')
    return done


def _copy_fonts(assets: Path, theme_name: str) -> None:
    """Put the theme's fonts in assets/fonts so the preview and the APK use them."""
    from .theme import _FACTORIES, ensure_font, FONT_FILES

    th = _FACTORIES[theme_name]("#000000", "#000000")
    for family in {th.font, th.display_font} - {None}:
        if family in FONT_FILES:
            ensure_font(str(assets), FONT_FILES[family])


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")[-6:]
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 79, 70, 229


def make_icon_png(size: int = 512, colors: tuple[str, str] = ("#4F46E5", "#7C3AED")) -> bytes:
    """A simple default app icon (gradient square in the theme's colours, white ring) without Pillow."""
    rows = []
    c = (size - 1) / 2
    r_out, r_in = size * 0.30, size * 0.19
    c1, c2 = _rgb(colors[0]), _rgb(colors[1])
    for y in range(size):
        row = bytearray(b"\x00")
        for x in range(size):
            t = (x + y) / (2 * size)
            bg = tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))
            d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            row += bytes((255, 255, 255)) if r_in <= d <= r_out else bytes(bg)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def find_project(start: str | None = None) -> Path:
    """The project folder (with manage.py; older projects: main.py + settings.py), at or above `start`."""
    here = Path(start or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "manage.py").exists() and "MOBIX_SETTINGS_MODULE" in (folder / "manage.py").read_text(
                encoding="utf-8", errors="ignore"):
            return folder
        if (folder / "main.py").exists() and (folder / "settings.py").exists():
            return folder
    raise FileNotFoundError("Not inside a Mobix project (no manage.py found). "
                            "Run 'mobix new <name>' first, or cd into your project.")
