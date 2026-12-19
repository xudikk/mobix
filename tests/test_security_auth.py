import flet as ft
import pytest

from mobix import forms, security
from mobix.app import MobixApp

from .test_app import find, texts


def test_password_hashing():
    h = security.hash_password("correct horse battery")
    assert h.startswith("scrypt$") and "correct" not in h
    assert security.check_password("correct horse battery", h)
    assert not security.check_password("wrong", h)
    assert security.hash_password("x1y2z3w4") != security.hash_password("x1y2z3w4")  # salted
    assert not security.check_password("x", "garbage$$")
    assert not security.check_password("", h)


def test_pbkdf2_hashes_still_verify():
    import base64
    import hashlib

    salt = b"0123456789abcdef"
    digest = hashlib.pbkdf2_hmac("sha256", b"pw-12345678", salt, 1000)
    enc = f"pbkdf2_sha256$1000${base64.b64encode(salt).decode().rstrip('=')}${base64.b64encode(digest).decode().rstrip('=')}"
    assert security.check_password("pw-12345678", enc)


def test_password_rules():
    assert security.validate_password("abc") == ["Use at least 8 characters."]
    assert "Don't use only numbers." in security.validate_password("1234567890")
    assert "This password is too common." in security.validate_password("password1")
    assert "Don't put your username in the password." in security.validate_password("ali-secret-99", "ali")
    assert security.validate_password("tea-garden-42") == []


def test_rate_limiter():
    rl = security.RateLimiter(limit=3, window=60)
    for _ in range(3):
        assert rl.blocked("bob") == 0
        rl.fail("bob")
    assert rl.blocked("bob") > 0
    rl.reset("bob")
    assert rl.blocked("bob") == 0


class SignupForm(forms.Form):
    name = forms.CharField(max_length=10)
    email = forms.EmailField(required=False)
    age = forms.IntegerField(min_value=13)
    plan = forms.ChoiceField([("free", "Free"), ("pro", "Pro")])

    def clean_name(self, value):
        if value == "admin":
            raise forms.ValidationError("Taken.")
        return value


def test_form_validation_and_errors():
    form = SignupForm()
    form.control("name").value = "admin"
    form.control("email").value = "not-an-email"
    form.control("age").value = "9"
    assert not form.is_valid()
    assert form.errors == {"name": "Taken.", "email": "Enter a valid email address.",
                           "age": "Must be at least 13.", "plan": "This field is required."}
    assert form.control("age").error == "Must be at least 13."  # shown under the field
    form.control("name").value = "Ali"
    form.control("email").value = "Ali@Example.com"
    form.control("age").value = "30"
    form.control("plan").value = "pro"
    assert form.is_valid()
    assert form.cleaned_data == {"name": "Ali", "email": "ali@example.com", "age": 30, "plan": "pro"}
    assert form.control("age").error is None


def test_model_form(project):
    import importlib

    from mobix import db

    models = importlib.import_module("models")
    db.migrate()
    NoteForm = forms.model_form(models.Note, fields=["title", "body", "done"])
    form = NoteForm()
    assert list(form.fields) == ["title", "body", "done"]
    assert isinstance(form.control("done"), ft.Switch)
    form.control("title").value = ""
    assert not form.is_valid() and "title" in form.errors
    form.control("title").value = "From a form"
    note = form.save() if form.is_valid() else None
    assert note.pk and models.Note.objects.get(pk=note.pk).title == "From a form"
    edit = NoteForm(instance=note)
    assert edit.control("title").value == "From a form"


def test_signup_login_logout_and_protection(project, fake_page):
    from mobix import auth

    app = MobixApp(fake_page, dev=True)
    app.start()
    assert not app.user.is_authenticated
    app.navigate("account")  # protected: lands on the login screen
    view = fake_page.views[-1]
    assert view.route == "/login?next=%2Faccount" or view.appbar.title.value == "Log in"

    app.navigate("register")
    form_view = fake_page.views[-1]
    fields = find(form_view, ft.TextField)
    user_f, email_f, pw, pw2 = fields
    user_f.value, email_f.value, pw.value, pw2.value = "ali", "ali@example.com", "12345678", "12345678"
    find(form_view, ft.FilledButton)[0].on_click(None)
    assert app.user is not None and not app.user.is_authenticated  # weak password refused
    assert any("Don't use only numbers." in t for t in texts(fake_page.views[-1]))

    pw.value = pw2.value = "tea-garden-42"
    find(form_view, ft.FilledButton)[0].on_click(None)
    assert app.user.is_authenticated and app.user.username == "ali"
    stored = auth.User.objects.get(username="ali")
    assert stored.password.startswith("scrypt$") and "tea-garden" not in stored.password

    # The login survives an app restart (new MobixApp, same database).
    app2 = MobixApp(type(fake_page)(), dev=True)
    assert app2.user.username == "ali"
    assert auth.Session.objects.count() == 1
    assert len(auth.Session.objects.first().token_hash) == 64  # only a hash is stored

    app.navigate("account")
    acc = fake_page.views[-1]
    assert "ali" in texts(acc)
    find(acc, ft.OutlinedButton)[0].on_click(None)
    assert not app.user.is_authenticated and auth.Session.objects.count() == 0


def test_login_throttling(project, fake_page):
    from mobix import auth

    MobixApp(fake_page, dev=True)
    auth.create_user("sara", "tea-garden-42")
    auth.login_throttle.reset("sara")
    for _ in range(5):
        with pytest.raises(auth.LoginError, match="Wrong username or password"):
            auth.authenticate("sara", "nope")
    with pytest.raises(auth.LoginError, match="Too many attempts"):
        auth.authenticate("sara", "tea-garden-42")  # even the right password waits
    auth.login_throttle.reset("sara")
    assert auth.authenticate("SARA", "tea-garden-42").username == "sara"  # case-insensitive
    with pytest.raises(auth.LoginError):
        auth.authenticate("nobody", "x")  # same message for unknown users
    with pytest.raises(ValueError, match="taken"):
        auth.create_user("Sara", "another-pass-9")


def test_admin_is_staff_only_and_edits_rows(project, fake_page):
    from mobix import auth

    app = MobixApp(fake_page, dev=True)
    app.navigate("/admin", replace=True)
    assert fake_page.views[-1].appbar.title.value == "Log in"

    user = auth.create_user("bob", "tea-garden-42")
    app.user = user
    app.navigate("/admin", replace=True)
    assert fake_page.views[-1].appbar.title.value == "No access"

    user.is_staff = True
    user.save()
    import models

    models.Note.objects.create(title="Hello admin")
    app.navigate("/admin", replace=True)
    assert {"Note", "User"} <= set(texts(fake_page.views[-1]))
    app.navigate("admin-list", model="note")
    lst = fake_page.views[-1]
    assert "Hello admin" in texts(lst)
    find(lst, ft.ListTile)[0].on_click(None)
    edit = fake_page.views[-1]
    title = find(edit, ft.TextField)[0]
    title.value = "Edited in admin"
    find(edit, ft.FilledButton)[0].on_click(None)
    assert models.Note.objects.first().title == "Edited in admin"
    app.navigate("admin-edit", model="user", pk=user.pk)
    labels = [c.label for c in find(fake_page.views[-1], ft.TextField)]
    assert "Password" not in labels  # never shown or editable in the admin


def test_check_command(project, capsys):
    from mobix.cli import main

    assert main(["check"]) == 1
    out = capsys.readouterr().out
    assert "com.example" in out and "mobix sign" in out
