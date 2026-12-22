"""The building blocks of Mobix's own renderer: controls, value types and events.

A control is a plain Python object. Setting one of its public attributes marks
it changed; ``page.update()`` (or ``control.update()``) then sends only the
changed properties to the Flutter client, so a screen with thousands of
controls costs nothing to update when one label changes.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable

from .wire import Ref

# Attributes that live on the Python side only.
LOCAL = frozenset({"data", "page", "parent"})


class Value:
    """A small immutable-looking record sent by value (Padding, Border, TextStyle...)."""

    _args: tuple[str, ...] = ()
    _tag: str | None = None          # sent as "_" when the client must know the kind

    def __init__(self, *args: Any, **kw: Any) -> None:
        for name, value in zip(self._args, args):
            kw.setdefault(name, value)
        self.__dict__.update(kw)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return None

    def __eq__(self, other: object) -> bool:
        return type(other) is type(self) and other.__dict__ == self.__dict__

    def __hash__(self) -> int:
        return hash((type(self).__name__, tuple(sorted((k, repr(v)) for k, v in self.__dict__.items()))))

    def __repr__(self) -> str:
        inner = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{type(self).__name__}({inner})"

    def _wire(self, enc: Callable[[Any], Any]) -> Any:
        out = {k: enc(v) for k, v in self.__dict__.items() if v is not None and not k.startswith("_")}
        if self._tag:
            out["_"] = self._tag
        return out


class PropList(list):
    """A list property: changing it (append, remove...) marks its control changed."""

    __slots__ = ("_owner", "_name")

    def __init__(self, owner: "Control", name: str, items: Iterable[Any] = ()) -> None:
        super().__init__(items)
        self._owner = owner
        self._name = name

    def _touch(self) -> None:
        self._owner._changed(self._name)

    def append(self, x: Any) -> None:
        super().append(x)
        self._touch()

    def extend(self, xs: Iterable[Any]) -> None:
        super().extend(xs)
        self._touch()

    def insert(self, i: int, x: Any) -> None:
        super().insert(i, x)
        self._touch()

    def remove(self, x: Any) -> None:
        for i, y in enumerate(self):     # by identity, like the rest of Mobix
            if y is x:
                super().__delitem__(i)
                self._touch()
                return
        super().remove(x)
        self._touch()

    def pop(self, i: int = -1) -> Any:
        x = super().pop(i)
        self._touch()
        return x

    def clear(self) -> None:
        super().clear()
        self._touch()

    def sort(self, *a: Any, **kw: Any) -> None:
        super().sort(*a, **kw)
        self._touch()

    def reverse(self) -> None:
        super().reverse()
        self._touch()

    def __setitem__(self, i: Any, x: Any) -> None:
        super().__setitem__(i, x)
        self._touch()

    def __delitem__(self, i: Any) -> None:
        super().__delitem__(i)
        self._touch()

    def __iadd__(self, xs: Iterable[Any]) -> "PropList":
        super().extend(xs)
        self._touch()
        return self

    def __imul__(self, n: Any) -> "PropList":
        super().__imul__(n)
        self._touch()
        return self


class Control:
    """Base of every control. Public attributes are its properties on the phone."""

    _type = "control"
    _args: tuple[str, ...] = ()       # names of the positional arguments
    _defaults: dict[str, Any] = {}
    _session: Any = None              # set while the control is on screen
    _id: int | None = None
    _parent: Any = None
    _sent: dict[str, Any] | None = None    # the properties as the client has them now
    _last_page: Any = None            # its page, once a refreshed screen put a new control in its place

    def __init__(self, *args: Any, **kw: Any) -> None:
        if len(args) > len(self._args):
            raise TypeError(f"{type(self).__name__} takes at most {len(self._args)} positional arguments")
        for name, value in zip(self._args, args):
            if name in kw:
                raise TypeError(f"{type(self).__name__} got two values for {name!r}")
            kw[name] = value
        for name, value in self._defaults.items():
            if name not in kw and name not in self.__dict__:
                kw[name] = list(value) if isinstance(value, list) else value
        for name, value in kw.items():
            setattr(self, name, value)

    # -------------------------------------------------------------- properties
    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return None                   # an unset property reads as None, like in Flet

    def __setattr__(self, name: str, value: Any) -> None:
        if name[0] == "_":
            object.__setattr__(self, name, value)
            return
        if type(value) is list or type(value) is tuple:
            value = PropList(self, name, value)
        elif type(value) is PropList and value._owner is not self:
            value = PropList(self, name, value)
        d = self.__dict__
        if d.get(name, _MISSING) is value and type(value) is not PropList:
            return
        d[name] = value
        if self._session is not None and name not in LOCAL:
            self._session.dirty(self, name)

    def _changed(self, name: str) -> None:
        if self._session is not None:
            self._session.dirty(self, name)

    @property
    def page(self) -> Any:
        s = self._session
        return s.page if s is not None else self._last_page

    @property
    def parent(self) -> Any:
        return self._parent

    # ------------------------------------------------------------------ hooks
    def did_mount(self) -> None:
        """Called once the control is on screen."""

    def will_unmount(self) -> None:
        """Called when the control left the screen."""

    def before_update(self) -> None:
        """Called before the control's properties are sent."""

    def update(self) -> None:
        """Send this control's changes (and everything else waiting) to the screen."""
        if self._session is not None:
            self._session.flush()

    def _invoke(self, method: str, args: dict | None = None) -> None:
        if self._session is not None:
            self._session.invoke(self, method, args or {})

    def __repr__(self) -> str:
        return f"<{type(self).__name__} #{self._id}>"

    # Identity comparisons only: two different labels with the same text are different controls.
    __eq__ = object.__eq__
    __hash__ = object.__hash__


_MISSING = object()


class Event:
    """What an event handler receives: ``e.control``, ``e.data`` and the event's own fields."""

    def __init__(self, control: Control, name: str, data: Any = None) -> None:
        self.control = control
        self.name = name
        self.data = data
        self.page = control.page
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(k, str) and k not in self.__dict__:
                    setattr(self, k, v)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return None

    def __repr__(self) -> str:
        return f"<Event {self.name} on {self.control!r} data={self.data!r}>"


def encode_value(v: Any, new: Callable[[Control], Ref]) -> Any:
    """Turn a property value into what goes on the wire. ``new`` registers controls."""
    t = type(v)
    if v is None or t is str or t is int or t is float or t is bool:
        return v
    if isinstance(v, Control):
        return new(v)
    if t is PropList or t is list or t is tuple:
        return [encode_value(x, new) for x in v]
    if isinstance(v, Value):
        return v._wire(lambda x: encode_value(x, new))
    if t is dict:
        return {str(k): encode_value(x, new) for k, x in v.items()}
    if isinstance(v, (str, int, float)):     # enums
        return v
    if callable(v):
        return True
    if hasattr(v, "isoformat"):               # date, time, datetime
        return v.isoformat()
    return None
