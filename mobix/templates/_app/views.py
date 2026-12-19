"""Screens of the {{app}} app."""

from mobix import Screen, ui
from mobix.i18n import _

from .models import {{App}}Item


def index(request):
    items = list({{App}}Item.objects.order_by("-created"))
    field = ui.TextField(hint_text=_("Name"), expand=True)

    def add(e=None):
        if (field.value or "").strip():
            {{App}}Item.objects.create(name=field.value.strip())
            request.refresh()

    def remove(item):
        def handler(e):
            item.delete()
            request.refresh()
        return handler

    field.on_submit = add
    rows = [ui.ListItem(i.name, f"{i.created:%d %b, %H:%M}", icon="label",
                        trailing=ui.IconButton(icon=ui.icon("delete_outline"), on_click=remove(i)))
            for i in items]
    return Screen(
        title="{{Title}}",
        body=[
            ui.Row([field, ui.IconButton(icon=ui.icon("add_circle"), on_click=add)]),
            *(ui.Stagger(rows) if rows else [ui.Empty(_("Nothing here yet. Add the first one above."), "inbox")]),
        ],
    )
