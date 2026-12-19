"""A chat screen. Replies come from a server (settings.CHAT_API_URL) or a demo bot.

Shows request.background(): the reply is fetched off the UI thread, so typing
and scrolling stay smooth while it waits.
"""

import time

from mobix import Screen, http, settings, ui
from mobix.i18n import _

from .models import Message


def get_reply(text):
    """Runs in the background. Replace with your own logic or API."""
    url = getattr(settings, "CHAT_API_URL", "")
    if url:
        return http.Client(timeout=20).post(url, json={"message": text}).raise_for_status().json()["reply"]
    time.sleep(0.6)  # the demo bot "thinks"
    low = text.lower()
    if any(w in low for w in ("hello", "hi", "salom", "привет")):
        return _("Hello! How can I help?")
    if "?" in text:
        return _("Good question. Set CHAT_API_URL in settings.py to answer with a real server.")
    return _("You said: {text}", text=text)


def bubble(m):
    # A Column lets long messages wrap; the margin keeps bubbles off the far edge.
    return ui.Column(
        [ui.Container(
            content=ui.Text(m.text, color=ui.Colors.ON_PRIMARY if m.mine else None, selectable=True),
            bgcolor=ui.Colors.PRIMARY if m.mine else ui.Colors.SURFACE_CONTAINER_HIGHEST,
            padding=ui.Padding.symmetric(horizontal=14, vertical=10),
            border_radius=ui.BorderRadius.only(top_left=20, top_right=20,
                                               bottom_left=20 if m.mine else 6,
                                               bottom_right=6 if m.mine else 20),
            margin=ui.Margin.only(left=56) if m.mine else ui.Margin.only(right=56),
        )],
        horizontal_alignment=ui.CrossAxisAlignment.END if m.mine else ui.CrossAxisAlignment.START,
    )


def chat(request):
    messages = list(Message.objects.all())
    field = ui.TextField(hint_text=_("Message"), expand=True, autofocus=True, shift_enter=True)

    def got_reply(text):
        Message.objects.create(text=text, mine=False)
        request.refresh()

    def failed(exc):
        Message.objects.create(text=_("Couldn't reach the server: {error}", error=exc), mine=False)
        request.refresh()

    def send(e=None):
        text = (field.value or "").strip()
        if not text:
            return
        Message.objects.create(text=text, mine=True)
        request.refresh()
        request.background(lambda: get_reply(text), then=got_reply, error=failed)

    field.on_submit = send

    def clear(e):
        Message.objects.all().delete()
        request.refresh()

    history = ui.ListView([bubble(m) for m in messages], expand=True, spacing=8, auto_scroll=True)
    return Screen(
        title=_("Chat"),
        scroll=False,
        actions=[ui.IconButton(icon=ui.Icons.DELETE_SWEEP_OUTLINED, tooltip=_("Clear chat"), on_click=clear)],
        body=[
            history if messages else ui.Container(ui.Empty(_("Say hello!"), ui.Icons.CHAT_BUBBLE_OUTLINE), expand=True),
            ui.Row([field, ui.IconButton(icon=ui.Icons.SEND, on_click=send)]),
        ],
    )
