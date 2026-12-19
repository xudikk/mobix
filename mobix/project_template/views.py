"""Screens. A view takes a request (plus URL params) and returns a Screen.

Change anything here while `mobix runserver` is running and save: the
preview window redraws in place.
"""

from mobix import Screen, ui

from models import Note


def home(request):
    notes = list(Note.objects.all())
    left = sum(1 for n in notes if not n.done)
    field = ui.TextField(hint_text="What needs doing?", expand=True)

    def add(e=None):
        title = (field.value or "").strip()
        if title:
            Note.objects.create(title=title)
            request.refresh()

    field.on_submit = add

    def toggle(note):
        def handler(e):
            note.done = e.control.value
            note.save()
            request.refresh()
        return handler

    def open_note(note):
        return lambda e: request.navigate("note-detail", pk=note.pk)

    rows = [
        ui.ListTile(
            leading=ui.Checkbox(value=note.done, on_change=toggle(note)),
            title=ui.Text(
                note.title,
                style=ui.TextStyle(decoration=ui.TextDecoration.LINE_THROUGH) if note.done else None,
            ),
            trailing=ui.Icon(ui.Icons.CHEVRON_RIGHT),
            on_click=open_note(note),
        )
        for note in notes
    ]

    return Screen(
        title="{{app_name}}",
        actions=[
            ui.IconButton(icon=ui.Icons.INFO_OUTLINE, on_click=lambda e: request.navigate("about")),
            ui.IconButton(
                icon=ui.Icons.ACCOUNT_CIRCLE if request.user.is_authenticated else ui.Icons.LOGIN,
                on_click=lambda e: request.navigate("account"),
            ),
        ],
        body=[
            ui.Row([field, ui.IconButton(icon=ui.Icons.ADD_CIRCLE, on_click=add)]),
            ui.Muted(f"{left} of {len(notes)} left"),
            *(rows or [ui.Empty("No notes yet. Add your first one above.")]),
        ],
    )


def note_detail(request, pk):
    note = Note.objects.get(pk=pk)
    title = ui.TextField(label="Title", value=note.title)
    body = ui.TextField(label="Notes", value=note.body, multiline=True, min_lines=4)

    def save(e):
        note.title = title.value or note.title
        note.body = body.value or ""
        note.save()
        request.toast("Saved")
        request.back(refresh=True)

    def delete(e):
        note.delete()
        request.toast("Deleted")
        request.back(refresh=True)

    return Screen(
        title="Note",
        actions=[ui.IconButton(icon=ui.Icons.DELETE_OUTLINE, on_click=delete)],
        body=[
            title,
            body,
            ui.Muted(f"Created {note.created:%d %b %Y, %H:%M}"),
            ui.FilledButton("Save", icon=ui.Icons.CHECK, on_click=save),
        ],
    )


def about(request):
    return Screen(
        title="About",
        body=[
            ui.Title("{{app_name}}"),
            ui.Text("Built with Mobix: Python screens, Flutter rendering, one-command APK."),
            ui.Muted(f"{Note.objects.count()} notes stored on this device."),
        ],
    )
