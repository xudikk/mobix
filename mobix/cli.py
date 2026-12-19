"""The `mobix` command."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__

BANNER = "\033[1;35mMobix\033[0m {version} · Python apps on Flutter"


def _enter_project(path: str | None = None) -> Path:
    from .scaffold import find_project

    project = find_project(path)
    os.chdir(project)
    if str(project) not in sys.path:
        sys.path.insert(0, str(project))
    os.environ["MOBIX_PROJECT_DIR"] = str(project)
    return project


def cmd_new(args: argparse.Namespace) -> int:
    from .scaffold import create_project

    target = create_project(args.name, directory=args.directory, app_id=args.app_id)
    rel = os.path.relpath(target)
    print(f"  ✔ Created {args.name} in {rel}\n")
    print(f"    cd {rel}")
    print("    mobix runserver      # live preview window")
    print("    mobix build apk      # APK in dist/\n")
    return 0


def cmd_runserver(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    os.environ["MOBIX_DEV"] = "1"
    os.environ["MOBIX_ON_TOP"] = "0" if args.no_top else "1"
    if args.web or args.lan:
        os.environ["MOBIX_VIEW"] = "web"
        os.environ["MOBIX_PORT"] = str(args.port or 8550)
        if args.lan:
            os.environ["MOBIX_HOST"] = "0.0.0.0"
    from .conf import settings

    print(BANNER.format(version=__version__))
    where = (f"http://{'<this-computer-ip>' if args.lan else '127.0.0.1'}:{os.environ['MOBIX_PORT']}"
             if args.web or args.lan else "a phone-sized window")
    print(f"  Running {settings.APP_NAME} from {project} in {where}. Ctrl+C to stop.")
    from .app import run

    run(dev=True)
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    _enter_project(args.project)
    import importlib

    from . import db
    from .conf import settings

    try:
        importlib.import_module(settings.MODELS_MODULE)
    except ModuleNotFoundError as exc:
        if exc.name != settings.MODELS_MODULE:
            raise
    print(f"  Database: {db.connection.path}")
    db.migrate(verbose=True)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    from .build import build_android

    build_android(project, args.target, sign=not args.debug_sign,
                  universal=getattr(args, "universal", False), archs=args.arch or None,
                  verbose=args.verbose)
    return 0


def cmd_sign(args: argparse.Namespace) -> int:
    project = _enter_project(args.project)
    from .build import create_keystore

    create_keystore(project, force=args.force)
    print("  From now on 'mobix build apk' signs with this key (it asks for the password).")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from .build import doctor

    print(BANNER.format(version=__version__))
    return doctor()


def make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mobix", description="Build Android apps in Python, the Django way.")
    p.add_argument("--version", action="version", version=f"mobix {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("new", help="create a new project")
    s.add_argument("name")
    s.add_argument("directory", nargs="?", help="folder to create (default: the name)")
    s.add_argument("--id", dest="app_id", help="Android package name, e.g. com.mycompany.notes")
    s.set_defaults(func=cmd_new)

    s = sub.add_parser("runserver", help="live preview with hot reload")
    s.add_argument("--web", action="store_true", help="show in the browser instead of a window")
    s.add_argument("--lan", action="store_true", help="serve on your Wi-Fi so a phone browser can open it")
    s.add_argument("--port", type=int, default=0)
    s.add_argument("--no-top", action="store_true", help="don't keep the preview window on top")
    s.add_argument("--project", help="project folder (default: current)")
    s.set_defaults(func=cmd_runserver)

    s = sub.add_parser("migrate", help="create or update database tables")
    s.add_argument("--project")
    s.set_defaults(func=cmd_migrate)

    build = sub.add_parser("build", help="build the app: 'mobix build apk' or 'mobix build aab'")
    targets = build.add_subparsers(dest="target", required=True)
    for target, text in (("apk", "APK files to install on phones (one per CPU type)"),
                         ("aab", "Android App Bundle to upload to Google Play")):
        s = targets.add_parser(target, help=text)
        if target == "apk":
            s.add_argument("--universal", action="store_true", help="one bigger APK for every CPU type")
            s.add_argument("--debug-sign", action="store_true", help="skip your upload key, use a debug signature")
        else:
            s.set_defaults(debug_sign=False)
        s.add_argument("--arch", nargs="+", choices=["arm64-v8a", "armeabi-v7a", "x86_64"],
                       help="CPU types (default: arm64-v8a armeabi-v7a)")
        s.add_argument("-v", "--verbose", action="store_true")
        s.add_argument("--project")
        s.set_defaults(func=cmd_build)

    s = sub.add_parser("sign", help="create the upload key used to sign release APKs")
    s.add_argument("--force", action="store_true", help="replace the existing key (keeps a .old copy)")
    s.add_argument("--project")
    s.set_defaults(func=cmd_sign)

    s = sub.add_parser("doctor", help="check what building an APK needs")
    s.set_defaults(func=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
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

        if isinstance(exc, BuildError):
            print(f"  ✘ {exc}", file=sys.stderr)
            return 1
        raise
