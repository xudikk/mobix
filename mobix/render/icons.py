"""Material icons by name: ``Icons.HOME_ROUNDED`` is the string "home_rounded".

The names are Flutter's own (mobix/render/icons.txt, generated from the
Flutter SDK); the client draws them from the Material Icons font.
"""

from __future__ import annotations

from pathlib import Path

_names: frozenset[str] | None = None


def names() -> frozenset[str]:
    global _names
    if _names is None:
        text = (Path(__file__).parent / "icons.txt").read_text(encoding="utf-8")
        _names = frozenset(text.split())
    return _names


class _IconsMeta(type):
    def __getattr__(cls, name: str) -> str:
        if name.startswith("_"):
            raise AttributeError(name)
        low = name.lower()
        if low in names():
            return low
        raise AttributeError(f"No icon named {name}")

    def __iter__(cls):
        return iter(sorted(names()))

    def __len__(cls) -> int:
        return len(names())

    def __contains__(cls, name: object) -> bool:
        return isinstance(name, str) and name.lower() in names()


class Icons(metaclass=_IconsMeta):
    """``Icons.HOME`` -> "home". Any icon of https://fonts.google.com/icons by its Flutter name."""
