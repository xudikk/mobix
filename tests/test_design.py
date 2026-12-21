"""The design system: themes, components, motion and the new templates."""

from mobix import _ft as ft
import pytest

from mobix import db, i18n, theme, ui
from mobix.app import MobixApp
from mobix.conf import settings
from mobix.scaffold import create_project

from .conftest import open_project, purge_modules
from .test_app import find, texts
from .test_templates import tap


@pytest.fixture
def configured():
    yield settings
    settings._overrides.clear()
    theme.reset()


@pytest.fixture
def make_project(tmp_path, monkeypatch):
    def make(template, **kw):
        path = create_project("demo", directory=str(tmp_path / template), template=template, **kw)
        open_project(path, monkeypatch)
        i18n.reset()
        return path

    yield make
    purge_modules(tmp_path)
    db.registry.clear()
    db.connection.close()
    settings.reload()
    settings._overrides.clear()
    theme.reset()
    i18n.reset()


@pytest.mark.parametrize("name", theme.THEMES)
@pytest.mark.parametrize("dark", [False, True])
def test_every_theme_builds(configured, name, dark):
    configured.configure(THEME=name, THEME_COLOR="teal")
    th = theme.current()
    assert th.name == name and th.accent == theme.ACCENTS["teal"][0]
    flutter = theme.flet_theme(dark)
    assert isinstance(flutter, ft.Theme) and flutter.use_material3
    assert flutter.page_transitions is not None
    t = th.tokens(dark)
    if name != "material":
        assert t.bg and t.text and flutter.color_scheme.primary == th.accent


def test_colors_settings_and_overrides(configured):
    configured.configure(THEME_COLOR="#0ea5e9")
    assert theme.current().accent == "#0ea5e9" and theme.current().accent2.startswith("#")
    configured.configure(THEME_COLOR="deeppurple")        # old Material names still work
    assert theme.current().accent == theme.ACCENTS["violet"][0]
    configured.configure(THEME="glass", FONT="system", TRANSITION="zoom", NAV_STYLE="material")
    th = theme.current()
    assert (th.font, th.transition, th.nav_style) == (None, "zoom", "material")
    configured.configure(THEME="fancy")
    with pytest.raises(ValueError):
        theme.current()


def test_alpha_and_icons(configured):
    assert theme.alpha("#4F46E5", 0.5) == "#804F46E5"
    assert theme.icon("home") == ft.Icons.HOME_ROUNDED              # clean: rounded icons
    assert theme.icon("home", selected=True) == ft.Icons.HOME_ROUNDED
    configured.configure(THEME="material")
    assert theme.icon("home") == ft.Icons.HOME_OUTLINED
    with pytest.raises(AttributeError):
        theme.icon("no_such_icon_at_all")


def test_components_build(configured, memory_db):
    for name in theme.THEMES:
        configured.configure(THEME=name)
        tree = ft.Column([
            ui.Surface(ui.Text("x"), on_click=lambda e: None, glow=True),
            ui.Section("Popular", "See all", lambda e: None),
            ui.Tag("New"), ui.IconBadge("home"), ui.Avatar("Ali Valiyev", ring=True),
            ui.Cover("smartphone", seed="phones", label="-10%"), ui.Heading("Hi"),
            ui.Button("Go", lambda e: None), ui.Button("Off", disabled=True), ui.SearchField(),
            ui.ChipBar([("a", "A"), ("b", "B")], "a", lambda v: None),
            ui.ListItem("Row", "sub", icon="star", on_click=lambda e: None, trailing="$5"),
            ui.StatCard("Balance", "$10", "+3%", "wallet"), ui.Progress(0.4, "Food"),
            ui.Promo("Sale", "-30%", "Shop", icon="bolt"), ui.Carousel([ui.Text("1"), ui.Text("2")]),
            ui.Grid([ui.Text(str(i)) for i in range(5)]), ui.Empty("Nothing", "inbox", "Empty", "Add"),
            ui.ProfileHeader("Ali", "dev", stats=[("A", 1), ("B", 2)], action="Edit"),
            ui.SettingsGroup([ui.SettingsItem("Wi-Fi", "wifi", switch=True), ui.SettingsItem("Out", danger=True)],
                             "Main"),
            ui.Header("Title", "sub", trailing=[ui.IconAction("bell", badge=3)]), ui.Rating(4.5, 10),
            ui.Segmented(["a", "b"], "a"), ui.Skeleton(), ui.SkeletonList(), ui.SkeletonCard(),
            ui.Donut([("A", 1), ("B", 2)], center="3"), ui.Hero("t", ui.Text("h")),
        ])
        assert len(tree.controls) > 20


def test_charts_draw(configured):
    line = ui.LineChart([3, 8, 5, 12, 9], labels=list("abcde"))
    assert len(line.draw(360, 180)) > 5
    bars = ui.BarChart([4, 9, 2], labels=["a", "b", "c"])
    assert bars._highlight == 1 and len(bars.draw(300, 160)) == 9
    assert ui.Sparkline([1, 2, 3]).draw(100, 40)
    assert ui.LineChart([1]).draw(100, 100) == []      # not enough points: nothing, no crash


def test_stepper_and_segmented(configured):
    seen = []
    s = ui.Stepper(1, seen.append, minimum=1, maximum=3)
    s._step(1)
    s._step(1)
    s._step(1)                                         # stops at the maximum
    s._step(-5)
    assert seen == [2, 3, 1] and s.value == 1
    chosen = []
    seg = ui.Segmented([("x", "X"), ("y", "Y")], "x", chosen.append)
    detectors = find(seg, ft.GestureDetector)
    assert detectors[0].on_tap is None                  # the chosen one does nothing
    detectors[1].on_tap(None)
    assert chosen == ["y"]


def test_appear_plays_on_open_not_on_refresh(make_project, fake_page):
    from mobix import motion

    make_project("blank")
    app = MobixApp(fake_page, dev=True)
    box = ui.Appear(ui.Text("hi"))
    assert box.opacity == 0                              # hidden until the screen is drawn
    motion.flush(fake_page)
    assert box.opacity == 1 and box.offset == ft.Offset(0, 0)
    motion.set_enabled(False)
    try:
        assert ui.Appear(ui.Text("again")).opacity != 0  # a refresh draws it in place
    finally:
        motion.set_enabled(True)
    app.start()
    assert not motion._pending                           # every entrance played


def test_theme_mode_switch_redraws(make_project, fake_page):
    make_project("blank")
    app = MobixApp(fake_page, dev=True)
    app.start()
    app.navigate("settings", replace=True)
    assert theme.mode() == "system"
    tap(fake_page.views[-1], "Dark")
    assert theme.mode() == "dark" and fake_page.theme_mode == ft.ThemeMode.DARK
    assert fake_page.views[-1].appbar.title.value == "Settings"
    tap(fake_page.views[-1], "Glass")                    # try another theme live
    assert theme.current().name == "glass"


def test_new_project_theme_and_fonts(tmp_path):
    path = create_project("look", directory=str(tmp_path / "look"), template="shop", theme="soft", color="rose")
    text = (path / "look" / "settings.py").read_text()
    assert 'THEME = "soft"' in text and 'THEME_COLOR = "rose"' in text
    assert (path / "assets" / "fonts" / "Inter.ttf").exists() and (path / "assets" / "fonts" / "OFL.txt").exists()
    assert (path / "assets" / "fonts" / "Manrope-ExtraBold.ttf").exists()   # soft headings
    with pytest.raises(ValueError):
        create_project("bad", directory=str(tmp_path / "bad"), theme="neon")


def test_finance(make_project, fake_page):
    make_project("finance")
    app = MobixApp(fake_page, dev=True)
    app.start()
    from wallet import models

    assert models.Transaction.objects.count() > 5 and "Total balance" in texts(fake_page.views[-1])
    app.navigate("add")
    view = fake_page.views[-1]
    tap(view, "Income")                                  # switch kind: kept in the URL
    assert "kind=income" in app.stack[-1][0].url
    view = fake_page.views[-1]
    amount, title = find(view, ft.TextField)[:2]
    amount.value, title.value = "120", "Bonus"
    tap(view, "Save")
    t = models.Transaction.objects.get(title="Bonus")
    assert t.amount == 120 and t.category == "Salary"
    app.navigate("stats", replace=True)
    assert "Budgets" in texts(fake_page.views[-1])


def test_news(make_project, fake_page):
    make_project("news")
    app = MobixApp(fake_page, dev=True)
    app.start()
    from news import models

    assert models.Article.objects.count() == 7          # loaded by ui.Deferred (inline on a fake page)
    app.navigate("article", pk=2)
    bookmark = fake_page.views[-1].appbar.actions[0]
    bookmark.on_click(None)
    assert models.Article.objects.get(pk=2).saved
    app.navigate("saved", replace=True)
    assert any("telescope" in t for t in texts(fake_page.views[-1]))
