"""`mobix runserver`: live preview with hot reload.

The app runs in a phone-sized Flutter desktop window. A file watcher sees
every save in the project, re-imports the project's modules in the same
process and redraws the screens that are open, so you stay on the screen you
were working on. There is no APK build and no restart of the window.
"""

from __future__ import annotations

import os
import threading
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .app import MobixApp

IGNORED_DIRS = {"__pycache__", "build", "dist", ".mobix", ".git", ".venv", "venv", "node_modules"}
WATCHED_EXT = {".py", ".json", ".toml", ".png", ".jpg", ".svg", ".ttf"}


def _relevant(path: str, root: str) -> bool:
    rel = os.path.relpath(path, root)
    parts = rel.split(os.sep)
    if any(p in IGNORED_DIRS or p.startswith(".") for p in parts[:-1]):
        return False
    name = parts[-1]
    if name.startswith(".") or name.endswith(("~", ".swp", ".tmp")) or name.startswith("db.sqlite3"):
        return False
    return os.path.splitext(name)[1] in WATCHED_EXT


class Reloader:
    """Debounces file events and asks the app to reload on its own event loop."""

    def __init__(self, app: MobixApp, root: str, delay: float = 0.25) -> None:
        self.app = app
        self.root = root
        self.delay = delay
        self._timer: threading.Timer | None = None
        self._changed: set[str] = set()
        self._lock = threading.Lock()
        self.observer: Any = None
        self.stopped = False

    def stop(self) -> None:
        """The window closed: stop watching (each window has its own watcher)."""
        self.stopped = True
        with self._lock:
            if self._timer:
                self._timer.cancel()
        if self.observer is not None:
            try:
                self.observer.stop()
            except Exception:
                pass

    def file_changed(self, path: str) -> None:
        if self.stopped or not _relevant(path, self.root):
            return
        with self._lock:
            self._changed.add(os.path.relpath(path, self.root))
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self.delay, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        if self.stopped:
            return
        with self._lock:
            changed, self._changed = sorted(self._changed), set()
        app = self.app

        async def do_reload() -> None:
            started = time.perf_counter()
            app.reload_code()
            ms = (time.perf_counter() - started) * 1000
            print(f"  ↻ {', '.join(changed)} — reloaded in {ms:.0f} ms", flush=True)
            app.toast("↻ Reloaded")

        try:
            app.page.run_task(do_reload)
        except Exception as exc:  # window closed while saving
            print(f"  ! reload skipped: {exc}")


def start_watcher(app: MobixApp, root: str) -> Reloader:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    reloader = Reloader(app, root)

    class Handler(FileSystemEventHandler):
        def on_any_event(self, event):  # type: ignore[override]
            # Only real changes: reading a file (opened / closed without writing) must not reload,
            # or every reload would trigger the next one.
            if event.is_directory or event.event_type not in ("created", "modified", "moved", "deleted"):
                return
            reloader.file_changed(getattr(event, "dest_path", "") or event.src_path)

    observer = Observer()
    observer.schedule(Handler(), root, recursive=True)
    observer.daemon = True
    observer.start()
    reloader.observer = observer
    print(f"  Watching {root} for changes. Save a file and the preview updates.", flush=True)
    return reloader
