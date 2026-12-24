"""The `mobix` command."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __author__, __version__

BANNER = "\033[1;35mMobix\033[0m {version} · Python apps on Flutter · by " + __author__


def _enter_project(path: str | None = None) -> Path:
    from .scaffold import find_project, settings_module

    project = find_project(path)
    os.chdir(project)
    if str(project) not in sys.path:
        sys.path.insert(0, str(project))
    os.environ["MOBIX_PROJECT_DIR"] = str(project)
    os.environ["MOBIX_SETTINGS_MODULE"] = settings_module(project)
    from .conf import settings

    settings.reload()
    return project


def cmd_new(args: argparse.Namespace) -> int:
    from .scaffold import TEMPLATES, create_project

    target = create_project(args.name, directory=args.directory, app_id=args.app_id, template=args.template,
                            theme=args.theme, color=args.color)
    rel = os.path.relpath(target)
    from .scaffold import settings_module

    pkg = settings_module(target).split(".")[0]
    apps = sorted(p.name for p in target.iterdir() if (p / "apps.py").exists())
    from .scaffold import TEMPLATE_STYLE

    look = args.theme or TEMPLATE_STYLE.get(args.template, ("clean",))[0]
    print(f"  ✔ Created {args.name} in {rel} (template: {args.template}, theme: {look})")
    print(f"    {pkg}/settings.py, {pkg}/urls.py, manage.py and the app{'s' if len(apps) > 1 else ''} {', '.join(apps)}\n")
    print(f"    cd {rel}")
    print("    python manage.py runserver         # phone preview + admin")
    print("    python manage.py createsuperuser   # an account for the admin")
    print("    python manage.py startapp blog     # another app")
    print("    python manage.py build apk         # APKs in dist/\n")
    others = ", ".join(t for t in TEMPLATES if t != args.template)
    print(f"  Other templates: {others}  (python -m mobix new <name> --template <name>)")
    return 0


def cmd_templates(args: argparse.Namespace) -> int:
    from .scaffold import DEFAULT_TEMPLATE, TEMPLATES

    for name, text in TEMPLATES.items():
        mark = " (default)" if name == DEFAULT_TEMPLATE else ""
        print(f"  {name:<8}{text}{mark}")
    print("\n  Themes (python -m mobix new <name> --theme <name>, or THEME in settings.py): clean, material, soft, glass")
    return 0


def cmd_startapp(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    from .scaffold import create_app

    changes = create_app(project, args.name)
    print(f"  ✔ Created app '{args.name}' in {args.name}/ (admin.py, apps.py, models.py, tests.py, urls.py, views.py)")
    for c in changes:
        print(f"  ✔ {c}")
    if not any("INSTALLED_APPS" in c for c in changes):
        print(f'  • Add "{args.name}" to INSTALLED_APPS in settings.py')
    if not any("urls.py" in c for c in changes):
        print(f'  • Add path("{args.name}/", include("{args.name}.urls")) to urlpatterns in urls.py')
    print(f"  Open it at /{args.name} (route name '{args.name}:index').")
    return 0


def lan_ip() -> str:
    """This computer's address on the Wi-Fi."""
    from ._net import addresses

    found = addresses()
    return found[0].ip if found else "127.0.0.1"


def print_phone_help(url: str) -> None:
    print(f"\n  \033[1m📱 On your phone\033[0m (same Wi-Fi as this computer) open:  \033[1;36m{url}\033[0m")
    try:
        import segno

        segno.make(url, error="l").terminal(compact=True, border=2)
    except Exception:  # no QR library: the address is enough
        pass
    print("     Scan it with the camera. Every save reloads the phone too.")
    print("     In Chrome: ⋮ → Add to Home screen, and it opens full screen like an app.")
    print("     Anyone on this Wi-Fi can open it while it runs: use it on your own network.\n")


PREVIEW_APK = "https://github.com/xudikk/mobix/releases/download/v{version}/mobix-preview.apk"


def cmd_runserver(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    os.environ["MOBIX_DEV"] = "1"
    os.environ["MOBIX_ON_TOP"] = "0" if args.no_top else "1"
    if args.no_frame:
        os.environ["MOBIX_DEVICE"] = "none"
    elif args.device:
        os.environ["MOBIX_DEVICE"] = args.device
    phone = args.phone or args.lan or args.usb
    if phone:
        from ._net import free_port

        host = "127.0.0.1" if args.usb and not (args.phone or args.lan) else "0.0.0.0"   # the cable needs no Wi-Fi
        wanted = args.port or 8550
        port = free_port(wanted, host)
        if port != wanted:
            print(f"  Port {wanted} is in use (another runserver?), using {port}.")
        os.environ["MOBIX_VIEW"] = "phone"
        os.environ["MOBIX_HOST"] = host
        os.environ["MOBIX_PORT"] = str(port)
        if os.name == "nt" and host == "0.0.0.0":     # takes a few seconds: asked while the rest starts
            from concurrent.futures import ThreadPoolExecutor

            from ._net import firewall_status
            firewall = ThreadPoolExecutor(1).submit(firewall_status, port)
        os.environ["MOBIX_WINDOW"] = "0" if args.no_window else "1"
    elif args.web:
        os.environ["MOBIX_BROWSER"] = ""       # Mobix's own client in a browser window, asked for
        if args.port:
            os.environ["MOBIX_PORT"] = str(args.port)
        if os.environ.get("MOBIX_RENDERER") == "flet":
            os.environ["MOBIX_VIEW"] = "web"
            os.environ.setdefault("MOBIX_PORT", "8550")
    if args.web and phone and not os.environ.get("MOBIX_RENDERER"):
        import importlib.util
        if importlib.util.find_spec("flet") is None:
            raise SystemExit("  A phone's browser (--web --phone) needs Flet: pip install 'mobix[flet]'.\n"
                             "  For a phone, --phone with the Mobix Preview app needs nothing extra.")
        os.environ["MOBIX_RENDERER"] = "flet"
    needs_window = not (phone and args.no_window) and os.environ.get("MOBIX_NO_LAUNCH") != "1"
    if os.environ.get("MOBIX_RENDERER", "native") == "native" and needs_window:
        from .render.server import get_client
        if "MOBIX_BROWSER" not in os.environ:
            found, problem = get_client()
            if found is None:                      # the browser window takes over, and says why
                os.environ["MOBIX_BROWSER"] = problem
    from .conf import settings

    print(BANNER.format(version=__version__))
    where = ("a browser window" if args.web and not phone else
             ("your phone on the USB cable" if args.usb else "your phone over Wi-Fi") + ("" if args.no_window else " and a phone-shaped window") if phone else
             "a phone-shaped window")
    print(f"  Running {settings.APP_NAME} from {project} in {where}. Ctrl+C to stop.")
    if phone:
        from . import _ft
        if _ft.RENDERER == "native":
            from . import _phone as phones
            from .render.server import project_token

            port = int(os.environ["MOBIX_PORT"])
            token = os.environ.get("MOBIX_TOKEN") or project_token(project, new=args.new_code)
            os.environ["MOBIX_TOKEN"] = token
            if args.usb:
                os.environ["MOBIX_USB"] = "1"
                phones.start_usb(port, token)
            if args.phone or args.lan:
                if os.name == "nt":
                    os.environ["MOBIX_FIREWALL"] = phones.check_firewall(port, firewall.result())
                os.environ["MOBIX_PHONE_ADDRESS"] = phones.print_address(port, token)
        else:
            print_phone_help(f"http://{lan_ip()}:{os.environ['MOBIX_PORT']}")
    if not args.no_admin and "mobix.auth" in settings.INSTALLED_APPS and "mobix.admin" in settings.INSTALLED_APPS:
        from .webadmin import start_in_background

        url = start_in_background(port=args.admin_port or int(settings.ADMIN_PORT))
        if url:
            print(f"  \033[1mAdmin (in your browser): {url}\033[0m   (no account yet? python manage.py createsuperuser)")
    from .app import run

    run(dev=True)
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    _enter_project(args.project)
    from . import db

    print(f"  Database: {db.connection.path}")
    changes = _load_models()
    for c in changes or ["No changes"]:
        print(f"  {c}")
    return 0


def cmd_makemigrations(args: argparse.Namespace) -> int:
    """Compare the models with what was shipped, ask about what is gone, write the migration files."""
    project = _enter_project(args.project)
    from . import migrations
    from .term import ask_yes_no

    _load_models()
    if args.empty is not None:
        app = args.empty.replace(".", "_")
        if app not in migrations.folders():
            print(f"  No app '{args.empty}' in INSTALLED_APPS.")
            return 1
        f = migrations.write(app, [], args.name)
        print(f"  ✔ {f.relative_to(project)} (empty: write its operations yourself)")
        return 0
    yes = {f"rename {r}" for r in args.rename} | {f"remove {r}" for r in args.remove}
    keep = {f"remove {r}" for r in args.keep}
    asked: set[str] = set()
    open_questions: list[str] = []

    def ask(question: str, key: str) -> bool:
        asked.add(key)
        if key in yes:
            return True
        if key in keep or f"remove {key[7:].split('=')[0]}" in yes | keep:
            return False
        if key.startswith("rename ") and any(k.split("=")[0] == key.split("=")[0] for k in yes):
            return False
        if sys.stdin.isatty():
            return ask_yes_no(f"  {question} [y/N]: ")
        open_questions.append(key)
        return False

    found = migrations.detect(ask)
    unknown = sorted((yes | keep) - asked)
    if unknown:
        print("  Nothing like this changed in the models: " + ", ".join(unknown))
        return 1
    if open_questions:
        print("  Mobix can't guess what happened to these, and nobody is at the keyboard. Run it again with an answer:")
        for key in open_questions:
            kind, what = key.split(" ", 1)
            print(f"    --{kind} {what}" + (f"    (or --keep {what}: leave the data where it is)" if kind == "remove" else ""))
        return 1
    if not any(found.values()):
        migrations.save_schema()
        print("  No changes that need a migration. (New models and fields are added by themselves.)")
        return 0
    for app, ops in found.items():
        f = migrations.write(app, ops, args.name)
        print(f"  ✔ {f.relative_to(project)}")
    for line in migrations.report(found):
        print(f"    - {line}")
    migrations.save_schema()
    print("  Run it here with: python manage.py migrate (a running preview does it by itself). "
          "Phones run it after the update.")
    return 0


def cmd_showmigrations(args: argparse.Namespace) -> int:
    _enter_project(args.project)
    from . import migrations
    from .app import load_installed_apps

    load_installed_apps()
    rows = migrations.status()
    app = None
    for name, stem, done in rows:
        if name != app:
            app = name
            print(name or "(project)")
        print(f"  [{'X' if done else ' '}] {stem}")
    if not rows:
        print("  No migrations.")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    _warn_unmigrated()
    from .phone import missing_permissions

    for name in missing_permissions(project):
        print(f'  ! The code uses {name}, but "{name}" is not in ANDROID_PERMISSIONS (settings.py): it will not work '
              "in this build.")
    if not getattr(args, "flet", False):
        from .build_native import build_native

        archs, phone = args.arch or None, None
        if getattr(args, "install", False):
            phone, archs = _phone_to_install_on(archs, late=False)
        files = build_native(project, args.target, archs=archs, clean=args.clean,
                             sign=not args.debug_sign, universal=getattr(args, "universal", False))
        if getattr(args, "install", False):
            _install(files, phone or _phone_to_install_on(archs, late=True)[0])
        return 0
    if getattr(args, "install", False):
        print("  --install works with Mobix's own build, not with --flet.")
        return 1
    from .build import build_android

    build_android(project, args.target, sign=not args.debug_sign,
                  universal=getattr(args, "universal", False), archs=args.arch or None,
                  verbose=args.verbose, clean=args.clean)
    return 0


def _phone_to_install_on(archs: list[str] | None, late: bool) -> tuple[tuple[str, str] | None, list[str] | None]:
    """The phone on the cable, looked for before the build: a missing one is known now, not after minutes."""
    from . import _net
    from .build import BuildError

    adb = _net.find_adb()
    if not adb:
        if late:
            raise BuildError("The APK is ready in dist/, but Android's adb was not found to install it.")
        return None, archs            # the first build: adb comes with the Android tools it downloads
    try:
        serial = _net.usb_device(adb)
    except _net.UsbError as exc:
        raise BuildError(str(exc) + (" The APK is ready in dist/." if late else "")) from None
    abi = _net.phone_abi(adb, serial)
    if abi.startswith("armeabi"):
        raise BuildError("This phone has a 32-bit processor (armeabi-v7a), and Python's official Android build has "
                         "none for it.")
    if not late:
        print(f"  Phone: {_net.phone_name(adb, serial)} ({abi})")
    if archs and abi and abi not in archs and not late:
        archs = [*archs, abi]
    return (adb, serial), archs or ([abi] if abi else None)


def _install(files: list[Path], phone: tuple[str, str] | None) -> None:
    from . import _net
    from .build import BuildError
    from .conf import settings

    assert phone is not None
    adb, serial = phone
    abi = _net.phone_abi(adb, serial)
    apk = next((f for f in files if abi and f"-{abi}." in f.name), None) or next(
        (f for f in files if not any(a in f.name for a in ("arm64-v8a", "x86_64"))), None)
    if apk is None:
        raise BuildError(f"No APK for this phone's processor ({abi}) was built. Leave out --arch, or add {abi} to it.")
    print(f"  Installing {apk.name} …", flush=True)
    try:
        _net.install_apk(adb, serial, apk, settings.APP_ID)
    except _net.UsbError as exc:
        raise BuildError(str(exc)) from None
    opened = _net.start_app(adb, serial, settings.APP_ID)
    print(f"  ✔ {settings.APP_NAME} is on {_net.phone_name(adb, serial)}" + (" and open." if opened else "."))
    print(f"    Its messages and errors: {Path(adb).name} logcat -s python.stdout python.stderr mobix")


def _warn_unmigrated() -> None:
    """Before a build: a field that left the models without a migration leaves its data behind on phones."""
    try:
        from . import migrations

        _load_models()
        open_changes = migrations.pending_questions()
        if not open_changes:
            migrations.save_schema()
            return
    except Exception as exc:        # a project that can't be loaded here can still be built
        print(f"  ! The models were not compared with the last build: {type(exc).__name__}: {exc}")
        return
    print("  ! Your models changed in a way that needs a migration, or people lose sight of their data:")
    for line in open_changes[:6]:
        print(f"      {line}")
    print("    Run 'python manage.py makemigrations' first, then build again. (Building goes on without it.)")


def cmd_sign(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    from .build import create_keystore

    create_keystore(project, force=args.force)
    print("  From now on 'python manage.py build apk' signs with this key (it asks for the password).")
    return 0


def _load_models() -> list[str]:
    import importlib

    from . import db
    from .app import load_installed_apps
    from .conf import settings

    load_installed_apps()
    for name in (settings.MODELS_MODULE, settings.ROOT_URLCONF):
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:
                raise
    return db.migrate()


def cmd_createsuperuser(args: argparse.Namespace) -> int:
    """Like Django's: weak passwords get a warning you can skip, not a refusal."""
    import getpass

    _enter_project(args.project)
    from .conf import settings

    if "mobix.auth" not in settings.INSTALLED_APPS:
        print('  Add "mobix.auth" to INSTALLED_APPS in settings.py first.')
        return 1
    _load_models()
    from . import auth
    from .security import validate_password
    from .term import ask_secret, ask_yes_no

    try:
        suggested = getpass.getuser()
    except Exception:
        suggested = "admin"
    username = args.username
    while not username:
        username = input(f"  Username (leave blank to use '{suggested}'): ").strip() or suggested
        if auth._username_taken(username):
            print("  Error: that username is already taken.")
            username = None
    email = args.email if args.email is not None else input("  Email address: ").strip()
    while True:
        password = ask_secret("  Password: ")
        if not password:
            print("  Error: blank passwords aren't allowed.")
            continue
        if ask_secret("  Password (again): ") != password:
            print("  Error: your passwords didn't match.")
            continue
        problems = validate_password(password, username)
        if problems:
            print("  Warning: " + " ".join(problems))
            if not ask_yes_no("  Bypass password validation and create user anyway? [y/N]: "):
                continue
        break
    user = auth.create_user(username, password, email, is_staff=True, validate=False)
    print(f"  ✔ Superuser '{user.username}' created.")
    print(f"    Admin: http://127.0.0.1:{settings.ADMIN_PORT}/admin/ (it runs with python manage.py runserver)")
    return 0


def cmd_admin(args: argparse.Namespace) -> int:
    _enter_project(args.project)
    from .conf import settings

    if "mobix.auth" not in settings.INSTALLED_APPS or "mobix.admin" not in settings.INSTALLED_APPS:
        print('  Add "mobix.auth" and "mobix.admin" to INSTALLED_APPS in settings.py first.')
        return 1
    _load_models()
    from . import webadmin

    print(BANNER.format(version=__version__))
    webadmin.serve(port=args.port or int(settings.ADMIN_PORT))
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    """Run each app's tests.py (unittest), with a fresh in-memory database per test."""
    import unittest

    _enter_project(args.project)
    os.environ["MOBIX_TEST"] = "1"
    from . import db
    from .conf import settings

    db.connection.use(":memory:")
    _load_models()
    labels = args.labels or [a for a in settings.INSTALLED_APPS if not a.startswith("mobix")]
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for label in labels:
        module = label.split(".apps.")[0]
        name = module if module.endswith("tests") or "." in module else f"{module}.tests"
        try:
            suite.addTests(loader.loadTestsFromName(name))
        except ModuleNotFoundError as exc:
            if exc.name != name:
                raise
    print(f"Found {suite.countTestCases()} test(s).")
    result = unittest.TextTestRunner(verbosity=args.verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_shell(args: argparse.Namespace) -> int:
    """A Python shell with the project loaded (models, settings), like Django's."""
    import code

    _enter_project(args.project)
    _load_models()
    from . import db
    from .conf import settings

    names = {"settings": settings, "db": db}
    for model in db.registry.values():
        names[model.__name__] = model
    banner = f"Mobix shell · models: {', '.join(sorted(m.__name__ for m in db.registry.values()))}"
    code.interact(banner=banner, local=names)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Security and release checklist."""
    project = _enter_project(args.project)
    from .build import signing_config
    from .conf import settings

    issues, notes = [], []
    if settings.APP_ID.startswith("com.example."):
        issues.append("APP_ID still starts with com.example: pick your own (Google Play rejects it).")
    try:
        if not signing_config(project):
            notes.append("No upload key yet: run 'python manage.py sign' before building a release.")
    except Exception as exc:
        issues.append(str(exc))
    if int(settings.PASSWORD_MIN_LENGTH) < 8:
        issues.append("PASSWORD_MIN_LENGTH is below 8.")
    if int(settings.SESSION_DAYS) > 90:
        notes.append("SESSION_DAYS is over 90: logins stay valid a long time.")
    from .build import BuildError
    from .build_native import push_values, server_keys

    try:
        push_values(project)
    except BuildError as exc:
        issues.append(str(exc))
    for name in server_keys(project):
        issues.append(f"{name} is a private key for your server: move it out of the app's folder.")
    if settings.SYNC_BACKGROUND and not settings.SYNC_URL:
        issues.append("SYNC_BACKGROUND is on, but SYNC_URL is empty: there is no server to sync with.")
    if settings.SYNC_BACKGROUND and int(settings.SYNC_BACKGROUND_EVERY) < 900:
        notes.append("SYNC_BACKGROUND_EVERY is below 900: Android syncs a closed app every 15 minutes at most.")
    from .phone import android_permissions, missing_permissions

    try:
        permissions = android_permissions()
        for name in missing_permissions(project):
            issues.append(f'The code uses {name}: add "{name}" to ANDROID_PERMISSIONS in settings.py.')
    except ValueError as exc:
        issues.append(str(exc))
        permissions = []
    risky = [p for p in permissions if any(w in p for w in
             ("SMS", "CALL_LOG", "READ_CONTACTS", "ACCESS_BACKGROUND_LOCATION", "MANAGE_EXTERNAL_STORAGE"))]
    if risky:
        notes.append(f"Sensitive permissions need a Google Play declaration: {', '.join(risky)}")
    import re

    pattern = re.compile(r"""(?i)(api_?key|secret|token|password)\w*\s*=\s*["'][^"']{6,}["']""")
    skip = {"build", "dist", ".venv", "venv", "__pycache__", ".git"}
    secretish = [str(f.relative_to(project)) for f in project.rglob("*.py")
                 if not skip & set(f.relative_to(project).parts)
                 and pattern.search(f.read_text(encoding="utf-8", errors="ignore"))]
    if secretish:
        notes.append(f"Possible secrets in code ({', '.join(sorted(set(secretish)))}): anything in an APK can be read.")
    for line in issues:
        print(f"  ✘ {line}")
    for line in notes:
        print(f"  • {line}")
    if not issues and not notes:
        print("  ✔ No problems found.")
    return 1 if issues else 0


def cmd_realtime(args: argparse.Namespace) -> int:
    """A WebSocket relay for development: every message goes to everyone connected."""
    from . import realtime

    ip = lan_ip() if args.host == "0.0.0.0" else args.host
    print(f"  Mobix realtime relay on ws://{ip}:{args.port}/  (Ctrl+C to stop)")
    print(f'  In your app:  room = realtime.WebSocket("ws://{ip}:{args.port}/")')
    print("  For development only: no accounts and no rooms. In production use your own server.")
    realtime.serve(args.host, args.port, echo=not args.no_echo)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from .build import doctor

    print(BANNER.format(version=__version__))
    return doctor()


def make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mobix", description="Build Android apps in Python, the Django way.")
    p.add_argument("--version", action="version", version=f"mobix {__version__} (by {__author__})")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("new", help="create a new project")
    s.add_argument("name")
    s.add_argument("directory", nargs="?", help="folder to create (default: the name)")
    s.add_argument("--id", dest="app_id", help="Android package name, e.g. com.mycompany.notes")
    s.add_argument("-t", "--template", default="blank",
                   choices=["blank", "shop", "chat", "finance", "news", "notes", "todo", "crud"],
                   help="starting point (default: blank); see 'mobix templates'")
    s.add_argument("--theme", choices=["clean", "material", "soft", "glass"],
                   help="look of the app (default: the template's); THEME in settings.py")
    s.add_argument("--color", help="accent colour: indigo, violet, blue, sky, teal, emerald, amber, orange, rose, "
                                   "pink, slate... or a hex like #0ea5e9")
    s.set_defaults(func=cmd_new)

    s = sub.add_parser("templates", help="list project templates for 'mobix new --template'")
    s.set_defaults(func=cmd_templates)

    s = sub.add_parser("startapp", help="add an app (models, views, urls) to this project, Django style")
    s.add_argument("name")
    s.add_argument("--project")
    s.set_defaults(func=cmd_startapp)

    s = sub.add_parser("runserver", help="live preview with hot reload")
    s.add_argument("--web", action="store_true", help="the phone in a window of your browser (Edge or Chrome) instead of Mobix's own")
    s.add_argument("--phone", action="store_true",
                   help="also run it on your phone over Wi-Fi (prints a QR code to scan)")
    s.add_argument("--usb", action="store_true",
                   help="also run it on the phone on the USB cable: no Wi-Fi, no firewall, opens by itself")
    s.add_argument("--new-code", action="store_true", help="with --phone: a new pairing code for this project")
    s.add_argument("--lan", action="store_true", help=argparse.SUPPRESS)  # old name of --phone
    s.add_argument("--no-window", action="store_true", help="with --phone or --usb: phones only, no window here")
    s.add_argument("--no-admin", action="store_true", help="don't start the browser admin")
    s.add_argument("--admin-port", type=int, default=0, help="admin port (default: ADMIN_PORT, 8000, like Django)")
    s.add_argument("--port", type=int, default=0)
    s.add_argument("--no-top", action="store_true", help="don't keep the preview window on top")
    s.add_argument("--device", choices=["pixel7", "iphone15", "small", "fold"],
                   help="phone to show (default: PREVIEW_DEVICE in settings, pixel7)")
    s.add_argument("--no-frame", action="store_true", help="plain window without the phone body")
    s.add_argument("--project", help="project folder (default: current)")
    s.set_defaults(func=cmd_runserver)

    s = sub.add_parser("migrate", help="create or update database tables")
    s.add_argument("--project")
    s.set_defaults(func=cmd_migrate)

    s = sub.add_parser("makemigrations", help="write a migration for renamed, removed or changed fields")
    s.add_argument("--name", help="name of the file")
    s.add_argument("--empty", metavar="APP", help="an empty migration, for your own RunPython")
    s.add_argument("--rename", action="append", default=[], metavar="app.Model.old=new", help="answer without asking")
    s.add_argument("--remove", action="append", default=[], metavar="app.Model.field", help="answer without asking")
    s.add_argument("--keep", action="append", default=[], metavar="app.Model.field",
                   help="gone from the model, but leave its data on the phones")
    s.add_argument("--project")
    s.set_defaults(func=cmd_makemigrations)

    s = sub.add_parser("showmigrations", help="which migrations this computer's database has had")
    s.add_argument("--project")
    s.set_defaults(func=cmd_showmigrations)

    build = sub.add_parser("build", help="build the app: 'mobix build apk' or 'mobix build aab'")
    targets = build.add_subparsers(dest="target", required=True)
    for target, text in (("apk", "APK files to install on phones (one per CPU type)"),
                         ("aab", "Android App Bundle to upload to Google Play")):
        s = targets.add_parser(target, help=text)
        if target == "apk":
            s.add_argument("--universal", action="store_true", help="one bigger APK for every CPU type")
            s.add_argument("--install", action="store_true",
                           help="then install and open it on the phone on the USB cable")
            s.add_argument("--debug-sign", action="store_true", help="skip your upload key, use a debug signature")
        else:
            s.set_defaults(debug_sign=False)
        s.add_argument("--arch", nargs="+", choices=["arm64-v8a", "armeabi-v7a", "x86_64"],
                       help="CPU types (default: arm64-v8a; add x86_64 for emulators)")
        s.add_argument("--clean", action="store_true", help="throw away the last build and start over")
        s.add_argument("--native", action="store_true", help=argparse.SUPPRESS)  # the default since 0.7
        s.add_argument("--flet", action="store_true",
                       help="the old way, with Flet (pip install 'mobix[flet]'); also builds armeabi-v7a")
        s.add_argument("-v", "--verbose", action="store_true")
        s.add_argument("--project")
        s.set_defaults(func=cmd_build)

    s = sub.add_parser("sign", help="create the upload key used to sign release APKs")
    s.add_argument("--force", action="store_true", help="replace the existing key (keeps a .old copy)")
    s.add_argument("--project")
    s.set_defaults(func=cmd_sign)

    s = sub.add_parser("createsuperuser", help="create a staff account for the admin")
    s.add_argument("--username")
    s.add_argument("--email")
    s.add_argument("--project")
    s.set_defaults(func=cmd_createsuperuser)

    s = sub.add_parser("admin", help="open the admin website for your data (in the browser)")
    s.add_argument("--port", type=int, default=0, help="default: ADMIN_PORT in settings (8000)")
    s.add_argument("--project")
    s.set_defaults(func=cmd_admin)

    s = sub.add_parser("test", help="run the apps' tests (tests.py)")
    s.add_argument("labels", nargs="*", help="apps or test modules (default: every app)")
    s.add_argument("-v", "--verbosity", type=int, default=1)
    s.add_argument("--project")
    s.set_defaults(func=cmd_test)

    s = sub.add_parser("shell", help="Python shell with your models loaded")
    s.add_argument("--project")
    s.set_defaults(func=cmd_shell)

    s = sub.add_parser("check", help="security and release checklist")
    s.add_argument("--project")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("realtime", help="a WebSocket relay to try live messages with (development only)")
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-echo", action="store_true", help="don't send a message back to its sender")
    s.set_defaults(func=cmd_realtime)

    s = sub.add_parser("doctor", help="check what building an APK needs")
    s.set_defaults(func=cmd_doctor)
    return p


def execute_from_command_line(argv: list[str] | None = None) -> None:
    """What manage.py calls, like Django's: ``python manage.py runserver``."""
    argv = list(sys.argv if argv is None else argv)
    sys.exit(main(argv[1:]))


def _safe_output() -> None:
    """Never crash on a character the terminal can't show (✔, 📱, box lines).

    A Windows console or pipe in an old code page (cp866 on Russian Windows, cp1252) used to stop
    `mobix new` with UnicodeEncodeError; now such a character prints as "?".
    """
    for stream in (sys.stdout, sys.stderr):
        enc = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


def main(argv: list[str] | None = None) -> int:
    _safe_output()
    args = make_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        print(f"  ✘ {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        from .build import BuildError
        from .migrations import MigrationError

        if isinstance(exc, (BuildError, MigrationError)):
            print(f"  ✘ {exc}", file=sys.stderr)
            return 1
        raise
