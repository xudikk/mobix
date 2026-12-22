"""Redrawing a screen without starting over.

A view builds its controls anew on every refresh. Sending them all would make the phone throw
away what it shows: long lists are laid out again, the keyboard closes, the list jumps to the top.
Here each new control takes the place (the id on the phone) of the control that stood in the same
spot, so only the properties that really changed travel, and Flutter keeps the rest as it is.
"""

from __future__ import annotations

from typing import Any

from .core import LOCAL, Control, Value, encode_value
from .wire import Ref

# Controls the client draws purely from their properties. The others keep something of their own
# (the page of a PageView, the tab of a Tabs...) and are created anew, as before.
KEPT = frozenset("""
    container column row stack listview gridview divider vdivider safearea card placeholder
    transparentpointer shimmer rotation scale gesturedetector text icon image circleavatar progressbar
    progressring button filledbutton filledtonalbutton outlinedbutton textbutton iconbutton fab chip
    textfield switch checkbox slider listtile appbar navigationbar bottomappbar pagelet badge radio radiogroup
    webview video
""".split())

# A text field may only stand in for the same question: "Name" never turns into "Password".
_SAME_FIELD = ("label", "hint_text", "password", "keyboard_type", "multiline")
_NEW = object()


def _children(v: Any) -> list[Control]:
    if isinstance(v, Control):
        return [v]
    if isinstance(v, (list, tuple)):
        return [c for x in v for c in _children(x)]
    if isinstance(v, dict):
        return [c for x in v.values() for c in _children(x)]
    if isinstance(v, Value):
        return [c for x in v.__dict__.values() for c in _children(x)]
    return []


def _props(c: Control) -> list[tuple[str, Any]]:
    return [(k, v) for k, v in list(c.__dict__.items()) if v is not None and k[0] != "_" and k not in LOCAL]


def _look(c: Control) -> tuple:
    """What a control says, to recognise the same row after one was added or removed above it."""
    plain, inner = [], []
    for k, v in _props(c):
        if isinstance(v, (str, int, float)):
            plain.append((k, v))
        else:
            inner.extend(_look(x) for x in _children(v))
    return (c._type, tuple(sorted(plain, key=lambda kv: kv[0])), tuple(inner))


def _pairs(old: list[Control], new: list[Control]) -> list[tuple[Control, Control]]:
    out: list[tuple[Control, Control]] = []
    if any(c.key is not None for c in new):
        keyed = {str(c.key): c for c in old if c.key is not None}
        out = [(keyed.pop(str(c.key)), c) for c in new if c.key is not None and str(c.key) in keyed]
        old, new = [c for c in old if c.key is None], [c for c in new if c.key is None]
    if len(old) != len(new) and old and new:
        a, b = [_look(c) for c in old], [_look(c) for c in new]
        short = min(len(a), len(b))
        head = 0
        while head < short and a[head] == b[head]:
            head += 1
        tail = 0
        while tail < short - head and a[-1 - tail] == b[-1 - tail]:
            tail += 1
        out += zip(old[:head], new[:head])
        if tail:
            out += zip(old[-tail:], new[-tail:])
        old, new = old[head:len(old) - tail], new[head:len(new) - tail]
    out += zip(old, new)
    return out


class _Reconciler:
    def __init__(self, session: Any, fresh: list[Control]) -> None:
        self.session = session
        self.in_use: set[int] = set()        # controls the app itself keeps and shows again
        stack = list(fresh)
        seen: set[int] = set()
        while stack:
            c = stack.pop()
            if id(c) in seen:
                continue
            seen.add(id(c))
            if c._session is not None:
                self.in_use.add(id(c))
            for _, v in _props(c):
                stack.extend(_children(v))

    def _fits(self, old: Control, new: Control) -> bool:
        cls = type(new)
        if (type(old) is not cls or old is new or new._type not in KEPT or new._session is not None
                or old._session is not self.session or old._sent is None or id(old) in self.in_use
                or self.session.nodes.get(old._id) is not old or old.key != new.key
                or cls.did_mount is not Control.did_mount or cls.will_unmount is not Control.will_unmount):
            return False
        return new._type != "textfield" or all(getattr(old, n) == getattr(new, n) for n in _SAME_FIELD)

    def prop(self, old: Any, new: Any, parent: Control) -> None:
        """Pair the controls inside one property (a single control or a list of them)."""
        if isinstance(new, Control):
            if isinstance(old, Control):
                self.take(old, new, parent)
        elif isinstance(new, (list, tuple)) and isinstance(old, (list, tuple)):
            for a, b in _pairs([c for c in old if isinstance(c, Control)],
                               [c for c in new if isinstance(c, Control)]):
                self.take(a, b, parent)

    def take(self, old: Control, new: Control, parent: Control | None) -> None:
        if not self._fits(old, new):
            return
        s, put = self.session, object.__setattr__
        sent, cid = old._sent, old._id
        s._dirty.pop(old, None)
        put(old, "_session", None)
        put(old, "_id", None)
        put(old, "_last_page", s.page)       # a handler that is still running may ask for e.control.page
        put(new, "_session", s)
        put(new, "_id", cid)
        put(new, "_parent", parent)
        put(new, "_sent", sent)
        s.nodes[cid] = new
        before = old.__dict__
        props = _props(new)
        for name, v in props:
            self.prop(before.get(name), v, new)
        new.before_update()

        def ref(c: Control) -> Any:
            return Ref(c._id) if c._session is s and c._id in s.nodes else _NEW

        names = {n for n in sent if new.__dict__.get(n) is None}
        for name, v in props:
            if name not in sent or encode_value(v, ref) != sent[name]:
                names.add(name)
        if names:
            s._dirty.setdefault(new, set()).update(names)


def reconcile(session: Any, pairs: list[tuple[Any, Any]], owner: Control) -> None:
    """``pairs``: what stood on the screen and what the view returned now, part by part."""
    with session.lock:
        r = _Reconciler(session, [c for _, new in pairs for c in _children(new)])
        for old, new in pairs:
            r.prop(old, new, owner)
