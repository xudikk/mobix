"""Your data. Tables are created and updated automatically on start."""

from mobix import db


class Note(db.Model):
    title = db.CharField(max_length=200)
    body = db.TextField()
    done = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["done", "-created"]
