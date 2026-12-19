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

    field.on_submit = add
    return Screen(
        title="{{Title}}",
        body=[
            ui.Row([field, ui.IconButton(icon=ui.Icons.ADD_CIRCLE, on_click=add)]),
            *[ui.ListTile(title=ui.Text(i.name)) for i in items],
        ],
    )
