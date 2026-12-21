"""Projects and apps are laid out and configured like Django's."""

import os
import subprocess
import sys

import pytest

from mobix import admin, db
from mobix.app import MobixApp
from mobix.conf import settings
from mobix.scaffold import create_project

from .conftest import open_project, purge_modules


def test_new_project_layout(tmp_path):
    path = create_project("mysite", directory=str(tmp_path / "mysite"), template="todo")
    files = sorted(str(p.relative_to(path)).replace(os.sep, "/") for p in path.rglob("*") if p.is_file())
    for f in ("manage.py", "mysite/__init__.py", "mysite/settings.py", "mysite/urls.py",
              "tasks/__init__.py", "tasks/admin.py", "tasks/apps.py", "tasks/models.py", "tasks/tests.py",
              "tasks/urls.py", "tasks/views.py", "locale/uz.json", "assets/icon.png"):
        assert f in files, f
    assert "main.py" not in files and "settings.py" not in files          # nothing flat at the top
    s = (path / "mysite" / "settings.py").read_text()
    for name in ("BASE_DIR = Path(__file__).resolve().parent.parent", "INSTALLED_APPS = [", "DATABASES = {",
                 "AUTH_PASSWORD_VALIDATORS = [", "LANGUAGE_CODE =", 'ROOT_URLCONF = "mysite.urls"'):
        assert name in s, name
    assert '"MOBIX_SETTINGS_MODULE", "mysite.settings"' in (path / "manage.py").read_text()


def test_app_named_like_project_is_renamed(tmp_path):
    path = create_project("notes", directory=str(tmp_path / "notes"), template="notes")
    assert (path / "notes" / "settings.py").exists() and (path / "notes_app" / "models.py").exists()


def test_manage_py_runs_tests(tmp_path):
    path = create_project("mysite", directory=str(tmp_path / "mysite"), template="shop")
    env = {k: v for k, v in os.environ.items() if not k.startswith("MOBIX_")}
    r = subprocess.run([sys.executable, "manage.py", "startapp", "blog"], cwd=path, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([sys.executable, "manage.py", "test", "-v", "2"], cwd=path, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "Ran 2 tests" in r.stderr and "OK" in r.stderr


def test_django_style_admin_registration(project, fake_page):
    MobixApp(fake_page)                      # loads the apps and their admin.py (autodiscover)
    from notes.models import Note

    ma = admin.site.get_model_admin(Note)
    assert type(ma).__name__ == "NoteAdmin" and ma.list_filter == ["done"]   # from notes/admin.py
    assert ma.app_label == "notes"

    class Tag(db.Model):
        name = db.CharField(max_length=20)

    admin.site.register(Tag)
    assert admin.site.is_registered(Tag)
    admin.site.unregister(Tag)

    @admin.register(Tag)
    class TagAdmin(admin.ModelAdmin):
        search_fields = ["name"]

    assert isinstance(admin.site.get_model_admin(Tag), TagAdmin)
    legacy = admin.register(Tag, list_display=["name"])       # the 0.4 call still works
    assert legacy.list_display == ["name"]
    with pytest.raises(TypeError):
        admin.site.register(Tag, list_dispaly=["name"])      # typos are caught


def test_include_with_prefix_and_namespace(project, fake_page):
    from mobix.urls import Router, include, path

    def view(request, **kw):
        return []

    blog = type("m", (), {"app_name": "blog", "urlpatterns": [path("", view, name="index"),
                                                               path("<int:pk>/", view, name="post")]})
    router = Router([path("blog/", include(blog)), path("", view, name="home")])
    assert router.reverse("blog:post", pk=3) == "/blog/3"
    assert router.reverse("blog:index") == "/blog"
    assert router.resolve("/blog/3/").params == {"pk": 3} and router.resolve("/blog/3").params == {"pk": 3}
    assert router.reverse("home") == "/"
    app = MobixApp(fake_page)
    assert app.router.reverse("login") == "/accounts/login"      # path("accounts/", include("mobix.auth.urls"))


def test_django_setting_names(project):
    assert settings.LANGUAGE == "en" and settings.LANGUAGES == ["en", "uz", "ru"]   # from LANGUAGE_CODE + tuples
    assert settings.DATABASE.endswith("db.sqlite3")                                # from DATABASES
    assert settings.LOGIN_ROUTE == "login" and settings.LOGIN_REDIRECT == "/"
    from mobix.security import validate_password

    assert validate_password("123", "boss")
    settings.configure(AUTH_PASSWORD_VALIDATORS=[])
    try:
        assert validate_password("123", "boss") == []                              # [] turns the checks off
    finally:
        settings._overrides.pop("AUTH_PASSWORD_VALIDATORS")


def test_database_goes_to_the_phone_data_folder(project, monkeypatch, tmp_path):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "data"))
    conn = db.Connection()
    assert conn.path == str(tmp_path / "data" / "db.sqlite3")   # BASE_DIR / "db.sqlite3" on a phone


def test_build_writes_main_py(project):
    pytest.importorskip("flet")
    from mobix.build import stage_project

    stage = stage_project(project)
    main = (stage / "main.py").read_text()
    assert 'MOBIX_SETTINGS_MODULE", "mysite.settings"' in main and "mobix.run()" in main
    assert not (project / "main.py").exists()


def test_older_flat_projects_still_work(tmp_path, monkeypatch, fake_page):
    old = tmp_path / "old"
    old.mkdir()
    (old / "main.py").write_text("import mobix\nmobix.run()\n")
    (old / "settings.py").write_text('APP_NAME = "Old"\nROOT_URLCONF = "urls"\n')
    (old / "urls.py").write_text("from mobix import Screen, path\n\n"
                                 "urlpatterns = [path('/', lambda r: Screen(title='Old home'), name='home')]\n")
    monkeypatch.delenv("MOBIX_SETTINGS_MODULE", raising=False)
    open_project(old, monkeypatch)
    monkeypatch.setenv("MOBIX_SETTINGS_MODULE", "settings")
    settings.reload()
    app = MobixApp(fake_page)
    app.start()
    assert fake_page.views[-1].appbar.title.value == "Old home"
    purge_modules(tmp_path)
