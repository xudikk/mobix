"""The page (one running app on one screen) and the session that keeps it in step with the client."""

from __future__ import annotations

import asyncio
import inspect
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from .core import LOCAL, Control, Event, PropList, Value, encode_value
from .enums import Brightness
from .wire import Ref, frame

log = logging.getLogger("mobix.render")

# Events whose data carries the control's new value: Python learns it before the handler runs.
_VALUE_EVENTS = {"change", "submit", "select", "blur", "focus"}


class Window(Control):
    """The desktop window around the app (the preview): size, frame, always on top."""

    _type = "window"

    def close(self) -> None:
        self._invoke("close")

    def center(self) -> None:
        self._invoke("center")

    def to_front(self) -> None:
        self._invoke("to_front")


class Page(Control):
    """The running app. ``page.views`` are its screens; ``page.update()`` sends what changed."""

    _type = "page"

    def __init__(self, session: "Session", **kw: Any) -> None:
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_id", 1)
        super().__init__(views=[], dialogs=[], window=Window(), **kw)

    # Python-side state, never sent
    web = False
    platform_brightness: Any = None
    platform = "linux"
    pwa = False

    @property
    def page(self) -> "Page":
        return self

    def update(self, *controls: Control) -> None:
        self._session.flush()

    def go(self, route: str) -> None:
        self.route = route

    # dialogs and snack bars
    def show_dialog(self, dialog: Control) -> None:
        for i in range(len(self.dialogs) - 1, -1, -1):      # closed ones are done with
            if self.dialogs[i] is not dialog and self.dialogs[i].open is False:
                del self.dialogs[i]
        dialog.open = True
        if not any(d is dialog for d in self.dialogs):
            self.dialogs.append(dialog)
        self.update()

    def pop_dialog(self) -> Control | None:
        for d in reversed(self.dialogs):
            if d.open:
                d.open = False
                self.update()
                return d
        return None

    def open(self, control: Control) -> None:
        self.show_dialog(control)

    def close(self, control: Control) -> None:
        control.open = False
        self.update()

    # the phone's own actions
    def open_url(self, url: str) -> None:
        """Open a link in the browser (https), the mail app (mailto:), the dialer (tel:), SMS or a map (geo:)."""
        scheme = url.split(":", 1)[0].lower()
        if scheme not in ("http", "https", "mailto", "tel", "sms", "geo"):
            raise ValueError(f"open_url opens http, https, mailto, tel, sms and geo links, not {url[:40]!r}")
        self._invoke("open_url", {"url": url})

    launch_url = open_url

    def copy(self, text: str) -> None:
        """Put text on the clipboard."""
        self._invoke("copy", {"text": str(text)})

    set_clipboard = copy

    def share(self, text: str, title: str | None = None) -> None:
        """Android's share sheet (in the preview window the text goes to the clipboard)."""
        self._invoke("share", {"text": str(text), "title": title})

    def haptic(self, kind: str = "light") -> None:
        """A short vibration: light, medium, heavy or select."""
        self._invoke("haptic", {"kind": kind})

    # running code
    def run_task(self, handler: Callable[..., Any], *args: Any, **kw: Any) -> Any:
        return self._session.run_task(handler, *args, **kw)

    def run_thread(self, handler: Callable[..., Any], *args: Any, **kw: Any) -> None:
        self._session.run_thread(handler, *args, **kw)


class Session:
    """Keeps one page in step with one client: ids, changes, events."""

    def __init__(self, send: Callable[[bytes], None], loop: asyncio.AbstractEventLoop | None = None,
                 hello: dict | None = None) -> None:
        self._send = send
        self.loop = loop
        self.lock = threading.RLock()
        self.nodes: dict[int, Control] = {}
        self._dirty: dict[Control, set[str]] = {}
        self._defs: list[list[Any]] = []
        self._mounted: list[Control] = []
        self._next = 2
        self._gc_at = 2000
        self._drops: list[int] = []
        self._executor: ThreadPoolExecutor | None = None
        self.closed = False
        self._on_close: list[Callable[[], Any]] = []
        self.stats = {"patches": 0, "bytes": 0, "nodes_sent": 0}
        self.page = Page(self)
        self.nodes[1] = self.page
        hello = hello or {}
        b = hello.get("brightness")
        self.page.platform_brightness = Brightness.DARK if b == "dark" else Brightness.LIGHT
        self.page.platform = hello.get("platform", "linux")
        self.page.web = bool(hello.get("web"))
        self.remote = bool(hello.get("remote"))   # a phone over Wi-Fi: it can't read this computer's files
        self._phone_ok = bool(hello.get("phone"))
        self._calls: dict[int, tuple[Callable[[Any], None], Callable[[str, str], None]]] = {}   # asked, not answered
        self._incoming: dict[tuple[int, int], Any] = {}     # files on their way from a phone over Wi-Fi
        self._next_call = 1
        route = hello.get("route")
        self.launch_route = route if isinstance(route, str) and route.startswith("/") else None
        self.page._defs_pending = True

    # ---------------------------------------------------------------- changes
    def dirty(self, control: Control, name: str) -> None:
        with self.lock:
            names = self._dirty.get(control)
            if names is None:
                self._dirty[control] = {name}
            else:
                names.add(name)

    def _ref(self, control: Control, parent: Control | None) -> Ref:
        if control._session is self and control._id in self.nodes:
            return Ref(control._id)
        if control._session is not None and control._session is not self:
            raise RuntimeError(f"{control!r} is already shown in another window")
        cid = self._next
        self._next += 1
        object.__setattr__(control, "_session", self)
        object.__setattr__(control, "_id", cid)
        object.__setattr__(control, "_parent", parent)
        self.nodes[cid] = control
        control.before_update()
        props = self._props(control)
        object.__setattr__(control, "_sent", dict(props))
        self._defs.append([cid, control._type, props])
        self._mounted.append(control)
        self._dirty.pop(control, None)
        return Ref(cid)

    def _props(self, control: Control) -> dict[str, Any]:
        new = lambda c: self._ref(c, control)  # noqa: E731
        out: dict[str, Any] = {}
        for k, v in list(control.__dict__.items()):   # another thread may be setting properties
            if v is None or k in LOCAL or k[0] == "_":
                continue
            out[k] = self._fonts(v) if k == "fonts" and control is self.page else encode_value(v, new)
        return out

    def _fonts(self, fonts: Any) -> Any:
        """Font files go along as bytes to a phone over Wi-Fi (it has no access to this computer)."""
        if not self.remote or not isinstance(fonts, dict):
            return encode_value(fonts, lambda c: None)
        import os

        base = getattr(self.page, "assets_dir", None) or ""
        out: dict[str, Any] = {}
        for family, src in fonts.items():
            path = src if os.path.isabs(str(src)) else os.path.join(base, str(src))
            try:
                with open(path, "rb") as fh:
                    out[str(family)] = fh.read()
            except OSError:
                out[str(family)] = src
        return out

    def flush(self) -> None:
        with self.lock:   # collected and written under one lock, so patches never swap places
            msg = self._collect()
            if msg is None:
                return
            self._write(msg)
            mounted, self._mounted = self._mounted, []
        if mounted:
            for c in mounted:
                try:
                    c.did_mount()
                except Exception:
                    log.exception("did_mount of %r failed", c)

    def _collect(self) -> list | None:
        updates: list[list[Any]] = []
        if getattr(self.page, "_defs_pending", False):
            object.__setattr__(self.page, "_defs_pending", False)
            self._defs.append([1, "page", self._props(self.page)])
            self._dirty.pop(self.page, None)
        while self._dirty:
            control, names = next(iter(self._dirty.items()))
            del self._dirty[control]
            if control._session is not self or control._id not in self.nodes:
                continue
            control.before_update()
            new = lambda c, owner=control: self._ref(c, owner)  # noqa: E731
            d = control.__dict__
            changes = {n: (self._fonts(d.get(n)) if n == "fonts" and control is self.page
                           else encode_value(d.get(n), new)) for n in names}
            sent = control._sent
            if sent is not None:
                if control._type == "view":       # a refreshed screen sets every part again: send what differs
                    changes = {n: v for n, v in changes.items() if v != sent.get(n)}
                for n, v in changes.items():
                    if v is None:
                        sent.pop(n, None)
                    else:
                        sent[n] = v
            if changes:
                updates.append([control._id, changes])
        if len(self.nodes) > self._gc_at:
            self._collect_garbage()
        if not self._defs and not updates and not self._drops:
            return None
        msg = ["p", self._defs, updates, self._drops]
        self.stats["nodes_sent"] += len(self._defs)
        self._defs, self._drops = [], []
        return msg

    def _collect_garbage(self) -> None:
        seen: set[int] = set()
        stack: list[Any] = [self.page]
        while stack:
            v = stack.pop()
            if isinstance(v, Control):
                if id(v) in seen:
                    continue
                seen.add(id(v))
                stack.extend(x for k, x in list(v.__dict__.items()) if k[0] != "_" and x is not None)
            elif isinstance(v, (list, tuple)):
                stack.extend(v)
            elif isinstance(v, Value):
                stack.extend(list(v.__dict__.values()))
            elif isinstance(v, dict):
                stack.extend(v.values())
        for cid, c in list(self.nodes.items()):
            if id(c) not in seen:
                del self.nodes[cid]
                self._drops.append(cid)
                object.__setattr__(c, "_session", None)
                object.__setattr__(c, "_id", None)
                try:
                    c.will_unmount()
                except Exception:
                    log.exception("will_unmount of %r failed", c)
        self._gc_at = max(2000, 2 * len(self.nodes))

    def invoke(self, control: Control, method: str, args: dict) -> None:
        self.flush()
        with self.lock:
            new = lambda c: self._ref(c, control)  # noqa: E731
            msg = ["c", control._id, method, encode_value(args, new)]
            pending = self._collect()
            if pending is not None:
                self._write(pending)
            self._write(msg)

    def _write(self, msg: Any) -> None:
        if self.closed:          # the client went away: nothing to draw on
            return
        data = frame(msg)
        self.stats["patches"] += 1
        self.stats["bytes"] += len(data)
        self._send(data)

    # ---------------------------------------------------------------- closing
    def add_close_hook(self, hook: Callable[[], Any]) -> None:
        """Run ``hook`` once when the client disconnects (the window closed, the phone left)."""
        if self.closed:
            hook()
        else:
            self._on_close.append(hook)

    def close(self) -> None:
        """The client is gone: stop sending, tell the app (``page.on_disconnect``), free its work."""
        if self.closed:
            return
        self.closed = True
        handler = self.page.__dict__.get("on_disconnect")
        hooks, self._on_close = self._on_close, []
        if handler is not None:
            hooks.insert(0, lambda: handler(Event(self.page, "disconnect")))
        for hook in hooks:
            try:
                result = hook()
                if inspect.isawaitable(result) and self.loop is not None and not self.loop.is_closed():
                    asyncio.ensure_future(result, loop=self.loop)
            except Exception:
                log.exception("Closing hook failed")
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    # ---------------------------------------------------------------- the phone's camera, files, location...
    def ask_phone(self, method: str, args: dict, done: Callable[[Any], None], error: Callable[[str, str], None]) -> None:
        """Ask Android something; the answer comes back as a "phone_result" event."""
        if not self._phone_ok:
            return error("unsupported", "")
        call = self._next_call
        self._next_call += 1
        self._calls[call] = (done, error)
        self.invoke(self.page, "phone", {"call": call, "method": method, "args": args})

    MAX_FILE = 200 * 1024 * 1024       # from a phone over Wi-Fi, while developing

    def _file_part(self, call: int, index: int, part: bytes) -> None:
        import tempfile

        if call not in self._calls or not isinstance(part, bytes):
            return                      # nobody asked for it
        out = self._incoming.get((call, index))
        if out is None:
            out = self._incoming[call, index] = tempfile.NamedTemporaryFile(prefix="mobix-", delete=False)
        if out.tell() + len(part) <= self.MAX_FILE:
            out.write(part)
        else:
            self._calls.pop(call)[1]("failed", "The file is over 200 MB")

    def _phone_result(self, data: dict) -> None:
        import os

        call = data.get("call")
        parts = {k[1]: self._incoming.pop(k) for k in [k for k in self._incoming if k[0] == call]}
        for f in parts.values():
            f.close()
        waiting = self._calls.pop(call, None)
        if waiting is None:
            return
        done, error = waiting
        if data.get("error"):
            return self.call(error, str(data["error"]), str(data.get("message") or ""))
        value = data.get("value")
        if isinstance(value, list) and self.remote:
            for i, item in enumerate(value):
                if isinstance(item, dict) and i in parts:
                    # Named like on the phone, in a folder of its own.
                    folder = parts[i].name + ".d"
                    os.mkdir(folder)
                    name = os.path.basename(str(item.get("name") or "file").replace("\\", "/")).lstrip(".") or "file"
                    if os.name == "nt":
                        name = "".join("_" if c in '<>:"|?*' or ord(c) < 32 else c for c in name)
                    item["path"] = os.path.join(folder, name)
                    os.replace(parts[i].name, item["path"])
        self.call(done, value)

    # ---------------------------------------------------------------- events
    def handle(self, msg: list) -> None:
        kind = msg[0]
        if kind == "f" and len(msg) > 3:
            self._file_part(msg[1], msg[2], msg[3])
        elif kind == "e" and msg[1] == 1 and msg[2] == "phone_result" and isinstance(msg[3], dict):
            self._phone_result(msg[3])
            self.flush()
        elif kind == "e":
            _, cid, name, data = msg
            control = self.nodes.get(cid)
            if control is None:
                return
            self._apply_event_state(control, name, data)
            handler = control.__dict__.get("on_" + name)
            if handler is not None:
                self.call(handler, Event(control, name, data))
            self.flush()
        elif kind == "a" and len(msg) > 1:
            path = str(msg[1])
            with self.lock:
                self._write(["a", path, self.asset_bytes(path)])

    # Pictures for Mobix Preview: only files inside the project's assets folder, and not huge ones.
    MAX_ASSET = 20 * 1024 * 1024

    def asset_bytes(self, src: str) -> bytes | None:
        """The bytes of ``src`` inside the assets folder, for a phone over Wi-Fi; None otherwise."""
        import os

        if not self.remote:                # the window and the APK read their files themselves
            return None
        base = os.path.realpath(getattr(self.page, "assets_dir", None) or "assets")
        path = os.path.realpath(os.path.join(base, src.lstrip("/\\")))
        if os.path.isabs(src):             # a photo the app keeps: PhoneFile.save()
            from ..phone import media_dir
            media = str(media_dir())
            if os.path.realpath(src).startswith(media + os.sep):
                base, path = media, os.path.realpath(src)
        try:
            inside = os.path.commonpath([base, path]) == base
        except ValueError:                 # Windows: another drive (C: vs D:) is never inside
            inside = False
        if not inside or not os.path.isfile(path):
            return None                    # ../../.ssh/id_rsa and friends stay on the computer
        try:
            if os.path.getsize(path) > self.MAX_ASSET:
                return None
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def _apply_event_state(self, control: Control, name: str, data: Any) -> None:
        d = control.__dict__
        if name == "submit":
            object.__setattr__(control, "_sent", None)    # a sent form starts over: the next field is a new one
        sent = control._sent
        if isinstance(data, dict):
            if sent is not None:                 # the client already shows what the person did
                sent.update((k, data[k]) for k in ("value", "selected_index") if data.get(k) is not None)
            if name in _VALUE_EVENTS and "value" in data:
                value = data["value"]
                if control._type in ("datepicker", "timepicker") and isinstance(value, str):
                    from datetime import date, time
                    value = (date if control._type == "datepicker" else time).fromisoformat(value)
                d["value"] = value
            if "selected_index" in data:
                d["selected_index"] = data["selected_index"]
        if control._type == "pageview" and name == "change":
            d["selected_index"] = int(data)
        elif control._type == "page" and name == "platform_brightness_change":
            self.page.platform_brightness = Brightness.DARK if data == "dark" else Brightness.LIGHT
        elif name == "dismiss":
            d["open"] = False
            dialogs = self.page.dialogs
            for i, x in enumerate(dialogs):
                if x is control:
                    del dialogs[i]
                    break

    def call(self, handler: Callable[..., Any], *args: Any) -> None:
        if self.closed:
            return
        try:
            if inspect.iscoroutinefunction(handler):
                self.run_task(self._guarded, handler(*args))
            else:
                result = handler(*args)
                if inspect.isawaitable(result):   # e.g. lambda e: load(e) with an async load
                    self.run_task(self._guarded, result)
        except Exception as exc:
            self._handler_failed(exc)

    def _handler_failed(self, exc: BaseException) -> None:
        log.exception("Event handler failed", exc_info=exc)
        report = self.page.__dict__.get("_mobix_on_error")
        if report is not None:   # MobixApp shows a short message instead of a silent no-op
            try:
                report(exc)
            except Exception:
                log.exception("Error report failed")

    async def _guarded(self, awaitable: Any) -> Any:
        try:
            return await awaitable
        except Exception as exc:
            self._handler_failed(exc)
            return None

    # ---------------------------------------------------------------- tasks
    def run_task(self, handler: Callable[..., Any], *args: Any, **kw: Any) -> Any:
        if self.loop is None:
            raise RuntimeError("no event loop")
        if self.closed:
            return None
        coro = handler(*args, **kw)

        async def wrapped() -> Any:
            try:
                return await coro
            finally:
                self.flush()

        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            return self.loop.create_task(wrapped())
        return asyncio.run_coroutine_threadsafe(wrapped(), self.loop)

    def run_thread(self, handler: Callable[..., Any], *args: Any, **kw: Any) -> None:
        if self.closed:
            return
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="mobix")

        def run() -> None:
            try:
                handler(*args, **kw)
            except Exception:
                log.exception("Background work failed")
            finally:
                self.flush()
        self._executor.submit(run)



__all__ = ["Page", "Window", "Session", "PropList"]
