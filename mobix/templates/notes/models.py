"""Your data. Tables are created and updated automatically on start."""

from mobix import admin, db


class Note(db.Model):
    title = db.CharField(max_length=200)
    body = db.TextField()
    done = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["done", "-created"]


admin.register(Note, list_display=["title", "done"], search_fields=["title", "body"], list_filter=["done"])
