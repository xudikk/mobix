"""Your data. Tables are created and updated automatically on start."""

from mobix import admin, db


class Message(db.Model):
    text = db.TextField()
    mine = db.BooleanField(default=True)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]


admin.register(Message, list_display=["text", "mine", "created"], search_fields=["text"])
