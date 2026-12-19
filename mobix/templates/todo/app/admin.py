"""Models of the tasks app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ["title", "priority", "done"]
    search_fields = ["title"]
    list_filter = ["done"]
