"""Models of the notes app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Note


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ["title", "done", "created"]
    search_fields = ["title", "body"]
    list_filter = ["done"]
