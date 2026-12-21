"""Mobix's own renderer: wire format, change tracking and events (no client needed)."""

from mobix.render import canvas as cv
from mobix.render import controls as c
from mobix.render import values as v
from mobix.render.page import Session
from mobix.render.wire import Ref, decode, encode


def test_wire_roundtrip():
    data = ["p", [[2, "text", {"value": "Salom 👋", "size": 14.5, "n": -3, "big": 2 ** 40}]], [], [7],
            {"ref": Ref(9), "b": b"\x00\x01", "t": True, "none": None, "long": "x" * 70000}]
    assert decode(encode(data)) == data


def _session():
    sent = []
    s = Session(lambda b: sent.append(decode(b[4:])))
    return s, sent


def test_first_flush_sends_the_tree_then_only_changes():
    s, sent = _session()
    label = c.Text("one", size=12)
    s.page.views.append(c.View("/", [c.Column([label, c.Container(padding=v.Padding.symmetric(horizontal=4))])]))
    s.flush()
    kind, defs, updates, drops = sent[-1]
    assert kind == "p" and not updates and not drops
    types = {d[1] for d in defs}
    assert {"page", "view", "column", "text", "container", "window"} <= types
    text_def = next(d for d in defs if d[1] == "text")
    assert text_def[2] == {"value": "one", "size": 12}
    label.value = "two"
    s.flush()
    assert sent[-1] == ["p", [], [[label._id, {"value": "two"}]], []]
    s.flush()                       # nothing changed: nothing sent
    assert len(sent) == 2


def test_list_changes_and_new_children():
    s, sent = _session()
    col = c.Column()
    s.page.views.append(c.View("/", [col]))
    s.flush()
    col.controls.append(c.Text("new"))
    s.flush()
    _, defs, updates, _ = sent[-1]
    assert defs[0][1] == "text"
    assert updates == [[col._id, {"controls": [Ref(defs[0][0])]}]]


def test_removed_controls_are_dropped_and_unmounted():
    s, sent = _session()
    gone = []

    class Probe(c.Container):
        def will_unmount(self):
            gone.append(self)

    col = c.Column([Probe()])
    s.page.views.append(c.View("/", [col]))
    s.flush()
    probe = col.controls[0]
    col.controls.clear()
    s._gc_at = 0          # collect now (normally once many controls piled up)
    s.flush()
    assert probe._id is None and gone == [probe]
    assert sent[-1][3]          # its id was dropped on the client


def test_events_update_values_and_call_handlers():
    s, _ = _session()
    seen = []
    field = c.TextField(value="", on_change=lambda e: seen.append((e.control.value, e.data)))
    s.page.views.append(c.View("/", [field]))
    s.flush()
    s.handle(["e", field._id, "change", {"value": "abc"}])
    assert field.value == "abc" and seen == [("abc", {"value": "abc"})]
    resized = []
    canvas = cv.Canvas(on_resize=lambda e: resized.append((e.width, e.height)))
    s.page.views[0].controls.append(canvas)
    s.flush()
    s.handle(["e", canvas._id, "resize", {"width": 300.0, "height": 120.0}])
    assert resized == [(300.0, 120.0)]


def test_values_and_enums_encode_compactly():
    from mobix.render import Alignment, Colors, FontWeight, Icons
    from mobix.render.core import encode_value

    g = v.LinearGradient(colors=["#000000", Colors.WHITE], begin=Alignment.TOP_LEFT, end=Alignment.BOTTOM_RIGHT)
    assert encode_value(g, None) == {"colors": ["#000000", "white"], "begin": [-1, -1], "end": [1, 1], "_": "linear"}
    assert encode_value(v.Padding.only(left=4), None) == [4, 0, 0, 0]
    assert encode_value(FontWeight.W_700, None) == "w700"
    assert Icons.HOME_ROUNDED == "home_rounded" and getattr(Icons, "NOT_AN_ICON", None) is None
