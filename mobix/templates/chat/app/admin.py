"""Models of the chat app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Contact, Message


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ["name", "status", "online", "bot"]
    search_fields = ["name"]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["contact", "text", "mine", "read", "created"]
    search_fields = ["text"]
    list_filter = ["mine", "contact"]
