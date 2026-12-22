"""Tabs, pickers, Markdown, date fields, rich text and the phone's own actions."""

import datetime as dt
from types import SimpleNamespace

import pytest

from mobix import _ft, db, forms, ui
from mobix.markdown import parse, spans

pytestmark = pytest.mark.skipif(_ft.RENDERER != "native", reason="Mobix's own renderer")


def _session():
    from mobix.render.page import Session
    from mobix.render.wire import decode

    sent = []
    return Session(lambda b: sent.append(decode(b[4:]))), sent


def test_date_picker_gives_a_date():
    s, sent = _session()
    got = []
    p = ui.DatePicker(value=dt.date(2026, 12, 22), first_date=dt.date(2026, 1, 1),
                      on_change=lambda e: got.append(e.control.value))
    s.page.show_dialog(p)
    wire = next(d[2] for m in sent if m[0] == "p" for d in m[1] if d[1] == "datepicker")
    assert wire["value"] == "2026-12-22" and wire["first_date"] == "2026-01-01" and wire["open"] is True
    s.handle(["e", p._id, "change", {"value": "2026-12-31"}])
    s.handle(["e", p._id, "dismiss", None])
    assert got == [dt.date(2026, 12, 31)] and p.open is False and not s.page.dialogs


def test_tabs_and_radio_know_their_choice():
    s, sent = _session()
    seen = []
    tabs = ui.Tabs([ui.Tab("New", ui.Text("a")), ui.Tab(text="Done", content=ui.Text("b"))],
                   on_change=lambda e: seen.append(e.control.selected_index))
    group = ui.RadioGroup(ui.Column([ui.Radio(value="s", label="Small"), ui.Radio(value="l", label="Large")]),
                          on_change=lambda e: seen.append(e.control.value))
    s.page.views.append(ui.View("/", [tabs, group]))
    s.flush()
    labels = [d[2].get("label") for d in sent[0][1] if d[1] == "tab"]
    assert sorted(labels) == ["Done", "New"]
    s.handle(["e", tabs._id, "change", {"selected_index": 1}])
    s.handle(["e", group._id, "change", {"value": "l"}])
    assert seen == [1, "l"]


def test_page_actions_and_only_safe_links():
    s, sent = _session()
    s.page.open_url("https://example.com")
    s.page.copy("text")
    s.page.haptic()
    calls = [m[2] for m in sent if m[0] == "c"]
    assert calls == ["open_url", "copy", "haptic"]
    for bad in ("javascript:alert(1)", "file:///etc/passwd", "intent://x"):
        with pytest.raises(ValueError):
            s.page.open_url(bad)


def _texts(controls):
    from mobix.test import walk

    def flat(v):
        return (v.text or "") + "".join(flat(x) for x in v.spans or [])
    return [(c.value or "") + "".join(flat(x) for x in c.spans or [])
            for top in controls for c in walk(top) if isinstance(c, ui.Text)]


def test_markdown_blocks():
    out = parse("# Title\n\nSome **bold** and *it* [site](https://a.uz) text\nsame line\n\n- one\n- [x] two\n  - deep\n\n"
                "1. first\n\n> quote\n\n```py\nx = 1\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n---\n![p](img/a.png)")
    assert _texts(out) == ["Title", "Some bold and it site text same line", "•", "one", "two", "•", "deep", "1.", "first",
                           "quote", "x = 1", "a", "b", "1", "2"]
    assert isinstance(out[-2], ui.Divider) and out[-1].src == "img/a.png"
    assert isinstance(ui.Markdown("hi"), ui.Column)


def test_markdown_inline():
    pieces = spans("a_b_c **x *y*** `**raw**` https://a.uz/x. [bad](javascript:alert) 2 * 3 * 4 \\*no\\*")
    text = "".join((p.text or "") + "".join(q.text for q in p.spans or []) for p in pieces)
    assert text == "a_b_c x y **raw** https://a.uz/x. bad 2 * 3 * 4 *no*"
    assert [p.url for p in pieces if p.url] == ["https://a.uz/x"]            # javascript: is not a link
    assert any(p.text == "y" and p.style.italic and p.style.weight == ui.FontWeight.BOLD for p in pieces)


@pytest.mark.parametrize("text", ["", "|", "```", ">", "- ", "**", "[](", "|a|\n|-|", "#", "\\", "* * *", "_" * 200, "[" * 200])
def test_markdown_takes_anything(text):
    parse(text)


def test_date_field_in_a_model_and_a_form(memory_db):
    class Bill(db.Model):
        name = db.CharField(max_length=20)
        due = db.DateField(null=True)

        class Meta:
            db_table = "bill_08"
    db.migrate()
    day = dt.date(2026, 12, 31)
    Bill.objects.create(name="rent", due=day)
    Bill.objects.create(name="none")
    assert Bill.objects.get(name="rent").due == day and Bill.objects.get(name="none").due is None
    assert [b.name for b in Bill.objects.filter(due__gte=dt.date(2026, 12, 1))] == ["rent"]
    form = forms.model_form(Bill)(instance=Bill.objects.get(name="rent"))
    field = form.control("due")
    assert field.value == "31.12.2026" and field.read_only
    shown = []
    field.on_click(SimpleNamespace(page=SimpleNamespace(show_dialog=shown.append)))
    assert shown[0].value == day                                  # the calendar opens on the field's day
    field.value = "01.02.2027"
    assert form.is_valid() and form.save().due == dt.date(2027, 2, 1)
    db.registry.pop("Bill", None)


def test_date_and_time_fields_check():
    class F(forms.Form):
        day = forms.DateField(min_value=dt.date(2026, 1, 1))
        at = forms.TimeField(required=False)
    f = F(initial={"day": dt.date(2025, 1, 1), "at": dt.time(9, 5)})
    assert not f.is_valid() and "01.01.2026" in f.errors["day"]
    f.control("day").value = "2026-05-06"
    assert f.is_valid() and f.cleaned_data == {"day": dt.date(2026, 5, 6), "at": dt.time(9, 5)}


def test_choice_error_reaches_the_dropdown():
    class F(forms.Form):
        size = forms.ChoiceField(["S", "L"])
    f = F()
    assert not f.is_valid() and f.control("size").error_text
