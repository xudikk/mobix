"""An on-device admin, like Django's: browse, search, add, edit and delete rows.

    # settings.py
    INSTALLED_APPS = ["mobix.auth", "mobix.admin"]

    # urls.py
    from mobix import admin, auth
    urlpatterns = [..., *auth.urls, *admin.urls]

    # models.py (or anywhere)
    admin.register(Note, list_display=["title", "done"], search_fields=["title"])

Only staff accounts can open it (create one with `mobix createsuperuser`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import flet as ft

from .i18n import gettext as _
from . import db, forms
from .auth import User, staff_required
from .screens import Screen
from .urls import path

PAGE_SIZE = 50


@dataclass
class ModelAdmin:
    model: type[db.Model]
    list_display: list[str] = field(default_factory=list)
    search_fields: list[str] = field(default_factory=list)
    fields: list[str] | str = "__all__"
    exclude: list[str] = field(default_factory=list)

    @property
    def slug(self) -> str:
        return self.model._meta.table

    @property
    def title(self) -> str:
        return str(self.model._meta.verbose_name)

    def row_text(self, obj: db.Model) -> tuple[str, str]:
        if not self.list_display:
            return str(obj), f"#{obj.pk}"
        values = [str(getattr(obj, n, "")) for n in self.list_display]
        return values[0], " · ".join(values[1:])


site: dict[str, ModelAdmin] = {}


def register(model: type[db.Model], **options: Any) -> ModelAdmin:
    ma = ModelAdmin(model, **options)
    site[ma.slug] = ma
    return ma


def ready() -> None:
    if User._meta.table not in site:
        register(User, list_display=["username", "email", "is_staff"], search_fields=["username", "email"],
                 exclude=["password", "last_login"])


def _get(slug: str) -> ModelAdmin:
    if slug not in site:
        raise LookupError(f"'{slug}' is not registered in the admin")
    return site[slug]


@staff_required
def index(request: Any) -> Screen:
    tiles = [
        ft.ListTile(leading=ft.Icon(ft.Icons.TABLE_ROWS_OUTLINED), title=ft.Text(_(ma.title)),
                    subtitle=ft.Text(_("{n} rows", n=ma.model.objects.count())),
                    trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT),
                    on_click=lambda e, s=slug: request.navigate("admin-list", model=s))
        for slug, ma in sorted(site.items())
    ]
    return Screen(title=_("Admin"), body=tiles or [ft.Text(_("Nothing registered yet. Use admin.register(Model)."))])


@staff_required
def changelist(request: Any, model: str) -> Screen:
    ma = _get(model)
    q = request.query.get("q", "").strip()
    qs = ma.model.objects.all()
    rows: list[db.Model]
    if q and ma.search_fields:
        seen, rows = set(), []
        for f in ma.search_fields:  # OR across fields
            for obj in qs.filter(**{f"{f}__icontains": q})[:PAGE_SIZE]:
                if obj.pk not in seen:
                    seen.add(obj.pk)
                    rows.append(obj)
    else:
        rows = list(qs[:PAGE_SIZE])
    search = ft.TextField(hint_text=_("Search"), value=q, prefix_icon=ft.Icons.SEARCH, expand=True,
                          visible=bool(ma.search_fields),
                          on_submit=lambda e: request.navigate("admin-list", replace=False, model=model,
                                                               q=e.control.value or ""))
    tiles = []
    for obj in rows:
        title, sub = ma.row_text(obj)
        tiles.append(ft.ListTile(title=ft.Text(title), subtitle=ft.Text(sub),
                                 on_click=lambda e, pk=obj.pk: request.navigate("admin-edit", model=model, pk=pk)))
    return Screen(
        title=_(ma.title),
        fab=ft.FloatingActionButton(icon=ft.Icons.ADD, on_click=lambda e: request.navigate("admin-add", model=model)),
        body=[search, *(tiles or [ft.Text(_("No rows."))])],
    )


def _form_screen(request: Any, ma: ModelAdmin, obj: db.Model | None) -> Screen:
    form_cls = forms.model_form(ma.model, fields=ma.fields, exclude=ma.exclude)
    form = form_cls(instance=obj)

    def save(e: Any) -> None:
        if form.is_valid():
            form.save()
            request.toast(_("Saved"))
            request.back(refresh=True)

    def delete(e: Any) -> None:
        def confirm(ev: Any) -> None:
            request.page.pop_dialog()
            obj.delete()
            request.toast(_("Deleted"))
            request.back(refresh=True)

        request.page.show_dialog(ft.AlertDialog(
            title=ft.Text(_("Delete this row?")), content=ft.Text(str(obj)),
            actions=[ft.TextButton(_("Cancel"), on_click=lambda ev: request.page.pop_dialog()),
                     ft.FilledButton(_("Delete"), on_click=confirm)]))

    actions = [ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, on_click=delete)] if obj else []
    return Screen(title=(_("Edit {name}") if obj else _("Add {name}")).format(name=_(ma.title)), actions=actions,
                  body=[*form.controls, ft.FilledButton(_("Save"), icon=ft.Icons.CHECK, on_click=save)])


@staff_required
def change(request: Any, model: str, pk: int) -> Screen:
    ma = _get(model)
    return _form_screen(request, ma, ma.model.objects.get(pk=pk))


@staff_required
def add(request: Any, model: str) -> Screen:
    return _form_screen(request, _get(model), None)


urls = [
    path("/admin", index, name="admin"),
    path("/admin/<slug:model>/add", add, name="admin-add"),
    path("/admin/<slug:model>/<int:pk>", change, name="admin-edit"),
    path("/admin/<slug:model>", changelist, name="admin-list"),
]
urlpatterns = urls
