"""Upgrading an app that people already have: their data survives renames, removals and new types."""
import json
import sqlite3

import pytest

from mobix import cli, db, migrations

V1 = """
from mobix import db

class Folder(db.Model):
    name = db.CharField(max_length=50, unique=True)

class Note(db.Model):
    title = db.CharField(max_length=200, db_index=True)
    price = db.CharField()
    rank = db.IntegerField()
    folder = db.ForeignKey(Folder)
    due = db.CharField()

class Line(db.Model):
    note = db.ForeignKey(Note)
    text = db.CharField()
"""


class App:
    """A project with one app 'shop' on a computer, and phones that installed some version of it."""

    def __init__(self, path, monkeypatch, capsys):
        self.path, self.mp, self.capsys = path, monkeypatch, capsys
        monkeypatch.delenv("MOBIX_DATA_DIR", raising=False)

    def models(self, text):
        (self.path / "shop" / "models.py").write_text(text)

    def _fresh(self):
        from .conftest import purge_modules
        purge_modules(self.path)
        db.registry.clear()
        db.connection.close()

    def cli(self, *args):
        self._fresh()
        code = cli.main(list(args))
        out = self.capsys.readouterr()
        db.connection.close()
        return code, out.out + out.err

    def phone(self, data):
        """Start the app (as shipped now) on the phone whose data folder is ``data``."""
        self._fresh()
        data.mkdir(exist_ok=True)
        self.mp.setenv("MOBIX_DATA_DIR", str(data))
        try:
            from mobix.app import load_code
            load_code()
            db.connection.get()
        finally:
            self.mp.delenv("MOBIX_DATA_DIR")
        import importlib
        return importlib.import_module("shop.models")


@pytest.fixture
def shop(tmp_path, monkeypatch, capsys):
    from mobix.conf import settings
    from mobix.scaffold import create_project
    from .conftest import open_project, purge_modules

    path = create_project("mysite", directory=str(tmp_path / "mysite"), template="blank")
    open_project(path, monkeypatch)
    db.connection.close()
    assert cli.main(["startapp", "shop"]) == 0
    (path / "shop" / "admin.py").write_text("")
    (path / "shop" / "tests.py").write_text("")
    (path / "shop" / "views.py").write_text("def index(request):\n    return []\n")
    app = App(path, monkeypatch, capsys)
    app.models(V1)
    yield app
    purge_modules(tmp_path)
    db.registry.clear()
    db.connection.close()
    settings.reload()


def fill(m):
    a, b = m.Folder.objects.create(name="A"), m.Folder.objects.create(name="B")
    n = m.Note.objects.create(title="Milk", price="12", rank=1, folder=a, due="2026-12-22")
    x = m.Note.objects.create(title="Bread", price="cheap", rank=2, folder=b, due="soon")
    m.Line.objects.create(note=n, text="one")
    m.Line.objects.create(note=x, text="two")
    gone = m.Note.objects.create(title="Gone", price="1", rank=3, folder=b, due="")
    gone.delete()


V2 = V1.replace("title = db.CharField(max_length=200, db_index=True)", "name = db.CharField(max_length=200, db_index=True)")
V3 = """
from mobix import db

class Box(db.Model):
    name = db.CharField(max_length=50, unique=True)

class Note(db.Model):
    name = db.CharField(max_length=200, db_index=True)
    price = db.IntegerField(default=5)
    box = db.ForeignKey(Box)
    due = db.DateField(null=True)
    color = db.CharField(default="red")

class Line(db.Model):
    note = db.ForeignKey(Note)
    text = db.CharField()
"""


def ship(shop):
    """v1 and v2 (a rename), then v3 (everything at once), with the migrations written by makemigrations."""
    assert shop.cli("makemigrations")[0] == 0          # what the first build does: remembers v1
    shop.models(V2)
    code, out = shop.cli("makemigrations", "--rename", "shop.Note.title=name")
    assert code == 0, out
    shop.models(V3)
    code, out = shop.cli("makemigrations", "--rename", "shop.Folder=Box", "--rename", "shop.Note.folder=box",
                         "--remove", "shop.Note.rank")
    assert code == 0, out
    return out


def check_v3(m):
    rows = {n.name: n for n in m.Note.objects.all()}
    assert set(rows) == {"Milk", "Bread"}
    assert (rows["Milk"].price, rows["Bread"].price) == (12, 5)      # "cheap" is no number: the default
    assert rows["Milk"].due.isoformat() == "2026-12-22" and rows["Bread"].due is None
    assert (rows["Milk"].box.name, rows["Bread"].box.name) == ("A", "B")
    assert [line.text for line in m.Line.objects.all()] == ["one", "two"]      # nothing was cascaded away
    assert [line.note.name for line in m.Line.objects.all()] == ["Milk", "Bread"]
    cols = migrations.columns("shop_note")
    assert set(cols) == {"id", "name", "price", "box_id", "due", "color"}
    assert 'REFERENCES "shop_box"' in cols["box_id"]
    assert "UNIQUE" in migrations.columns("shop_box")["name"]
    assert "shop_folder" not in migrations.tables()
    new = m.Note.objects.create(name="New", box=rows["Milk"].box)
    assert new.pk == 4                                   # 3 was given out before and deleted
    with pytest.raises(sqlite3.IntegrityError):
        m.Note.objects.create(name="x", box=99)          # foreign keys are on again
    m.Box.objects.get(name="B").delete()                 # and cascades work
    assert m.Note.objects.filter(name="Bread").count() == 0 and m.Line.objects.count() == 1


def test_a_phone_that_skips_a_version(shop, tmp_path):
    fill(shop.phone(tmp_path / "phone"))
    ship(shop)
    m = shop.phone(tmp_path / "phone")
    check_v3(m)
    assert not list((tmp_path / "phone").glob("*.before-migrate"))
    m = shop.phone(tmp_path / "phone")                   # started again: nothing runs twice
    assert m.Note.objects.count() == 2
    assert all(done for _, _, done in migrations.status())


def test_a_phone_that_takes_every_version(shop, tmp_path):
    fill(shop.phone(tmp_path / "phone"))
    assert shop.cli("makemigrations")[0] == 0
    shop.models(V2)
    shop.cli("makemigrations", "--rename", "shop.Note.title=name")
    m = shop.phone(tmp_path / "phone")
    assert sorted(m.Note.objects.values_list("name", flat=True)) == ["Bread", "Milk"]
    index = db.connection.execute("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'").fetchall()
    assert [r[0] for r in index] == ["idx_shop_note_name"]
    shop.models(V3)
    shop.cli("makemigrations", "--rename", "shop.Folder=Box", "--rename", "shop.Note.folder=box", "--remove", "shop.Note.rank")
    check_v3(shop.phone(tmp_path / "phone"))


def test_a_new_install_starts_from_todays_models(shop, tmp_path):
    ship(shop)
    m = shop.phone(tmp_path / "new")
    assert len(migrations.status()) == 2 and all(done for _, _, done in migrations.status())
    m.Note.objects.create(name="First", box=m.Box.objects.create(name="A"))
    assert m.Note.objects.count() == 1


def test_the_rename_was_shipped_without_a_migration(shop, tmp_path):
    """The version in between showed empty names; some people typed new ones. Both survive."""
    shop.cli("migrate")
    fill(shop.phone(tmp_path / "phone"))
    shop.models(V2)
    m = shop.phone(tmp_path / "phone")
    bread = m.Note.objects.get(rank=2)
    assert bread.name == ""
    bread.name = "Rye"
    bread.save()
    m.Note.objects.create(name="Tea", price="3", rank=4, folder=1, due="")      # title was NOT NULL: still works
    code, out = shop.cli("makemigrations", "--rename", "shop.Note.title=name")
    assert code == 0, out
    m = shop.phone(tmp_path / "phone")
    assert sorted(m.Note.objects.values_list("name", flat=True)) == ["Milk", "Rye", "Tea"]
    assert "title" not in migrations.columns("shop_note")


def test_makemigrations_without_a_schema_file(shop):
    """An app from Mobix 0.8: nothing was remembered, but the database here still has the old column."""
    shop.cli("migrate")
    shop.models(V2)
    code, out = shop.cli("makemigrations")
    assert code == 1 and "--rename shop.Note.title=name" in out and "--keep shop.Note.title" in out
    assert not (shop.path / "shop" / "migrations").exists()
    code, out = shop.cli("makemigrations", "--rename", "shop.Note.title=name")
    assert code == 0 and "0001_rename_title_to_name.py" in out
    text = (shop.path / "shop" / "migrations" / "0001_rename_title_to_name.py").read_text()
    assert 'migrations.RenameField("note", "title", "name"),' in text
    code, out = shop.cli("migrate")
    assert "Migrated shop.0001_rename_title_to_name" in out
    assert list(shop.path.glob("*.before-migrate"))
    assert "No changes" in shop.cli("makemigrations")[1]
    assert "[X] 0001" in shop.cli("showmigrations")[1]


def test_run_python_sees_old_columns(shop, tmp_path):
    fill(shop.phone(tmp_path / "phone"))
    shop.cli("makemigrations")
    shop.models(V1.replace("    price = db.CharField()\n    rank = db.IntegerField()\n", "    both = db.CharField()\n"))
    shop.cli("makemigrations", "--remove", "shop.Note.price", "--remove", "shop.Note.rank")
    f = next((shop.path / "shop" / "migrations").glob("0001*"))
    f.write_text("from mobix import migrations\nfrom shop.models import Note\n\n"
                 "def join():\n    for n in Note.objects.all():\n        n.both = f'{n.price}/{n.rank}'\n        n.save()\n\n"
                 + f.read_text().split("\n", 1)[1].replace("operations = [", "operations = [\n        migrations.RunPython(join),"))
    m = shop.phone(tmp_path / "phone")
    assert m.Note.objects.values_list("both", flat=True) == ["12/1", "cheap/2"]
    assert not {"price", "rank"} & set(migrations.columns("shop_note"))


def test_a_failing_migration_changes_nothing(shop, tmp_path):
    fill(shop.phone(tmp_path / "phone"))
    folder = shop.path / "shop" / "migrations"
    folder.mkdir()
    (folder / "0001_bad.py").write_text(
        "from mobix import migrations\ndef boom():\n    raise ValueError('no')\n"
        "class Migration(migrations.Migration):\n    operations = [migrations.RenameField('note', 'title', 'zzz'),"
        " migrations.RemoveField('note', 'price'), migrations.RunPython(boom)]\n")
    with pytest.raises(migrations.MigrationError, match="shop.0001_bad failed.*no"):
        shop.phone(tmp_path / "phone")
    con = sqlite3.connect(tmp_path / "phone" / "db.sqlite3")
    assert sorted(r[0] for r in con.execute("SELECT title FROM shop_note")) == ["Bread", "Milk"]
    con.close()
    # the app says so instead of a blank screen, and works again after the fix
    from mobix.app import MobixApp
    from .conftest import FakePage
    db.connection.use(str(tmp_path / "phone" / "db.sqlite3"))
    page = FakePage()
    app = MobixApp(page, show_errors=True)
    app.start()
    assert page.views[-1].data == "mobix-error"
    (folder / "0001_bad.py").unlink()
    app.retry("(start)")
    assert app.broken is None and getattr(page.views[-1], "data", None) != "mobix-error"


def test_removing_a_field_without_a_migration_does_not_break_saving(shop, tmp_path):
    fill(shop.phone(tmp_path / "phone"))
    shop.models(V1.replace("    rank = db.IntegerField()\n", ""))
    m = shop.phone(tmp_path / "phone")
    m.Note.objects.create(title="New", folder=1)       # 0.8 raised IntegrityError: NOT NULL ... rank
    assert db.connection.execute("SELECT rank FROM shop_note WHERE title='Milk'").fetchone()[0] == 1
    assert m.Line.objects.count() == 2


def test_null_true_later(memory_db):
    ns = {"__name__": "models"}
    exec("from mobix import db\nclass Thing(db.Model):\n    n = db.IntegerField()\n", ns)
    db.migrate([ns["Thing"]])
    ns["Thing"].objects.create(n=1)
    exec("from mobix import db\nclass Thing(db.Model):\n    n = db.IntegerField(null=True)\n", ns)
    assert db.migrate([ns["Thing"]]) == ["thing.n may be empty now"]
    ns["Thing"].objects.create(n=None)
    assert ns["Thing"].objects.count() == 2
    db.registry.pop("thing")


def test_required_foreign_key_added_to_a_table_with_rows(shop, tmp_path):
    fill(shop.phone(tmp_path / "phone"))
    shop.models(V1.replace("class Line(db.Model):\n", "class Line(db.Model):\n    extra = db.ForeignKey(Folder)\n"))
    m = shop.phone(tmp_path / "phone")
    assert m.Line.objects.first().extra is None


def test_build_warns_about_a_lost_field(shop, monkeypatch):
    from mobix import build_native
    monkeypatch.setattr(build_native, "build_native", lambda *a, **k: [])
    assert "needs a migration" not in shop.cli("build", "apk")[1]
    assert json.loads((shop.path / "mobix-schema.json").read_text())["tables"]["shop_note"]["columns"]["title"]
    shop.models(V2)
    out = shop.cli("build", "apk")[1]
    assert "needs a migration" in out and "shop.Note.title is gone" in out
    assert "title" in (shop.path / "mobix-schema.json").read_text()     # still remembered


def test_the_apk_carries_migrations_but_not_the_database(shop):
    import zipfile

    from mobix.build_native import stage_app
    shop.cli("migrate")
    shop.models(V2)
    shop.cli("makemigrations", "--rename", "shop.Note.title=name")
    shop.cli("migrate")
    shop._fresh()
    out = shop.path / "app.zip"
    client = shop.path / "build" / "c"
    import mobix.build_native as bn
    bn_install = bn.install_packages
    bn.install_packages = lambda work, deps: work.mkdir(parents=True, exist_ok=True)
    try:
        stage_app(shop.path, client, out=out)
    finally:
        bn.install_packages = bn_install
    names = zipfile.ZipFile(out).namelist()
    assert "shop/migrations/0001_rename_title_to_name.py" in names and "mobix/migrations.py" in names
    assert not [n for n in names if "sqlite3" in n or "mobix-schema" in n]


def test_a_migration_written_by_hand_is_not_asked_about(shop):
    """RunPython plus RemoveField, as in the docs: makemigrations and build know that the fields are taken care of."""
    shop.cli("makemigrations")                                           # mobix-schema.json of V1
    shop.models(V1.replace('title = db.CharField(max_length=200, db_index=True)', 'name = db.CharField(max_length=200)')
                  .replace("    rank = db.IntegerField()\n", "").replace("price = db.CharField()", "price = db.IntegerField()")
                  .replace("folder = db.ForeignKey(Folder)", "box = db.ForeignKey(Folder)")
                + "\nclass Tag(db.Model):\n    text = db.CharField()\n")
    code, out = shop.cli("makemigrations", "--empty", "shop", "--name", "mine")
    assert code == 0, out
    (shop.path / "shop" / "migrations" / "0001_mine.py").write_text(
        "from mobix import migrations as m\n\nclass Migration(m.Migration):\n    operations = [\n"
        "        m.RunPython(lambda: None), m.RenameField('note', 'title', 'name'), m.RemoveField('note', 'rank'),\n"
        "        m.AlterField('note', 'price'), m.RenameField('note', 'folder', 'box')]\n")
    code, out = shop.cli("makemigrations")
    assert code == 0 and "No changes" in out, out
    shop.models((shop.path / "shop" / "models.py").read_text().replace("    due = db.CharField()\n", ""))
    code, out = shop.cli("makemigrations")
    assert code == 1 and "--remove shop.Note.due" in out and "rank" not in out, out
