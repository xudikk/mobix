"""Your data. Tables are created and updated automatically on start.

Example:

    class Item(db.Model):
        name = db.CharField(max_length=100)
        done = db.BooleanField(default=False)

Register it in admin.py to manage it in the admin website.
"""

from mobix import db  # noqa: F401
