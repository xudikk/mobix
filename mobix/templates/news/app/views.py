"""A news reader: top stories, topics, an article page with a flying cover, and bookmarks.

The feed is loaded with ui.Deferred: a shimmering skeleton shows while
load_feed() runs off the UI thread. Point it at your API (mobix.http) and keep the layout.
"""

import datetime as dt
import time

from mobix import Screen, Tab, ui
from mobix.i18n import _

from .models import TOPICS, Article, seed

TABS = [
    Tab("Home", "/", "newspaper"),
    Tab("Saved", "/saved", "bookmark"),
    Tab("Settings", "/settings", "settings"),
]


def ago(when):
    minutes = int((dt.datetime.now() - when).total_seconds() // 60)
    if minutes < 60:
        return _("{n} min ago", n=max(1, minutes))
    if minutes < 60 * 24:
        return _("{n} h ago", n=minutes // 60)
    return f"{when:%d %b}"


def cover(a, height, radius=None, hero=True, corner=False):
    icon, colors = TOPICS.get(a.topic, TOPICS["Tech"])
    pic = ui.Cover(icon, colors=list(colors), height=height, radius=radius, image=a.image or None, icon_corner=corner)
    return ui.Hero(f"article-{a.pk}", pic) if hero else pic


def story_card(request, a):
    """A big card for the carousel: cover with the title over it."""
    icon, colors = TOPICS.get(a.topic, TOPICS["Tech"])
    shade = ui.Container(gradient=ui.LinearGradient(colors=["#00000000", "#CC000000"], begin=ui.Alignment.TOP_CENTER,
                                                    end=ui.Alignment.BOTTOM_CENTER), left=0, right=0, top=0, bottom=0)
    text = ui.Container(ui.Column([
        ui.Tag(_(a.topic), "#FFFFFF"),
        ui.Text(a.title, size=19, weight=ui.FontWeight.W_800, color="#FFFFFF", max_lines=2),
        ui.Text(f"{a.author} · {ago(a.published)}", size=12, color="#D9FFFFFF"),
    ], spacing=6), left=16, right=16, bottom=16)
    return ui.Pressable(ui.Container(ui.Stack([cover(a, 210, hero=False, corner=True), shade, text]), border_radius=22,
                                     clip_behavior=ui.ClipBehavior.ANTI_ALIAS),
                        lambda e: request.navigate("article", pk=a.pk))


def article_row(request, a):
    def toggle(e):
        a.saved = not a.saved
        a.save()
        request.toast(_("Saved") if a.saved else _("Removed from saved"))
        request.refresh()

    icon, colors = TOPICS.get(a.topic, TOPICS["Tech"])
    return ui.Surface(ui.Row([
        ui.Container(cover(a, 92, radius=16), width=92),
        ui.Column([
            ui.Text(_(a.topic).upper(), size=11, weight=ui.FontWeight.W_800, color=colors[0]),
            ui.Text(a.title, size=15, weight=ui.FontWeight.W_700, max_lines=2, overflow=ui.TextOverflow.ELLIPSIS),
            ui.Row([ui.Text(f"{ago(a.published)} · " + _("{n} min read", n=a.minutes), size=12,
                            color=ui.Colors.OUTLINE, expand=True),
                    ui.Pressable(ui.Icon(ui.icon("bookmark", selected=a.saved) if a.saved else ui.icon("bookmark_border"),
                                         size=21, color=colors[0] if a.saved else ui.Colors.OUTLINE), toggle,
                                 scale=0.8)]),
        ], spacing=4, expand=True),
    ], spacing=14, vertical_alignment=ui.CrossAxisAlignment.START), padding=10,
        on_click=lambda e: request.navigate("article", pk=a.pk))


def load_feed():
    """Runs off the UI thread. Replace with: http.Client().get("https://.../news").json()"""
    time.sleep(0.5)
    seed()
    return list(Article.objects.all())


def home(request):
    topic = request.query.get("topic", "")

    def build(articles):
        top = [a for a in articles if a.featured] or articles[:3]
        rest = [a for a in articles if not topic or a.topic == topic]
        items = []
        if not topic:
            items += [ui.Carousel([story_card(request, a) for a in top], height=210, auto_play=6)]
        items += [ui.Section(_("Latest") if not topic else _(topic))]
        items += [article_row(request, a) for a in rest] or [ui.Empty(_("No news in this topic yet."), "newspaper")]
        return ui.Column(ui.Stagger(items, step=0.05), spacing=12)

    today = dt.date.today()
    chips = ui.ChipBar([("", _("For you"))] + [(t, _(t)) for t in TOPICS], topic,
                       lambda v: request.navigate("home", replace=True, **({"topic": v} if v else {})))
    return Screen(appbar=False, tabs=TABS, body=[
        ui.Header(_("Today"), f"{today:%A, %d %B}", trailing=[ui.IconAction("search"),
                                                             ui.IconAction("notifications", badge=3)]),
        chips,
        ui.Deferred(request, load_feed, build, placeholder=ui.Column([ui.SkeletonCard(200), ui.SkeletonList(3)],
                                                                     spacing=20)),
    ])


def article(request, pk):
    a = Article.objects.get(pk=pk)
    icon, colors = TOPICS.get(a.topic, TOPICS["Tech"])

    def toggle(e):
        a.saved = not a.saved
        a.save()
        request.toast(_("Saved") if a.saved else _("Removed from saved"))
        request.refresh()

    paragraphs = [ui.Text(p, size=16, style=ui.TextStyle(height=1.55)) for p in a.body.split("\n\n")]
    return Screen(title="", actions=[
        ui.IconButton(icon=ui.icon("bookmark", selected=True) if a.saved else ui.icon("bookmark_border"),
                      on_click=toggle),
        ui.IconButton(icon=ui.icon("share"), on_click=lambda e: request.toast(_("Link copied"))),
    ], body=[
        cover(a, 240),
        *ui.Stagger([
            ui.Row([ui.Tag(_(a.topic), colors[0], icon)]),
            ui.Heading(a.title, size=26),
            ui.Row([ui.Avatar(a.author, size=40),
                    ui.Column([ui.Text(a.author, size=14, weight=ui.FontWeight.W_700),
                               ui.Text(f"{ago(a.published)} · " + _("{n} min read", n=a.minutes), size=12.5,
                                       color=ui.Colors.OUTLINE)], spacing=0)], spacing=10),
            ui.Text(a.summary, size=17, weight=ui.FontWeight.W_600),
            *paragraphs,
        ], step=0.05, start=0.1),
    ])


def saved(request):
    items = list(Article.objects.filter(saved=True))
    body = ui.Stagger([article_row(request, a) for a in items]) if items else [ui.Appear(ui.Empty(
        _("Tap the bookmark on any story to read it later."), "bookmark_border", title=_("Nothing saved yet"),
        action=_("Browse news"), on_action=lambda e: request.navigate("home", replace=True)))]
    return Screen(title=_("Saved"), subtitle=_("{n} stories", n=len(items)) if items else "", tabs=TABS, body=body)


def news_settings(request):
    return Screen(title=_("Settings"), tabs=TABS, body=ui.Stagger([
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                          ui.Container(ui.LanguageSwitch(request), padding=ui.Padding.only(left=10, right=10,
                                                                                           bottom=10))],
                         _("Appearance")),
        ui.SettingsGroup([ui.SettingsItem(_(t), TOPICS[t][0], color=TOPICS[t][1][0], switch=True) for t in TOPICS],
                         _("Topics")),
        ui.SettingsGroup([ui.SettingsItem(_("Breaking news alerts"), "notifications_active", switch=False)]),
    ]))
