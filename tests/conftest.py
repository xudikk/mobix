import os
import sys
import threading
from types import SimpleNamespace

import pytest

from mobix import db
from mobix.conf import settings


class FakePage:
    """Just enough of flet.Page to drive MobixApp without a window."""

    def __init__(self):
        self.views = []
        self.updates = 0
        self.dialogs = []
        self.web = False
        self.window = SimpleNamespace(width=None, height=None, resizable=True, always_on_top=False)
        self.title = ""
        self.data = None

    def update(self, *controls):
        self.updates += 1

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)


@pytest.fixture
def fake_page():
    return FakePage()


@pytest.fixture
def memory_db():
    db.connection.use(":memory:")
    yield db.connection
    db.connection.close()


def purge_modules(root):
    """Forget every imported module that lives in a project folder (tests make many projects)."""
    root = str(root)
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None) or ""
        if f.startswith(root) or name in ("settings", "urls", "views", "models"):
            del sys.modules[name]


def open_project(path, monkeypatch):
    from mobix import admin
    from mobix.scaffold import settings_module

    monkeypatch.chdir(path)
    monkeypatch.syspath_prepend(str(path))
    monkeypatch.setenv("MOBIX_PROJECT_DIR", str(path))
    monkeypatch.setenv("MOBIX_SETTINGS_MODULE", settings_module(path))
    purge_modules(path.parent)
    settings.reload()
    db.registry.clear()
    admin.site.clear()
    db.connection.use(":memory:")
    return path


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A fresh `mobix new mysite --template notes` project, importable, with an in-memory database."""
    from mobix.scaffold import create_project

    path = create_project("mysite", directory=str(tmp_path / "mysite"), template="notes")
    yield open_project(path, monkeypatch)
    purge_modules(tmp_path)
    db.registry.clear()
    db.connection.close()
    settings.reload()


@pytest.fixture(autouse=True)
def _no_device_frame(monkeypatch):
    """Tests look at the app's own views; the phone frame has its own test."""
    monkeypatch.setenv("MOBIX_DEVICE", "none")


# ------------------------------------------------------------------ the server from docs/guide/sync.md and push.md
@pytest.fixture(scope="session")
def django_server(tmp_path_factory):
    pytest.importorskip("rest_framework")
    import django
    from django.conf import settings as dj

    dj.configure(DEBUG=False, SECRET_KEY="x" * 50, ALLOWED_HOSTS=["*"], USE_TZ=True, TIME_ZONE="Asia/Tashkent",
                 ROOT_URLCONF="mobix_test_server",
                 DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3",
                                        "NAME": str(tmp_path_factory.mktemp("server") / "db.sqlite3"),
                                        "OPTIONS": {"timeout": 20}}},
                 INSTALLED_APPS=["django.contrib.auth", "django.contrib.contenttypes", "rest_framework",
                                 "rest_framework.authtoken", "mobix.contrib.push"], DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
                 REST_FRAMEWORK={"DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
                                 "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
                                 "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
                                 "PAGE_SIZE": 3})
    django.setup()
    import sys
    import types

    from django.contrib.auth.models import User
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    from django.db import connection, models
    from django.urls import include, path
    from rest_framework import routers, serializers, viewsets

    class Folder(models.Model):
        name = models.CharField(max_length=50, unique=True)

        class Meta:
            app_label = "srv"

    class Task(models.Model):
        text = models.CharField(max_length=20)
        done = models.BooleanField(default=False)
        folder = models.ForeignKey(Folder, null=True, on_delete=models.CASCADE)
        when = models.DateTimeField(null=True)

        class Meta:
            app_label = "srv"
            ordering = ["id"]

    class Note(models.Model):         # the fuller recipe: uid, updated, deleted
        uid = models.UUIDField(unique=True, null=True)
        title = models.CharField(max_length=100)
        updated = models.DateTimeField(auto_now=True, db_index=True)
        deleted = models.BooleanField(default=False)

        class Meta:
            app_label = "srv"
            ordering = ["updated"]

    def api(model, **extra):
        meta = type("Meta", (), {"model": model, "fields": "__all__"})
        ser = type(model.__name__ + "S", (serializers.ModelSerializer,), {"Meta": meta})
        return type(model.__name__ + "V", (viewsets.ModelViewSet,),
                    {"queryset": model.objects.order_by("pk"), "serializer_class": ser, **extra})

    def get_queryset(self):
        rows = Note.objects.order_by("updated")
        after = self.request.query_params.get("updated_after")
        return rows.filter(updated__gte=after) if after else rows

    def perform_destroy(self, note):
        note.deleted = True
        note.save()

    router = routers.DefaultRouter()
    router.register("folders", api(Folder))
    router.register("tasks", api(Task))
    router.register("notes", api(Note, get_queryset=get_queryset, perform_destroy=perform_destroy))
    urls = types.ModuleType("mobix_test_server")
    urls.urlpatterns = [path("api/push/", include("mobix.contrib.push.urls")), path("api/", include(router.urls))]
    sys.modules["mobix_test_server"] = urls
    call_command("migrate", verbosity=0)
    with connection.schema_editor() as ed:
        for m in (Folder, Task, Note):
            ed.create_model(m)
    from rest_framework.authtoken.models import Token
    token = Token.objects.create(user=User.objects.create_user("ali", password="x")).key

    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

    class Quiet(WSGIRequestHandler):
        def log_message(self, *a):
            pass

    class Server(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    srv = Server(("127.0.0.1", 0), Quiet)
    srv.set_app(get_wsgi_application())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield types.SimpleNamespace(url=f"http://127.0.0.1:{srv.server_port}/api/", token=token, Folder=Folder, Task=Task,
                                Note=Note)
    srv.shutdown()
