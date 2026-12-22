"""mobix.sync against a real Django REST Framework server, and against one that misbehaves."""
import datetime as dt
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mobix import db, http, sync
from mobix.conf import settings


# ------------------------------------------------------------------ the server from docs/guide/sync.md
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
                                 "rest_framework.authtoken"], DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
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
    urls.urlpatterns = [path("api/", include(router.urls))]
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


class Phone:
    """One phone's database; ``with phone:`` makes it the current one."""

    def __init__(self, path, url, token, define):
        self.path, self.url, self.token, self.define = str(path), url, token, define

    def __enter__(self):
        for t in [t for t, m in db.registry.items() if m.__module__ == __name__]:
            del db.registry[t]
        sync.registry.clear()
        db.connection.use(self.path)
        settings.configure(SYNC_URL=self.url)
        models = self.define()
        db.migrate(list(models))
        sync.setup()
        if self.token:
            sync.login(self.token)
        return models if len(models) > 1 else models[0]

    def __exit__(self, *exc):
        db.connection.close()


@pytest.fixture(autouse=True)
def clean():
    before = dict(db.registry)
    yield
    db.connection.close()
    db.registry.clear()
    db.registry.update(before)
    sync.registry.clear()
    settings._overrides.pop("SYNC_URL", None)


def simple():
    @sync.register("folders/")
    class Folder(db.Model):
        name = db.CharField(max_length=50)

    @sync.register("tasks/", rename={"title": "text"})
    class Task(db.Model):
        title = db.CharField(max_length=200)
        done = db.BooleanField()
        folder = db.ForeignKey(Folder, null=True)
        when = db.DateTimeField(null=True)
    return Folder, Task


def full():
    @sync.register("notes/", uid="uid", since="updated_after")
    class Note(db.Model):
        title = db.CharField(max_length=100)
    return (Note,)


def test_two_phones_and_a_plain_modelviewset(django_server, tmp_path):
    srv = django_server
    srv.Folder.objects.all().delete()
    srv.Task.objects.all().delete()
    a, b = (Phone(tmp_path / n, srv.url, srv.token, simple) for n in "ab")
    when = dt.datetime(2026, 12, 22, 9, 30)
    with a as (Folder, Task):
        home = Folder.objects.create(name="Home")
        for i in range(7):                                   # three pages
            Task.objects.create(title=f"t{i}", folder=home, when=when)
        assert sync.status().pending == 8
        r = sync.run()
        assert r and (r.sent, r.received) == (8, 0), r
        assert sync.status().pending == 0 and sync.status().state == "ok"
        r = sync.run()
        assert (r.sent, r.received) == (0, 0)                # nothing comes back as news
    assert srv.Task.objects.count() == 7 and srv.Task.objects.first().folder.name == "Home"
    assert srv.Task.objects.first().when == when.astimezone()

    with b as (Folder, Task):
        assert sync.run().received == 8
        t = Task.objects.get(title="t1")
        assert t.folder.name == "Home" and t.when == when
        t.title = "from b"                                   # another field than phone a changes
        t.save()
        Task.objects.filter(title="t2").delete()
        assert sync.run().sent == 2
    with a as (Folder, Task):
        Task.objects.filter(title="t1").update(done=True)    # offline, before it hears of b
        Task.objects.filter(title="t2").update(done=True)    # deleted by b meanwhile
        r = sync.run()
        assert r
        t = Task.objects.get(title="from b")
        assert t.done and Task.objects.filter(title="t2").count() == 0 and Task.objects.count() == 6
        assert sync.status().pending == 0 and not sync.status().problems
        Folder.objects.first().delete()                      # takes its tasks along here, and there
        assert Task.objects.count() == 0
        assert sync.run()
    assert srv.Task.objects.count() == 0 and srv.Folder.objects.count() == 0
    with b as (Folder, Task):
        assert sync.run().received >= 1
        assert Task.objects.count() == Folder.objects.count() == 0


def test_a_refused_record_waits_for_an_edit(django_server, tmp_path):
    srv = django_server
    srv.Folder.objects.all().delete()
    with Phone(tmp_path / "a", srv.url, srv.token, simple) as (Folder, Task):
        ok = Task.objects.create(title="short")
        bad = Task.objects.create(title="much longer than twenty characters")
        r = sync.run()
        assert r and r.sent == 1
        (obj, why), = sync.status().problems
        assert obj == bad and "text" in why and "20" in why
        assert sync.run().sent == 0 and Task.objects.count() == 2      # kept here, not sent over and over
        bad.title = "fits"
        bad.save()
        assert sync.run().sent == 1 and not sync.status().problems
        assert ok.pk


def test_incremental_with_uid_and_tombstones(django_server, tmp_path):
    srv = django_server
    srv.Note.objects.all().delete()
    a, b = (Phone(tmp_path / n, srv.url, srv.token, full) for n in "ab")
    with a as Note:
        for i in range(5):
            Note.objects.create(title=f"n{i}")
        assert sync.run().sent == 5
        assert srv.Note.objects.filter(uid=None).count() == 0
    with b as Note:
        assert sync.run().received == 5
        Note.objects.get(title="n0").delete()
        sync.run()
    assert srv.Note.objects.get(title="n0").deleted
    with a as Note:
        assert sync._state("since:note")
        assert sync.run().received == 1
        assert Note.objects.count() == 4


def test_wrong_token_and_logout(django_server, tmp_path):
    srv = django_server
    with Phone(tmp_path / "a", srv.url, "wrong", full) as Note:
        Note.objects.create(title="mine")
        r = sync.run()
        assert r.state == "login" and sync.status().pending == 1 and Note.objects.count() == 1
        sync.login(srv.token)
        assert sync.run()
        sync.logout()
        assert Note.objects.count() == 0 and sync.status().pending == 0
        assert srv.Note.objects.filter(title="mine", deleted=False).exists()      # only this phone forgets
        Note.objects.create(title="next person")
        assert sync.status().pending == 1


# ------------------------------------------------------------------ a server that misbehaves
class Nasty:
    def __init__(self):
        self.rows, self.requests, self.script = {}, [], []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def handle_one(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                outer.requests.append((self.command, self.path, body, dict(self.headers)))
                act = outer.script.pop(0) if outer.script else None
                status, answer = 200, None
                if self.command == "POST" and act != 503:
                    rid = f"r{len(outer.rows) + 1}"
                    outer.rows[rid] = {"id": rid, **body}
                    status, answer = 201, outer.rows[rid]
                elif self.command == "PATCH":
                    outer.rows[self.path.rstrip("/").split("/")[-1]].update(body)
                    answer = outer.rows[self.path.rstrip("/").split("/")[-1]]
                elif self.command == "DELETE":
                    outer.rows.pop(self.path.rstrip("/").split("/")[-1], None)
                    status = 204
                elif self.command == "GET":
                    answer = list(outer.rows.values())
                if act == "lost":                # it was saved, but the answer never arrives
                    self.connection.close()
                    return
                if isinstance(act, int):
                    status, answer = act, {"detail": "no"}
                if callable(act):
                    status, answer = act(self)
                data = b"" if answer is None else answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                self.send_response(status)
                for k, v in getattr(self, "extra", {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_DELETE = handle_one
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def nasty():
    n = Nasty()
    yield n
    n.server.shutdown()


def items(**options):
    def define():
        @sync.register("items/", **options)
        class Item(db.Model):
            name = db.CharField()
            size = db.IntegerField(default=0)
        return (Item,)
    return define


def test_an_answer_that_gets_lost_does_not_make_two(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, None, items(uid="uid")) as Item:
        Item.objects.create(name="one")
        nasty.script = ["lost"]
        r = sync.run()
        assert r.state == "offline" and sync.status().pending == 1
        assert sync.run()
        assert len(nasty.rows) == 1 and Item.objects.count() == 1
        assert sync.status().pending == 0
        # made, answer lost, deleted before the next round: gone on both sides
        x = Item.objects.create(name="two")
        nasty.script = ["lost"]
        sync.run()
        x.delete()
        assert sync.run() and sync.run()
        assert [r["name"] for r in nasty.rows.values()] == ["one"] and Item.objects.count() == 1


def test_a_broken_server_deletes_nothing_here(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, "secret", items()) as Item:
        for i in range(3):
            Item.objects.create(name=str(i))
        assert sync.run().sent == 3
        for act, state in ((500, "offline"), (404, "error"), (403, "login"), (lambda h: (200, b"<html>"), "error"),
                           (lambda h: (200, {"oops": 1}), "error"),
                           (lambda h: (200, {"results": [], "next": "https://evil.example/items/"}), "error")):
            nasty.script = [act]
            assert sync.run().state == state
            assert Item.objects.count() == 3
        Item.objects.filter(name="0").update(size=5)
        nasty.script = [404]                              # PATCH: "not found", yet the list still has it
        assert sync.run()
        assert Item.objects.count() == 3 and sync.status().problems[0][0].name == "0"
        assert sync.run()


def test_an_edit_during_the_request_is_sent_next(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        it = Item.objects.create(name="a")

        def edit_meanwhile(handler):
            Item.objects.filter(pk=it.pk).update(name="b")
            return 201, nasty.rows["r1"]
        nasty.script = [edit_meanwhile]
        assert sync.run()
        assert Item.objects.get(pk=it.pk).name == "b" and sync.status().pending == 1
        assert sync.run()
        assert nasty.rows["r1"]["name"] == "b" and sync.status().pending == 0


def test_the_same_record_changed_on_both_sides(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        Item.objects.create(name="x")
        sync.run()
        nasty.rows["r1"].update(name="server", size=9)
        Item.objects.filter(name="x").update(name="phone")
        assert sync.run()
        assert nasty.requests[-2][2] == {"name": "phone"}          # only what was touched here
        assert Item.objects.first().name == "phone" and Item.objects.first().size == 9
        assert nasty.rows["r1"]["name"] == "phone"


def test_tokens_stay_with_their_server(nasty):
    other = Nasty()

    def away(handler):
        handler.extra = {"Location": other.url + "items/"}
        return 302, None
    nasty.script = [away]
    api = http.Client(nasty.url, headers={"Authorization": "Token s3cret"}, allow_http=True)
    assert api.get("items/").status == 200
    assert "Authorization" in nasty.requests[0][3] and "Authorization" not in other.requests[0][3]
    other.server.shutdown()
    settings.configure(SYNC_URL="http://example.com/api/")
    db.connection.use(":memory:")
    with pytest.raises(http.NetworkError, match="https"):
        sync._client().get("x")


def test_rows_from_before_and_readonly(nasty, tmp_path):
    path = tmp_path / "a"

    def plain():
        class Item(db.Model):
            name = db.CharField()
            size = db.IntegerField(default=0)
        return (Item,)
    with Phone(path, nasty.url, None, plain) as Item:
        Item.objects.create(name="old")
        assert not sync._is_set_up()
    with Phone(path, nasty.url, None, items()) as Item:
        assert sync.run().sent == 1
    with Phone(path, nasty.url, None, items()) as Item:
        assert sync.run().sent == 0                       # once
        with pytest.raises(ZeroDivisionError):
            with db.atomic():
                Item.objects.create(name="rolled back")
                1 / 0
        assert sync.status().pending == 0
    with Phone(path, nasty.url, None, items(readonly=True)) as Item:
        Item.objects.filter(name="old").update(name="here only")
        assert sync.status().pending == 0
        assert sync.run() and Item.objects.first().name == "old"


def test_logout_during_a_round(nasty, tmp_path):
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        nasty.rows["r1"] = {"id": "r1", "name": "private", "size": 1}

        def logout_meanwhile(handler):
            sync.logout()
            return 200, list(nasty.rows.values())
        nasty.script = [logout_meanwhile]
        assert sync.run().state == "login"
        assert Item.objects.count() == 0


def test_by_itself_while_the_app_is_open(nasty, tmp_path):
    from types import SimpleNamespace

    refreshed = []
    app = SimpleNamespace(stack=[("request", SimpleNamespace(controls=[]))], refresh=lambda: refreshed.append(1),
                          _call_ui=lambda fn, arg: fn(arg))
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        nasty.rows["r1"] = {"id": "r1", "name": "news", "size": 1}
        stop = sync.start(app)
        try:
            for _ in range(100):
                if refreshed:
                    break
                time.sleep(0.05)
            assert refreshed and Item.objects.first().name == "news"
            Item.objects.create(name="typed")
            for _ in range(100):
                if len(nasty.rows) == 2:
                    break
                time.sleep(0.05)
            assert len(nasty.rows) == 2
            time.sleep(1.5)
            assert len(nasty.requests) <= 5                # its own writes don't start another round
        finally:
            stop()
            sync._worker.join(5)
        assert not sync._worker.is_alive()


def test_many_rows_are_quick(nasty, tmp_path):
    nasty.rows.update({f"r{i}": {"id": f"r{i}", "name": f"n{i}", "size": i} for i in range(5000)})
    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        began = time.perf_counter()
        assert sync.run().received == 5000
        first = time.perf_counter() - began
        began = time.perf_counter()
        assert sync.run().received == 0
        again = time.perf_counter() - began
        print(f"5000 rows: {first:.2f} s, again {again:.2f} s")
        assert first < 6 and again < 4
        assert Item.objects.count() == 5000


def test_a_renamed_field_keeps_its_unsent_change(nasty, tmp_path):
    from mobix import migrations

    with Phone(tmp_path / "a", nasty.url, None, items()) as Item:
        Item.objects.create(name="x")
        sync.run()
        Item.objects.filter(name="x").update(size=3)
        with migrations._foreign_keys_off(), db.atomic():
            migrations.RenameField("item", "size", "weight").run("")
        assert [r["col"] for r in db.connection.execute(f"SELECT col FROM {sync.CHANGES}")] == ["weight"]
