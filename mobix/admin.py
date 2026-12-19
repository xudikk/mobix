"""Register models for the Mobix admin, a website you open in the browser.

    # settings.py
    INSTALLED_APPS = ["mobix.auth", "mobix.admin"]

    # models.py (or anywhere)
    from mobix import admin
    admin.register(Note, list_display=["title", "done"], search_fields=["title"])

Then ``mobix runserver`` (or ``mobix admin``) prints the address, for example
http://127.0.0.1:8001/admin/. Only staff accounts can sign in (create one with
``mobix createsuperuser``). The admin is not part of your app: nothing of it
goes into the APK, and the phone app has no admin screens. If your app needs
its own management screens, build them as normal Mobix screens.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import db


@dataclass
class ModelAdmin:
    model: type[db.Model]
    list_display: list[str] = field(default_factory=list)
    search_fields: list[str] = field(default_factory=list)
    list_filter: list[str] = field(default_factory=list)     # boolean or foreign key fields
    fields: list[str] | str = "__all__"
    exclude: list[str] = field(default_factory=list)
    readonly_fields: list[str] = field(default_factory=list)
    ordering: list[str] = field(default_factory=list)
    list_per_page: int = 50

    @property
    def slug(self) -> str:
        return self.model._meta.table

    @property
    def title(self) -> str:
        return str(self.model._meta.verbose_name)


site: dict[str, ModelAdmin] = {}


def register(model: type[db.Model], **options: Any) -> ModelAdmin:
    ma = ModelAdmin(model, **options)
    site[ma.slug] = ma
    return ma


def unregister(model: type[db.Model]) -> None:
    site.pop(model._meta.table, None)


def ready() -> None:
    from .auth import User

    if User._meta.table not in site:
        register(User, list_display=["username", "email", "is_staff", "is_active"],
                 search_fields=["username", "email"], list_filter=["is_staff", "is_active"],
                 exclude=["password", "last_login"], readonly_fields=["date_joined"])


# The admin used to be screens inside the app. It is a website now; these stay
# empty so `*admin.urls` in an older urls.py keeps working.
urls: list[Any] = []
urlpatterns = urls
