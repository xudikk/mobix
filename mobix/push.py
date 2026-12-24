"""Notifications from your server, also while the app is closed.

    # settings.py                                   (and google-services.json next to manage.py)
    PUSH_URL = "https://example.com/api/push/"

    # a view, after the person logged in
    from mobix import push, sync

    sync.login(token)                                # your server's token for this person
    push.register(request)                           # asks for the permission, tells your server about this phone

    push.unregister(request)                         # before sync.logout()

The server sends with ``mobix.contrib.push``: ``send(user, "Order ready", route="/orders/4")``. A tap opens that
screen. Firebase Cloud Messaging carries the messages; docs/guide/push.md says how to set it up.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from . import http, phone, storage
from .conf import settings

log = logging.getLogger("mobix")

__all__ = ["register", "unregister", "is_registered"]

_KEY = "mobix.push"                 # {"fid": this phone's address, "sent": the one your server has, "at": since when}
FIRST_PAUSE, LONGEST_PAUSE = 5.0, 300.0
AGAIN_AFTER = 7 * 86400             # tell the server now and then that this phone is still there
_turn = 0                           # an answer from before unregister() or another register() counts no more


def is_registered() -> bool:
    """This person wants notifications here (``register()`` went through on the phone)."""
    return bool(storage.get(_KEY))


def register(request: Any, on_done: Callable[[], Any] | None = None, on_error: Callable[[Any], Any] | None = None) -> None:
    """Ask the person, and give your server this phone's address, with the token of ``sync.login()``.

    ``on_done()`` runs when the server has it. Without internet that comes later, by itself. ``on_error(error)`` gets a
    PhoneError: ``denied``, ``denied_forever``, ``no_push`` (not in this build), or ``failed`` with the server's reason.
    """
    if not settings.PUSH_URL:
        raise ValueError('Set PUSH_URL in settings.py, like "https://example.com/api/push/"')
    global _turn
    _turn += 1
    turn = _turn

    def got(fid: Any) -> None:
        if turn == _turn:
            storage.set(_KEY, {"fid": str(fid), "sent": "", "at": 0})
            _tell(request.app, turn, on_done, on_error)
    phone.ask(request, "push_register", {}, got, on_error)


def unregister(request: Any) -> None:
    """No more notifications on this phone: at once, also without internet. Call it before ``sync.logout()``."""
    global _turn
    _turn += 1
    state = storage.get(_KEY)
    storage.delete(_KEY)
    phone.ask(request, "push_unregister", {}, lambda done: None, lambda error: None)
    if state:
        api = _client()             # with the token, before logout() deletes it
        request.background(lambda: _post(api, state["fid"], False), lambda answer: None, lambda exc: None)


def start(app: Any) -> None:
    """The app was opened: the address may be a new one, or your server may not have it yet."""
    state = storage.get(_KEY)
    session = getattr(app.page, "_session", None)
    if not state or getattr(app.page, "platform", None) != "android" or not hasattr(session, "ask_phone"):
        return
    turn = _turn

    def got(fid: Any) -> None:
        if turn != _turn:
            return
        if fid != state["sent"] or time.time() - state["at"] > AGAIN_AFTER:
            storage.set(_KEY, {**state, "fid": str(fid)})
            _tell(app, turn)
    session.ask_phone("push_id", {}, got, lambda code, detail: log.warning("push: %s %s", code, detail))


def _client() -> http.Client:
    import urllib.parse

    from .sync import _TOKEN, _own_network

    token = storage.get(_TOKEN)
    return http.Client(headers={"Authorization": token} if token else {}, timeout=20,
                       allow_http=_own_network(urllib.parse.urlsplit(settings.PUSH_URL).hostname or ""))


def _post(api: http.Client, fid: str, on: bool) -> http.Response | None:
    """The server's answer. None: no connection, or the server is down or busy."""
    try:
        r = api.post(settings.PUSH_URL, json={"fid": fid, "on": on})
    except http.NetworkError as exc:
        log.info("push: %s", exc)
        return None
    return None if r.status >= 500 or r.status in (408, 429) else r


def _tell(app: Any, turn: int, on_done: Any = None, on_error: Any = None, fails: int = 0) -> None:
    fid, api = storage.get(_KEY)["fid"], _client()

    def answered(r: http.Response | None) -> None:
        if turn != _turn:
            return
        if r is None:
            again = threading.Timer(min(LONGEST_PAUSE, FIRST_PAUSE * 2 ** fails), app._call_ui, (once_more, None))
            again.daemon = True
            again.start()
        elif r.ok:
            storage.set(_KEY, {"fid": fid, "sent": fid, "at": time.time()})
            if on_done is not None:
                on_done()
        else:
            from .sync import _reason

            log.warning("push: the server refused this phone: %s", _reason(r))
            if on_error is not None:
                on_error(phone.PhoneError("failed", _reason(r)))

    def once_more(_: Any) -> None:
        if turn == _turn:
            _tell(app, turn, on_done, on_error, fails + 1)
    app.background(lambda: _post(api, fid, True), answered)
