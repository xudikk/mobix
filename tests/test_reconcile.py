"""A refreshed screen sends only what changed, and keeps what is on the phone in its place."""

import pytest

from mobix import _ft, ui
from mobix.app import VIEW_PARTS, morph
from mobix.render.page import Session
from mobix.render.reconcile import reconcile
from mobix.render.wire import Ref, decode

pytestmark = pytest.mark.skipif(_ft.RENDERER != "native", reason="Mobix's own renderer")


class Phone:
    def __init__(self, view):
        self.got = []
        self.session = Session(lambda data: self.got.append(data))
        self.view = view
        self.session.page.views.append(view)
        self.session.flush()
        self.got.clear()

    def refresh(self, new):
        parts = [(getattr(self.view, p, None), getattr(new, p, None)) for p in VIEW_PARTS if p != "data"]
        reconcile(self.session, parts, self.view)
        morph(self.view, new)
        self.session.flush()
        size, self.got[:] = sum(map(len, self.got)), []
        return size

    def event(self, control, name, data):
        self.session.handle(["e", control._id, name, data])


def rows(names, done=()):
    return ui.View("/", [ui.ListTile(leading=ui.Checkbox(value=n in done), title=ui.Text(n), on_click=lambda e: 0)
                         for n in names])


def test_only_the_changed_row_travels():
    names = [f"Task {i}" for i in range(200)]
    phone = Phone(rows(names))
    assert phone.refresh(rows(names)) == 0
    ids = [c._id for c in phone.view.controls]
    assert phone.refresh(rows(names, {"Task 7"})) < 60
    assert [c._id for c in phone.view.controls] == ids


def test_a_removed_or_added_row_keeps_the_others():
    phone = Phone(rows("abcde"))
    ids = {c.title.value: c._id for c in phone.view.controls}
    phone.refresh(rows("abde"))
    assert {c.title.value: c._id for c in phone.view.controls} == {k: v for k, v in ids.items() if k != "c"}
    phone.refresh(rows("xabde"))
    now = {c.title.value: c._id for c in phone.view.controls}
    assert all(now[k] == ids[k] for k in "abde") and now["x"] not in ids.values()


def test_keys_follow_a_moved_row():
    make = lambda names: ui.View("/", [ui.Container(content=ui.Text(n), key=n) for n in names])  # noqa: E731
    phone = Phone(make("abc"))
    ids = {c.key: c._id for c in phone.view.controls}
    phone.refresh(make("cab"))
    assert [c._id for c in phone.view.controls] == [ids["c"], ids["a"], ids["b"]]


def test_events_reach_the_new_control():
    seen = []
    make = lambda n: ui.View("/", [ui.TextButton("Go", on_click=lambda e: seen.append(n))])  # noqa: E731
    phone = Phone(make(1))
    phone.refresh(make(2))
    phone.event(phone.view.controls[0], "click", None)
    assert seen == [2]


def test_a_search_box_keeps_its_place_and_text():
    make = lambda q, n: ui.View("/", [ui.TextField(hint_text="Search", value=q, on_change=lambda e: 0),  # noqa: E731
                                      *[ui.Text(f"{q}{i}") for i in range(n)]])
    phone = Phone(make("", 5))
    field = phone.view.controls[0]
    cid = field._id
    phone.event(field, "change", {"value": "mi"})
    phone.refresh(make("mi", 2))
    assert phone.view.controls[0]._id == cid and phone.view.controls[0].value == "mi"
    assert field.page is phone.session.page            # the handler may still ask its old control
    phone.event(phone.view.controls[0], "submit", {"value": "mi"})
    phone.refresh(make("", 2))
    assert phone.view.controls[0]._id != cid           # a sent form starts with a new field


def test_what_the_person_ticked_can_be_taken_back():
    make = lambda: ui.View("/", [ui.Checkbox(value=False)])  # noqa: E731
    phone = Phone(make())
    phone.event(phone.view.controls[0], "change", {"value": True})
    assert phone.refresh(make()) > 0


def test_other_questions_and_kept_controls_are_not_mixed_up():
    phone = Phone(ui.View("/", [ui.TextField(label="Name"), ui.Text("x")]))
    first = phone.view.controls[0]._id
    kept = phone.view.controls[1]                      # the app holds on to this one
    phone.refresh(ui.View("/", [ui.TextField(label="Password", password=True), ui.Text("new"), kept]))
    a, b, c = phone.view.controls
    assert a._id != first and c is kept and b._id != c._id


def test_the_client_ends_up_with_the_same_tree():
    """Whatever the change, replaying the patches gives what the view returned."""
    import random
    rnd = random.Random(4)

    def tree(depth=0):
        kind = rnd.choice(["text", "row", "box", "tile"] if depth < 3 else ["text"])
        if kind == "text":
            return ui.Text(rnd.choice("abc"), size=rnd.choice([None, 12, 14]))
        if kind == "row":
            return ui.Row([tree(depth + 1) for _ in range(rnd.randint(0, 4))], spacing=rnd.choice([None, 4]))
        if kind == "box":
            return ui.Container(content=tree(depth + 1), padding=rnd.choice([None, 8]))
        return ui.ListTile(title=tree(depth + 1), on_click=rnd.choice([None, lambda e: 0]))

    nodes = {}

    def take(data):
        kind, defs, updates, drops = decode(data[4:])
        assert kind == "p"
        for cid, type_, props in defs:
            nodes[cid] = (type_, dict(props))
        for cid, props in updates:
            for k, v in props.items():
                nodes[cid][1].pop(k, None) if v is None else nodes[cid][1].__setitem__(k, v)
        for cid in drops:
            del nodes[cid]

    def drawn(v):
        if isinstance(v, Ref):
            type_, props = nodes[v.id]
            return type_, {k: drawn(x) for k, x in props.items()}
        return [drawn(x) for x in v] if isinstance(v, list) else v

    def expected(c):
        def enc(v):
            if isinstance(v, ui.Control):
                return expected(v)
            if isinstance(v, (list, tuple)):
                return [enc(x) for x in v]
            return True if callable(v) else v
        return c._type, {k: enc(v) for k, v in c.__dict__.items() if v is not None and k[0] != "_"}

    session = Session(take)
    view = ui.View("/", [tree() for _ in range(5)])
    session.page.views.append(view)
    session.flush()
    for _ in range(150):
        new = ui.View("/", [tree() for _ in range(rnd.randint(1, 6))])
        want = [expected(c) for c in new.controls]
        reconcile(session, [(view.controls, new.controls)], view)
        morph(view, new)
        session.flush()
        assert drawn([Ref(c._id) for c in view.controls]) == want
