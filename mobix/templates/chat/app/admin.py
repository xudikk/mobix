"""Models of the chat app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["text", "mine", "created"]
    search_fields = ["text"]
    list_filter = ["mine"]
