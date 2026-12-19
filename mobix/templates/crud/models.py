"""Your data. Tables are created and updated automatically on start."""

from mobix import admin, db


class Contact(db.Model):
    name = db.CharField(max_length=120, db_index=True)
    phone = db.CharField(max_length=40, blank=True)
    email = db.CharField(max_length=254, blank=True)
    company = db.CharField(max_length=120, blank=True)
    favorite = db.BooleanField(default=False)
    notes = db.TextField()
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-favorite", "name"]


admin.register(Contact, list_display=["name", "phone", "company"], search_fields=["name", "phone", "email"])
