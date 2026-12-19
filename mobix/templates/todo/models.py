"""Your data. Tables are created and updated automatically on start."""

from mobix import admin, db

PRIORITIES = [(1, "Low"), (2, "Normal"), (3, "High")]


class Task(db.Model):
    title = db.CharField(max_length=200)
    done = db.BooleanField(default=False)
    priority = db.IntegerField(default=2, db_index=True)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["done", "-priority", "-created"]


admin.register(Task, list_display=["title", "priority", "done"], search_fields=["title"])
