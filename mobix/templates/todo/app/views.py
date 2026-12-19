"""A to-do list with priorities and All / Active / Done tabs."""

from mobix import Screen, Tab, db, ui
from mobix.i18n import _

from .models import PRIORITIES, Task

TABS = [
    Tab("All", "/", ui.Icons.LIST),
    Tab("Active", "/active", ui.Icons.RADIO_BUTTON_UNCHECKED),
    Tab("Done", "/done", ui.Icons.CHECK_CIRCLE_OUTLINE),
]
COLORS = {1: ui.Colors.GREEN, 2: ui.Colors.BLUE, 3: ui.Colors.RED}


def task_list(request, tasks, title):
    field = ui.TextField(hint_text=_("New task"), expand=True)
    priority = ui.Dropdown(
        value="2", width=150,
        options=[ui.DropdownOption(key=str(k), text=_(label)) for k, label in PRIORITIES],
    )

    def add(e=None):
        if (field.value or "").strip():
            Task.objects.create(title=field.value.strip(), priority=int(priority.value or 2))
            request.refresh()

    field.on_submit = add

    def toggle(task):
        def handler(e):
            task.done = e.control.value
            task.save()
            request.refresh()
        return handler

    def remove(task):
        def handler(e):
            task.delete()
            request.refresh()
        return handler

    def clear_done(e):
        with db.atomic():
            Task.objects.filter(done=True).delete()
        request.toast(_("Done tasks cleared"))
        request.refresh()

    rows = [
        ui.ListTile(
            leading=ui.Checkbox(value=t.done, on_change=toggle(t)),
            title=ui.Text(t.title, style=ui.TextStyle(
                decoration=ui.TextDecoration.LINE_THROUGH) if t.done else None),
            subtitle=ui.Text(_(dict(PRIORITIES)[t.priority]), color=COLORS[t.priority], size=12),
            trailing=ui.IconButton(icon=ui.Icons.DELETE_OUTLINE, on_click=remove(t)),
        )
        for t in tasks
    ]
    return Screen(
        title=title,
        tabs=TABS,
        actions=[ui.IconButton(icon=ui.Icons.CLEANING_SERVICES_OUTLINED, tooltip=_("Clear done"),
                               on_click=clear_done)],
        body=[
            ui.Row([field, priority, ui.IconButton(icon=ui.Icons.ADD_CIRCLE, on_click=add)]),
            *(rows or [ui.Empty(_("Nothing here."))]),
        ],
    )


def all_tasks(request):
    return task_list(request, Task.objects.all(), _("All tasks"))


def active_tasks(request):
    return task_list(request, Task.objects.filter(done=False), _("Active"))


def done_tasks(request):
    return task_list(request, Task.objects.filter(done=True), _("Done"))
