"""A live chat room: every phone that opens the app sees every message at once.

The connection is one line (``realtime.WebSocket``) at module level, so it is made once for
the whole app and kept open; it reconnects by itself after a lost network. ``room.listen``
in a view hands each message to this screen on the UI thread and redraws it.

Try it: ``mobix realtime`` in one terminal (a relay server), ``mobix runserver`` in another,
then ``runserver --phone`` or an APK on your phone with REALTIME_URL set to your computer's IP.
"""

import uuid

from mobix import Screen, Tab, realtime, settings, storage, ui
from mobix.i18n import _

from .models import Message

TABS = [
    Tab("Room", "/", "forum"),
    Tab("Settings", "/settings", "settings"),
]

room = realtime.WebSocket(settings.REALTIME_URL)


def me():
    """This phone's id and name, made once and kept (storage survives restarts)."""
    if not storage.get("me"):
        storage.set("me", {"id": uuid.uuid4().hex, "name": _("Guest {n}", n=uuid.uuid4().hex[:4])})
    return storage.get("me")


def received(msg):
    """Runs for every message from the server, on the UI thread; the screen redraws after it."""
    if not isinstance(msg, dict) or not msg.get("text"):
        return False      # not a chat message: no redraw
    Message.objects.create(name=str(msg.get("name", "?"))[:40], text=str(msg["text"])[:2000],
                           mine=msg.get("from") == me()["id"])


def status():
    """The connection's state as a label and a colour (translated when drawn)."""
    return {
        realtime.OPEN: (_("Live"), "#22C55E"),
        realtime.CONNECTING: (_("Connecting…"), "#F59E0B"),
        realtime.CLOSED: (_("Offline, retrying"), "#EF4444"),
    }[room.status]


def chat_room(request):
    room.listen(request, received)
    user = me()
    field = ui.TextField(hint_text=_("Message"), expand=True, autofocus=True, border_radius=24, filled=True,
                         border_color=ui.Colors.TRANSPARENT,
                         content_padding=ui.Padding.symmetric(horizontal=18, vertical=12))

    def send(e=None):
        text = (field.value or "").strip()
        if text:
            room.send({"from": user["id"], "name": user["name"], "text": text})   # comes back from the server
            request.refresh()    # an empty field; the message shows when the server sends it back

    field.on_submit = send

    def bubble(m):
        return ui.Row([ui.Container(ui.Column([
            ui.Text(m.name, size=11, weight=ui.FontWeight.W_700, color="#CCFFFFFF" if m.mine else ui.Colors.PRIMARY),
            ui.Text(m.text, size=15, color="#FFFFFF" if m.mine else None, selectable=True),
        ], spacing=2, tight=True), gradient=ui.gradient() if m.mine else None,
            bgcolor=None if m.mine else ui.Colors.SURFACE, border_radius=18,
            padding=ui.Padding.symmetric(horizontal=14, vertical=9))],
            alignment=ui.MainAxisAlignment.END if m.mine else ui.MainAxisAlignment.START, wrap=True)

    msgs = list(Message.objects.all())[-200:]
    label, color = status()
    history = ui.ListView([bubble(m) for m in msgs], expand=True, spacing=8, auto_scroll=True) if msgs else \
        ui.Container(ui.Empty(_("Say hello! Everyone in the room sees it."), "waving_hand", title=_("Room")),
                     expand=True)
    pill = ui.Container(ui.Row([ui.Container(width=8, height=8, border_radius=4, bgcolor=color),
                                ui.Text(label, size=12, weight=ui.FontWeight.W_600)], spacing=6, tight=True),
                        padding=ui.Padding.symmetric(horizontal=10, vertical=5), border_radius=20,
                        bgcolor=ui.Colors.SURFACE)
    send_btn = ui.IconButton(icon=ui.icon("send"), on_click=send)
    return Screen(title=_("Live chat"), subtitle=user["name"], tabs=TABS, scroll=False, padding=12,
                  actions=[pill], body=[history, ui.Row([field, send_btn], spacing=8)])


def app_settings(request):
    room.listen(request)      # the status below redraws when the connection opens or drops

    def clear(e):
        Message.objects.all().delete()
        request.toast(_("History cleared on this phone"))
        request.refresh()

    label, _color = status()
    return Screen(title=_("Settings"), tabs=TABS, body=ui.Stagger([
        ui.SettingsGroup([
            ui.SettingsItem(_("Server"), "dns", value=settings.REALTIME_URL),
            ui.SettingsItem(_("Connection"), "wifi", value=label),
            ui.SettingsItem(_("Your name"), "person", value=me()["name"]),
        ], _("Live chat")),
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10)], _("Appearance")),
        ui.SettingsGroup([ui.SettingsItem(_("Clear history"), "delete_sweep", on_click=clear, danger=True)]),
    ]))
