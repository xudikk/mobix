"""The messages this phone has seen. Tables are created automatically on start."""

from mobix import db


class Message(db.Model):
    name = db.CharField(max_length=40)
    text = db.TextField()
    mine = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]
