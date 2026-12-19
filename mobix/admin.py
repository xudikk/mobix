"""The admin, Django style: register models in each app's ``admin.py``.

    # notes/admin.py
    from mobix import admin
    from .models import Note

    @admin.register(Note)
    class NoteAdmin(admin.ModelAdmin):
        list_display = ["title", "done", "created"]
        search_fields = ["title", "body"]
        list_filter = ["done"]

    admin.site.register(Tag)                  # default options

``mobix runserver`` starts the admin website next to the preview, at
http://127.0.0.1:8000/admin/ (``mobix admin`` runs only the admin). Sign in
with an account made by ``mobix createsuperuser``. Like Django, Mobix imports
``<app>.admin`` for every app in INSTALLED_APPS. The admin is not part of the
phone app: nothing of it goes into the APK.
"""

from __future__ import annotations

import importlib
from typing import Any

from . import db


class ModelAdmin:
    """Options for one model in the admin. Subclass it and set class attributes."""

    list_display: list[str] | tuple[str, ...] = ()
    search_fields: list[str] | tuple[str, ...] = ()
    list_filter: list[str] | tuple[str, ...] = ()         # boolean or foreign key fields
    fields: list[str] | tuple[str, ...] | str | None = None  # None or "__all__" = every field
    exclude: list[str] | tuple[str, ...] = ()
    readonly_fields: list[str] | tuple[str, ...] = ()
    ordering: list[str] | tuple[str, ...] = ()
    list_per_page: int = 50
    icon: str | None = None          # sidebar icon: users, box, cart, receipt, note, tag, chat, check, contacts, folder, star

    def __init__(self, model: type[db.Model], **options: Any) -> None:
        self.model = model
        for key, value in options.items():
            if not hasattr(ModelAdmin, key):
                raise TypeError(f"Unknown ModelAdmin option '{key}'")
            setattr(self, key, value)
        if self.fields is None:
            self.fields = "__all__"
        for name in ("list_display", "search_fields", "list_filter", "exclude", "readonly_fields", "ordering"):
            setattr(self, name, list(getattr(self, name)))

    @property
    def slug(self) -> str:
        return self.model._meta.table

    @property
    def title(self) -> str:
        return str(self.model._meta.verbose_name)

    @property
    def app_label(self) -> str:
        module = self.model.__module__
        if module.startswith("mobix."):
            return "mobix.auth" if module == "mobix.auth" else module
        return module.rsplit(".", 1)[0] if module.endswith(".models") else module

    def __repr__(self) -> str:
        return f"<{type(self).__name__} for {self.model.__name__}>"


class AlreadyRegistered(Exception):
    pass


class NotRegistered(Exception):
    pass


class AdminSite(dict):
    """Registered models, by table name. ``admin.site`` is the one the admin website shows."""

    site_header = ""

    def register(self, model_or_iterable: Any, admin_class: type[ModelAdmin] | None = None,
                 **options: Any) -> None:
        models = model_or_iterable if isinstance(model_or_iterable, (list, tuple)) else [model_or_iterable]
        for model in models:
            if not (isinstance(model, type) and issubclass(model, db.Model)):
                raise TypeError(f"{model!r} is not a model")
            self[model._meta.table] = (admin_class or ModelAdmin)(model, **options)

    def unregister(self, model_or_iterable: Any) -> None:
        models = model_or_iterable if isinstance(model_or_iterable, (list, tuple)) else [model_or_iterable]
        for model in models:
            if model._meta.table not in self:
                raise NotRegistered(f"{model.__name__} is not registered")
            del self[model._meta.table]

    def is_registered(self, model: type[db.Model]) -> bool:
        return model._meta.table in self

    def get_model_admin(self, model: type[db.Model]) -> ModelAdmin:
        try:
            return self[model._meta.table]
        except KeyError:
            raise NotRegistered(f"{model.__name__} is not registered") from None


site = AdminSite()


class _Registration:
    """What ``admin.register(...)`` returns.

    Django style, as a class decorator: ``@admin.register(Note)``. The model is
    registered with default options straight away, so ``admin.register(Note)``
    alone works too; the decorator then swaps in your ModelAdmin class.
    """

    def __init__(self, models: tuple[type[db.Model], ...], admin_site: AdminSite) -> None:
        self.models = models
        self.site = admin_site
        self.admin: ModelAdmin | None = admin_site.get(models[0]._meta.table) if len(models) == 1 else None

    def __call__(self, admin_class: type[ModelAdmin]) -> type[ModelAdmin]:
        if not (isinstance(admin_class, type) and issubclass(admin_class, ModelAdmin)):
            raise TypeError("@admin.register(...) decorates a ModelAdmin subclass")
        self.site.register(list(self.models), admin_class)
        return admin_class

    def __getattr__(self, name: str) -> Any:  # older code used the return value as the ModelAdmin
        if self.admin is None:
            raise AttributeError(name)
        return getattr(self.admin, name)


def register(*models: type[db.Model], site: AdminSite | None = None, **options: Any) -> Any:
    """``@admin.register(Model)`` on a ModelAdmin subclass, or ``admin.register(Model, list_display=[...])``."""
    target = site if site is not None else globals()["site"]
    if not models:
        raise TypeError("admin.register() needs at least one model")
    target.register(list(models), **options)
    return _Registration(models, target)


def unregister(model: type[db.Model]) -> None:
    site.pop(model._meta.table, None)


def autodiscover() -> None:
    """Import ``<app>.admin`` for every project app in INSTALLED_APPS (like Django)."""
    from .conf import settings

    for name in settings.INSTALLED_APPS:
        if name.startswith("mobix."):
            continue
        try:
            importlib.import_module(f"{name}.admin")
        except ModuleNotFoundError as exc:
            if exc.name != f"{name}.admin":
                raise


def ready() -> None:
    from .auth import User

    if User._meta.table not in site:
        site.register(User, list_display=["username", "email", "is_staff", "is_active"],
                      search_fields=["username", "email"], list_filter=["is_staff", "is_active"],
                      exclude=["password", "last_login"], readonly_fields=["date_joined"])


# The admin used to be screens inside the app. It is a website now; these stay
# empty so `*admin.urls` in an older urls.py keeps working.
urls: list[Any] = []
urlpatterns = urls
