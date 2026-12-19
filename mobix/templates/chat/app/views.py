"""A messenger: a list of chats, chat bubbles, typing dots and replies.

The "Mobix Bot" chat answers through get_reply(): a server (settings.CHAT_API_URL)
or the built-in demo bot. The reply is fetched with request.background(), off the
UI thread, so typing and scrolling stay smooth while it waits.
"""

import time

from mobix import Screen, Tab, http, settings, ui
from mobix.i18n import _

from .models import Contact, Message, seed

TABS = [
    Tab("Chats", "/", "chat_bubble"),
    Tab("Settings", "/settings", "settings"),
]


def get_reply(text):
    """Runs in the background. Replace with your own logic or API."""
    url = getattr(settings, "CHAT_API_URL", "")
    if url:
        return http.Client(timeout=20).post(url, json={"message": text}).raise_for_status().json()["reply"]
    time.sleep(0.8)  # the demo bot "thinks"
    low = text.lower()
    if any(w in low for w in ("hello", "hi", "salom", "привет")):
        return _("Hello! How can I help?")
    if "?" in text:
        return _("Good question. Set CHAT_API_URL in settings.py to answer with a real server.")
    return _("You said: {text}", text=text)


def when(dt):
    return f"{dt:%H:%M}"


def chats(request):
    seed()
    query = request.query.get("q", "").lower()
    contacts = [c for c in Contact.objects.all() if query in c.name.lower()]
    online = [c for c in Contact.objects.filter(online=True)]

    def story(c):
        first = c.name.split()[0]
        return ui.Pressable(ui.Column([
            ui.Stack([ui.Avatar(c.name, size=58, ring=True),
                      ui.Container(width=14, height=14, border_radius=7, bgcolor="#22C55E", right=4, bottom=4,
                                   border=ui.Border.all(2.5, ui.Colors.SURFACE))], width=66, height=66),
            ui.Text(first, size=12, weight=ui.FontWeight.W_600, max_lines=1),
        ], spacing=6, horizontal_alignment=ui.CrossAxisAlignment.CENTER),
            lambda e, pk=c.pk: request.navigate("chat", pk=pk))

    def row(c):
        msgs = list(Message.objects.filter(contact=c))
        last = msgs[-1] if msgs else None
        unread = sum(1 for m in msgs if not m.mine and not m.read)
        right = [ui.Text(when(last.created) if last else "", size=12, color=ui.Colors.OUTLINE)]
        if unread:
            right.append(ui.Container(ui.Text(str(unread), size=11.5, weight=ui.FontWeight.W_800, color="#FFFFFF"),
                                      gradient=ui.gradient(), border_radius=10, alignment=ui.Alignment.CENTER,
                                      padding=ui.Padding.symmetric(horizontal=7, vertical=2)))
        preview = (("✓ " if last.mine else "") + last.text) if last else _("No messages yet")
        return ui.ListItem(c.name, preview, leading=ui.Avatar(c.name, size=50),
                           trailing=ui.Column(right, spacing=6, horizontal_alignment=ui.CrossAxisAlignment.END,
                                              tight=True),
                           on_click=lambda e, pk=c.pk: request.navigate("chat", pk=pk), card=False)

    def search(e):
        request.navigate("chats", replace=True, **({"q": e.control.value} if e.control.value else {}))

    body = [
        ui.Header(_("Messages"), _("{n} online", n=len(online)), trailing=[ui.IconAction("edit_square")]),
        ui.SearchField(_("Search chats"), on_submit=search, value=request.query.get("q", "")),
        ui.HorizontalList([story(c) for c in online], spacing=14),
        ui.Surface(ui.Column([row(c) for c in contacts], spacing=0), padding=ui.Padding.symmetric(horizontal=10,
                                                                                                vertical=4))
        if contacts else ui.Empty(_("No chats match your search."), "forum", title=_("Nothing found")),
    ]
    return Screen(appbar=False, tabs=TABS, body=ui.Stagger(body, step=0.05))


def bubble(m):
    mine = m.mine
    return ui.Row([ui.Container(
        content=ui.Column([
            ui.Text(m.text, color="#FFFFFF" if mine else None, selectable=True, size=15),
            ui.Text(when(m.created) + ("  ✓✓" if mine and m.read else "  ✓" if mine else ""), size=10.5,
                    color="#CCFFFFFF" if mine else ui.Colors.OUTLINE),
        ], spacing=3, tight=True, horizontal_alignment=ui.CrossAxisAlignment.END),
        gradient=ui.gradient() if mine else None,
        bgcolor=None if mine else ui.Colors.SURFACE,
        padding=ui.Padding.only(left=14, right=12, top=10, bottom=7),
        border_radius=ui.BorderRadius.only(top_left=20, top_right=20, bottom_left=20 if mine else 6,
                                           bottom_right=6 if mine else 20),
        shadow=ui.BoxShadow(blur_radius=10, spread_radius=-4, offset=ui.Offset(0, 3), color="#1A000000"),
    )], alignment=ui.MainAxisAlignment.END if mine else ui.MainAxisAlignment.START,
        wrap=True, run_spacing=0)


def typing_dots():
    """Three dots that rise one after another while the other side is "typing"."""
    dots = [ui.Container(width=8, height=8, border_radius=4, bgcolor=ui.Colors.OUTLINE) for _ in range(3)]
    for i, d in enumerate(dots):
        dots[i] = ui.Appear(d, delay=0.15 * i, direction="down", duration=420)
    return ui.Row([ui.Container(ui.Row(dots, spacing=5, tight=True), bgcolor=ui.Colors.SURFACE,
                                padding=ui.Padding.symmetric(horizontal=16, vertical=14),
                                border_radius=ui.BorderRadius.only(top_left=20, top_right=20, bottom_right=20,
                                                                   bottom_left=6))])


def chat(request, pk):
    contact = Contact.objects.get(pk=pk)
    msgs = list(Message.objects.filter(contact=contact))
    for m in msgs:
        if not m.mine and not m.read:
            m.read = True
            m.save()
    waiting = request.query.get("typing") == "1"
    field = ui.TextField(hint_text=_("Message"), expand=True, autofocus=True, shift_enter=True,
                         border_radius=24, filled=True, border_color=ui.Colors.TRANSPARENT,
                         content_padding=ui.Padding.symmetric(horizontal=18, vertical=12))

    def redraw(typing=False):
        request.refresh(typing="1" if typing else None)

    def got_reply(text):
        Message.objects.create(contact=contact, text=text, mine=False, read=True)
        redraw()

    def failed(exc):
        Message.objects.create(contact=contact, text=_("Couldn't reach the server: {error}", error=exc), mine=False)
        redraw()

    def send(e=None):
        text = (field.value or "").strip()
        if not text:
            return
        Message.objects.create(contact=contact, text=text, mine=True, read=contact.bot)
        if contact.bot:
            redraw(typing=True)
            request.background(lambda: get_reply(text), then=got_reply, error=failed)
        else:
            redraw()

    field.on_submit = send
    items = [bubble(m) for m in msgs] + ([typing_dots()] if waiting else [])
    history = ui.ListView(items, expand=True, spacing=8, auto_scroll=True,
                          padding=ui.Padding.symmetric(vertical=8)) if items else \
        ui.Container(ui.Empty(_("Say hello!"), "waving_hand", title=contact.name), expand=True)
    send_btn = ui.Pressable(ui.Container(ui.Icon(ui.icon("send"), color="#FFFFFF", size=20), width=46, height=46,
                                         border_radius=23, gradient=ui.gradient(), alignment=ui.Alignment.CENTER),
                            send, scale=0.88)
    status = _("typing…") if waiting else (_("online") if contact.online else contact.status)
    return Screen(
        title=contact.name, subtitle=status, scroll=False, padding=12,
        actions=[ui.IconButton(icon=ui.icon("call")), ui.IconButton(icon=ui.icon("more_vert"))],
        body=[history, ui.Row([field, send_btn], spacing=8)],
    )


def chat_settings(request):
    def clear(e):
        Message.objects.all().delete()
        request.toast(_("All chats cleared"))
        request.refresh()

    return Screen(title=_("Settings"), tabs=TABS, body=ui.Stagger([
        ui.ProfileHeader(_("You"), _("Hey there! I'm using {app}.", app=settings.APP_NAME)),
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                          ui.Container(ui.LanguageSwitch(request), padding=ui.Padding.only(left=10, right=10,
                                                                                           bottom=10))],
                         _("Appearance")),
        ui.SettingsGroup([
            ui.SettingsItem(_("Notifications"), "notifications", switch=True),
            ui.SettingsItem(_("Read receipts"), "done_all", switch=True),
            ui.SettingsItem(_("Clear all chats"), "delete_sweep", on_click=clear, danger=True),
        ], _("Chats")),
    ]))
