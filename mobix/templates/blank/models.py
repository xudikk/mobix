"""Your data. Tables are created and updated automatically on start.

Example:

    class Item(db.Model):
        name = db.CharField(max_length=100)
        done = db.BooleanField(default=False)

    admin.register(Item, list_display=["name", "done"])
"""

from mobix import admin, db  # noqa: F401
