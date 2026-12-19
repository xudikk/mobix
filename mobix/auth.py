"""Accounts: users, login, logout, sign up and access control.

Turn it on in settings.py and urls.py:

    INSTALLED_APPS = ["mobix.auth"]

    from mobix import auth
    urlpatterns = [..., *auth.urls]      # /login, /register, /account

Protect a screen:

    @auth.login_required
    def profile(request):
        return Screen(title=request.user.username)

Passwords are stored as salted scrypt hashes. After 5 wrong passwords for
the same username, logging in is paused for 5 minutes. A login stays valid
for SESSION_DAYS (30 by default); only a hash of the session token is kept.
"""

from __future__ import annotations

import datetime as _dt
import functools
from typing import Any, Callable

import flet as ft

from .i18n import gettext as _
from . import db, forms
from .conf import settings
from .screens import Redirect, Screen
from .security import RateLimiter, burn_time, check_password, hash_password, token, token_hash, validate_password
from .urls import path

login_throttle = RateLimiter(limit=5, window=300)


class User(db.Model):
    username = db.CharField(max_length=150, unique=True)
    email = db.CharField(max_length=254, blank=True)
    password = db.CharField(max_length=255)
    is_active = db.BooleanField(default=True)
    is_staff = db.BooleanField(default=False)
    date_joined = db.DateTimeField(auto_now_add=True)
    last_login = db.DateTimeField(null=True)

    is_authenticated = True
    is_anonymous = False

    class Meta:
        db_table = "auth_user"
        ordering = ["username"]

    def set_password(self, raw: str) -> None:
        self.password = hash_password(raw)

    def check_password(self, raw: str) -> bool:
        return check_password(raw, self.password)

    def __str__(self) -> str:
        return self.username


class Session(db.Model):
    user = db.ForeignKey(User)
    token_hash = db.CharField(max_length=64, unique=True)
    created = db.DateTimeField(auto_now_add=True)
    expires = db.DateTimeField()

    class Meta:
        db_table = "auth_session"


from .auth_anon import AnonymousUser  # noqa: E402


MODELS = [User, Session]


def ready() -> None:
    """Called by Mobix at start: make sure the tables are part of the next migrate."""
    for model in MODELS:
        db.registry[model._meta.table] = model


# --------------------------------------------------------------------------
# Core API
# --------------------------------------------------------------------------


class LoginError(Exception):
    pass


def create_user(username: str, password: str, email: str = "", is_staff: bool = False) -> User:
    username = username.strip()
    if not username:
        raise ValueError("Username is required")
    if _username_taken(username):
        raise ValueError("That username is taken")
    problems = validate_password(password, username, settings.PASSWORD_MIN_LENGTH)
    if problems:
        raise ValueError(" ".join(problems))
    user = User(username=username, email=email.strip().lower(), is_staff=is_staff)
    user.set_password(password)
    user.save()
    return user


def _username_taken(username: str) -> bool:
    row = db.connection.execute('SELECT 1 FROM "auth_user" WHERE "username" = ? COLLATE NOCASE LIMIT 1',
                                [username]).fetchone()
    return row is not None


def authenticate(username: str, password: str) -> User:
    """Return the user, or raise LoginError with a message safe to show."""
    key = username.strip().lower()
    wait = login_throttle.blocked(key)
    if wait:
        raise LoginError(_("Too many attempts. Try again in {n} min.", n=int(wait // 60) + 1))
    row = db.connection.execute('SELECT "id" FROM "auth_user" WHERE "username" = ? COLLATE NOCASE',
                                [username.strip()]).fetchone()
    user = User.objects.get(pk=row["id"]) if row else None
    if user is None:
        burn_time()  # same delay as a real check: don't reveal which usernames exist
    if user is None or not user.check_password(password) or not user.is_active:
        login_throttle.fail(key)
        raise LoginError(_("Wrong username or password."))
    login_throttle.reset(key)
    return user


def login(request: Any, user: User) -> None:
    """Start a session for `user` on this device."""
    raw = token()
    days = int(settings.SESSION_DAYS)
    Session.objects.filter(user=user).delete()
    Session.objects.create(user=user, token_hash=token_hash(raw),
                           expires=_dt.datetime.now().replace(microsecond=0) + _dt.timedelta(days=days))
    user.last_login = _dt.datetime.now().replace(microsecond=0)
    user.save()
    request.app.user = user


def logout(request: Any) -> None:
    user = request.app.user
    if getattr(user, "pk", None):
        Session.objects.filter(user=user).delete()
    request.app.user = AnonymousUser()


def current_user() -> User | AnonymousUser:
    """The user of the newest valid session on this device."""
    now = _dt.datetime.now().replace(microsecond=0)
    Session.objects.filter(expires__lt=now).delete()
    session = Session.objects.order_by("-created").first()
    if session is None:
        return AnonymousUser()
    user = session.user
    return user if user and user.is_active else AnonymousUser()


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Send people who are not logged in to the login screen, then back here."""
    @functools.wraps(view)
    def wrapper(request: Any, *args: Any, **kwargs: Any) -> Any:
        if not request.user.is_authenticated:
            return Redirect(settings.LOGIN_ROUTE, next=request.url)
        return view(request, *args, **kwargs)
    return wrapper


def staff_required(view: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(view)
    def wrapper(request: Any, *args: Any, **kwargs: Any) -> Any:
        if not request.user.is_authenticated:
            return Redirect(settings.LOGIN_ROUTE, next=request.url)
        if not request.user.is_staff:
            return Screen(title=_("No access"), body=[ft.Text(_("This screen is for staff accounts only."))])
        return view(request, *args, **kwargs)
    return wrapper


# --------------------------------------------------------------------------
# Built-in screens
# --------------------------------------------------------------------------


class LoginForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.PasswordField()


class RegisterForm(forms.Form):
    username = forms.CharField(max_length=150, min_length=3)
    email = forms.EmailField(required=False)
    password = forms.PasswordField(help_text="At least 8 characters, not only numbers.")
    password2 = forms.PasswordField(label="Repeat password")

    def clean_username(self, value: str) -> str:
        if _username_taken(value):
            raise forms.ValidationError(_("That username is taken."))
        return value

    def clean(self) -> dict[str, Any]:
        data = self.cleaned_data
        if data["password"] != data["password2"]:
            raise forms.ValidationError(_("The passwords don't match."))
        problems = validate_password(data["password"], data["username"], settings.PASSWORD_MIN_LENGTH)
        if problems:
            raise forms.ValidationError(" ".join(problems))
        return data


def _go_next(request: Any) -> None:
    target = request.query.get("next") or settings.LOGIN_REDIRECT
    if not target.startswith("/") or target.startswith("//"):  # only in-app routes
        target = settings.LOGIN_REDIRECT
    request.navigate(settings.LOGIN_REDIRECT, replace=True)
    if target.split("?")[0] != settings.LOGIN_REDIRECT:
        request.navigate(target)  # keep the start screen underneath, so Back works


def login_view(request: Any) -> Screen:
    form = LoginForm()

    def submit(e: Any = None) -> None:
        if not form.is_valid():
            return
        try:
            user = authenticate(form.cleaned_data["username"], form.cleaned_data["password"])
        except LoginError as exc:
            form.add_error(None, str(exc))
            form._show_errors()
            return
        login(request, user)
        _go_next(request)

    form.control("password").on_submit = submit
    body = [*form.controls, ft.FilledButton(_("Log in"), icon=ft.Icons.LOGIN, on_click=submit)]
    if settings.AUTH_ALLOW_REGISTER:
        nxt = request.query.get("next")
        body.append(ft.TextButton(_("Create an account"), on_click=lambda e: request.navigate(
            "register", **({"next": nxt} if nxt else {}))))
    return Screen(title=_("Log in"), body=body)


def register_view(request: Any) -> Screen:
    if not settings.AUTH_ALLOW_REGISTER:
        return Screen(title=_("Sign up"), body=[ft.Text(_("Sign up is turned off for this app."))])
    form = RegisterForm()

    def submit(e: Any = None) -> None:
        if not form.is_valid():
            return
        d = form.cleaned_data
        user = create_user(d["username"], d["password"], d.get("email") or "")
        login(request, user)
        _go_next(request)

    return Screen(title=_("Create account"),
                  body=[*form.controls, ft.FilledButton(_("Create account"), icon=ft.Icons.PERSON_ADD, on_click=submit)])


@login_required
def account_view(request: Any) -> Screen:
    user = request.user

    def do_logout(e: Any) -> None:
        logout(request)
        request.navigate(settings.LOGIN_REDIRECT, replace=True)

    rows = [ft.ListTile(leading=ft.Icon(ft.Icons.PERSON), title=ft.Text(user.username),
                        subtitle=ft.Text(user.email or _("No email")))]
    if user.is_staff and "mobix.admin" in settings.INSTALLED_APPS:
        rows.append(ft.ListTile(leading=ft.Icon(ft.Icons.ADMIN_PANEL_SETTINGS), title=ft.Text(_("Admin")),
                                on_click=lambda e: request.navigate("/admin")))
    rows.append(ft.OutlinedButton(_("Log out"), icon=ft.Icons.LOGOUT, on_click=do_logout))
    return Screen(title=_("Account"), body=rows)


urls = [
    path("/login", login_view, name="login"),
    path("/register", register_view, name="register"),
    path("/account", account_view, name="account"),
]
urlpatterns = urls
