"""Data for the {{app}} app. Tables are named {{app}}_<model> automatically."""

from mobix import admin, db


class {{App}}Item(db.Model):
    name = db.CharField(max_length=120)
    created = db.DateTimeField(auto_now_add=True)


admin.register({{App}}Item, list_display=["name", "created"], search_fields=["name"])
