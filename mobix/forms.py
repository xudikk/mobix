"""Forms with validation, the Django way.

    from mobix import forms

    class SignupForm(forms.Form):
        username = forms.CharField(max_length=30)
        email = forms.EmailField(required=False)
        age = forms.IntegerField(min_value=13)

        def clean_username(self, value):
            if value == "admin":
                raise forms.ValidationError("That name is taken.")
            return value

    def signup(request):
        form = SignupForm()

        def submit(e):
            if form.is_valid():          # errors appear under the fields by themselves
                save(form.cleaned_data)

        return Screen(title="Sign up", body=[*form.controls, ui.FilledButton("Create", on_click=submit)])

``ModelForm`` builds the fields from a model and adds ``save()``.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Callable

from . import _ft as ft

from .i18n import gettext as _
from . import db

__all__ = [
    "ValidationError", "Field", "CharField", "TextField", "EmailField", "PasswordField",
    "IntegerField", "FloatField", "BooleanField", "ChoiceField", "DateField", "TimeField", "Form", "ModelForm",
]


class ValidationError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Field:
    def __init__(self, label: str | None = None, required: bool = True, initial: Any = None,
                 help_text: str = "", validators: list[Callable[[Any], None]] | None = None) -> None:
        self.label = label
        self.required = required
        self.initial = initial
        self.help_text = help_text
        self.validators = list(validators or [])
        self.name = ""

    # -- widget -----------------------------------------------------------
    def widget(self, value: Any) -> ft.Control:
        return ft.TextField(label=_(self.label or ""), value="" if value is None else str(value),
                            helper=_(self.help_text) if self.help_text else None)

    def read(self, control: ft.Control) -> Any:
        return control.value

    def show_error(self, control: ft.Control, message: str | None) -> None:
        control.error = message

    # -- cleaning ---------------------------------------------------------
    def to_python(self, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
        return value

    def clean(self, value: Any) -> Any:
        value = self.to_python(value)
        if value in (None, "") and self.required:
            raise ValidationError(_("This field is required."))
        if value not in (None, ""):
            for validator in self.validators:
                validator(value)
        return value


class CharField(Field):
    def __init__(self, max_length: int | None = None, min_length: int | None = None, **kw: Any) -> None:
        super().__init__(**kw)
        self.max_length, self.min_length = max_length, min_length

    def clean(self, value: Any) -> Any:
        value = super().clean(value)
        if value:
            if self.max_length and len(value) > self.max_length:
                raise ValidationError(_("Use at most {n} characters.", n=self.max_length))
            if self.min_length and len(value) < self.min_length:
                raise ValidationError(_("Use at least {n} characters.", n=self.min_length))
        return value or ""


class TextField(CharField):
    def widget(self, value: Any) -> ft.Control:
        tf = super().widget(value)
        tf.multiline, tf.min_lines = True, 3
        return tf


class EmailField(CharField):
    def widget(self, value: Any) -> ft.Control:
        tf = super().widget(value)
        tf.keyboard_type = ft.KeyboardType.EMAIL
        return tf

    def clean(self, value: Any) -> Any:
        value = super().clean(value)
        if value and not _EMAIL.match(value):
            raise ValidationError(_("Enter a valid email address."))
        return value.lower() if value else value


class PasswordField(CharField):
    def widget(self, value: Any) -> ft.Control:
        tf = super().widget(None)  # never pre-fill a password
        tf.password, tf.can_reveal_password = True, True
        return tf

    def to_python(self, value: Any) -> Any:
        return value  # keep spaces: they are part of the password


class IntegerField(Field):
    def __init__(self, min_value: int | None = None, max_value: int | None = None, **kw: Any) -> None:
        super().__init__(**kw)
        self.min_value, self.max_value = min_value, max_value

    def widget(self, value: Any) -> ft.Control:
        tf = super().widget(value)
        tf.keyboard_type = ft.KeyboardType.NUMBER
        return tf

    def to_python(self, value: Any) -> Any:
        value = super().to_python(value)
        if value in (None, ""):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ValidationError(_("Enter a whole number.")) from None

    def clean(self, value: Any) -> Any:
        value = super().clean(value)
        if value is not None:
            if self.min_value is not None and value < self.min_value:
                raise ValidationError(_("Must be at least {n}.", n=self.min_value))
            if self.max_value is not None and value > self.max_value:
                raise ValidationError(_("Must be at most {n}.", n=self.max_value))
        return value


class FloatField(IntegerField):
    def to_python(self, value: Any) -> Any:
        value = Field.to_python(self, value)
        if value in (None, ""):
            return None
        try:
            return float(str(value).replace(",", "."))
        except (TypeError, ValueError):
            raise ValidationError(_("Enter a number.")) from None


class BooleanField(Field):
    def __init__(self, **kw: Any) -> None:
        kw.setdefault("required", False)
        super().__init__(**kw)

    def widget(self, value: Any) -> ft.Control:
        return ft.Switch(label=_(self.label or ""), value=bool(value))

    def show_error(self, control: ft.Control, message: str | None) -> None:
        pass  # a switch has no error line; required booleans are rare

    def clean(self, value: Any) -> Any:
        value = bool(value)
        if self.required and not value:
            raise ValidationError(_("This must be turned on."))
        return value


class ChoiceField(Field):
    def __init__(self, choices: list[tuple[Any, str]] | list[str], **kw: Any) -> None:
        super().__init__(**kw)
        self.choices = [(c, c) if isinstance(c, str) else c for c in choices]

    def widget(self, value: Any) -> ft.Control:
        return ft.Dropdown(label=_(self.label or ""), value=None if value is None else str(value),
                           options=[ft.DropdownOption(key=str(k), text=t) for k, t in self.choices],
                           expand=True)

    def show_error(self, control: ft.Control, message: str | None) -> None:
        control.error_text = message

    def clean(self, value: Any) -> Any:
        value = super().clean(value)
        if value in (None, ""):
            return None
        for k, _label in self.choices:
            if str(k) == str(value):
                return k
        raise ValidationError(_("Choose one of the options."))


class DateField(Field):
    """A date, picked in a calendar. ``cleaned_data`` holds a ``datetime.date``."""

    def __init__(self, min_value: _dt.date | None = None, max_value: _dt.date | None = None, **kw: Any) -> None:
        super().__init__(**kw)
        self.min_value, self.max_value = min_value, max_value

    icon = "CALENDAR_TODAY"

    def format(self, value: Any) -> str:
        return "" if value in (None, "") else value.strftime("%d.%m.%Y") if hasattr(value, "strftime") else str(value)

    def picker(self, value: Any, on_change: Callable[[Any], None]) -> ft.Control:
        kw = {k: v for k, v in (("first_date", self.min_value), ("last_date", self.max_value)) if v}
        return ft.DatePicker(value=value, on_change=on_change, **kw)

    def parse(self, text: str) -> Any:
        for pattern in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return _dt.datetime.strptime(text, pattern).date()
            except ValueError:
                pass
        raise ValidationError(_("Enter a valid date."))

    def widget(self, value: Any) -> ft.Control:
        if isinstance(value, str) and value:
            value = self.parse(value)
        tf = super().widget(None)
        tf.value, tf.read_only = self.format(value), True
        tf.suffix_icon = getattr(ft.Icons, self.icon)

        def picked(e: Any) -> None:
            tf.value = self.format(e.control.value)
            tf.error = None
            tf.update()

        def choose(e: Any) -> None:
            try:
                now = self.to_python(tf.value)
            except ValidationError:
                now = None
            e.page.show_dialog(self.picker(now, picked))
        tf.on_click = choose
        return tf

    def to_python(self, value: Any) -> Any:
        if isinstance(value, _dt.datetime):
            return value.date()
        if value in (None, "") or not isinstance(value, str):
            return value or None
        return self.parse(value.strip())

    def clean(self, value: Any) -> Any:
        value = super().clean(value)
        if value is not None:
            if self.min_value is not None and value < self.min_value:
                raise ValidationError(_("Must be at least {n}.", n=self.format(self.min_value)))
            if self.max_value is not None and value > self.max_value:
                raise ValidationError(_("Must be at most {n}.", n=self.format(self.max_value)))
        return value


class TimeField(DateField):
    """A time of day, picked on a clock. ``cleaned_data`` holds a ``datetime.time``."""

    icon = "SCHEDULE"

    def format(self, value: Any) -> str:
        return value.strftime("%H:%M") if hasattr(value, "strftime") else str(value or "")

    def picker(self, value: Any, on_change: Callable[[Any], None]) -> ft.Control:
        return ft.TimePicker(value=value, on_change=on_change)

    def parse(self, text: str) -> Any:
        try:
            return _dt.time.fromisoformat(text)
        except ValueError:
            raise ValidationError(_("Enter a valid time.")) from None

    def to_python(self, value: Any) -> Any:
        return self.parse(value.strip()) if isinstance(value, str) and value.strip() else value or None


class FormBase(type):
    def __new__(mcs, name: str, bases: tuple, attrs: dict[str, Any]):
        fields: dict[str, Field] = {}
        for base in reversed(bases):
            fields.update(getattr(base, "base_fields", {}))
        for key, value in list(attrs.items()):
            if isinstance(value, Field):
                fields[key] = attrs.pop(key)
        cls = super().__new__(mcs, name, bases, attrs)
        for key, field in fields.items():
            field.name = key
            if field.label is None:
                field.label = key.replace("_", " ").capitalize()
        cls.base_fields = fields
        return cls


class Form(metaclass=FormBase):
    base_fields: dict[str, Field]

    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.fields = dict(self.base_fields)
        self.initial = dict(initial or {})
        self.errors: dict[str, str] = {}
        self.cleaned_data: dict[str, Any] = {}
        self._controls: dict[str, ft.Control] = {}
        self._error_text = ft.Text("", color=ft.Colors.ERROR, visible=False)

    def control(self, name: str) -> ft.Control:
        if name not in self._controls:
            field = self.fields[name]
            value = self.initial.get(name, field.initial)
            self._controls[name] = field.widget(value)
        return self._controls[name]

    @property
    def controls(self) -> list[ft.Control]:
        """The input widgets, in field order, plus a line for form-wide errors."""
        return [self._error_text, *(self.control(n) for n in self.fields)]

    @property
    def data(self) -> dict[str, Any]:
        return {n: self.fields[n].read(self.control(n)) for n in self.fields}

    def add_error(self, field: str | None, message: str) -> None:
        self.errors[field or "__all__"] = message

    def clean(self) -> dict[str, Any]:
        """Override for checks that involve several fields."""
        return self.cleaned_data

    def is_valid(self) -> bool:
        self.errors, self.cleaned_data = {}, {}
        for name, value in self.data.items():
            try:
                value = self.fields[name].clean(value)
                hook = getattr(self, f"clean_{name}", None)
                if hook:
                    value = hook(value)
                self.cleaned_data[name] = value
            except ValidationError as exc:
                self.errors[name] = exc.message
        if not self.errors:
            try:
                self.cleaned_data = self.clean() or self.cleaned_data
            except ValidationError as exc:
                self.errors["__all__"] = exc.message
        self._show_errors()
        return not self.errors

    def _show_errors(self) -> None:
        for name, field in self.fields.items():
            field.show_error(self.control(name), self.errors.get(name))
        general = self.errors.get("__all__")
        self._error_text.value, self._error_text.visible = general or "", bool(general)
        for c in self.controls:
            try:
                c.update()
            except Exception:  # not on a page yet (tests, or before the first draw)
                pass


# --------------------------------------------------------------------------
# ModelForm
# --------------------------------------------------------------------------


def field_for(model_field: db.Field) -> Field | None:
    """The form field that edits a model field (None = not editable)."""
    kw: dict[str, Any] = {"label": model_field.verbose_name or model_field.name.replace("_", " ").capitalize(),
                          "required": not (model_field.null or model_field.blank)
                          and not isinstance(model_field, (db.BooleanField,))}
    if isinstance(model_field, (db.AutoField, db.JSONField)):
        return None
    if isinstance(model_field, db.DateTimeField):
        return None if (model_field.auto_now or model_field.auto_now_add) else CharField(**kw)
    if isinstance(model_field, db.DateField):
        return DateField(**kw)
    if isinstance(model_field, db.BooleanField):
        return BooleanField(label=kw["label"])
    if isinstance(model_field, db.IntegerField):
        return IntegerField(**kw)
    if isinstance(model_field, db.FloatField):
        return FloatField(**kw)
    if isinstance(model_field, db.ForeignKey):
        choices = [(o.pk, str(o)) for o in model_field.to.objects.all()]
        return ChoiceField(choices, **kw)
    if isinstance(model_field, db.CharField):
        return CharField(max_length=model_field.max_length, **kw)
    if isinstance(model_field, db.TextField):
        kw["required"] = False
        return TextField(**kw)
    return CharField(**kw)


class ModelForm(Form):
    """class NoteForm(ModelForm): class Meta: model = Note; fields = ["title", "body"]"""

    class Meta:
        model: type[db.Model] | None = None
        fields: list[str] | str = "__all__"
        exclude: list[str] = []

    def __init__(self, instance: db.Model | None = None, initial: dict[str, Any] | None = None) -> None:
        meta = self.Meta
        model = getattr(meta, "model", None)
        if model is None:
            raise TypeError(f"{type(self).__name__}.Meta.model is not set")
        names = getattr(meta, "fields", "__all__")
        exclude = set(getattr(meta, "exclude", []))
        names = [n for n in model._meta.fields if n != "id"] if names == "__all__" else list(names)
        self.model, self.instance = model, instance
        generated = {}
        for n in names:
            if n in exclude:
                continue
            f = field_for(model._meta.get_field(n))
            if f is not None:
                f.name = n
                generated[n] = f
        values = dict(initial or {})
        if instance is not None:
            for n in generated:
                mf = model._meta.get_field(n)
                values.setdefault(n, instance.__dict__.get(mf.column))
        super().__init__(initial=values)
        self.fields = {**generated, **self.base_fields}

    def save(self) -> db.Model:
        if not self.cleaned_data and not self.is_valid():
            raise ValueError("The form is not valid")
        obj = self.instance or self.model()
        for name, value in self.cleaned_data.items():
            if name in self.model._meta.fields:
                setattr(obj, name, value)
        obj.save()
        self.instance = obj
        return obj


def model_form(model: type[db.Model], fields: list[str] | str = "__all__",
               exclude: list[str] | None = None) -> type[ModelForm]:
    """Make a ModelForm class on the fly (used by the admin)."""
    meta = type("Meta", (), {"model": model, "fields": fields, "exclude": exclude or []})
    return type(f"{model.__name__}Form", (ModelForm,), {"Meta": meta})
