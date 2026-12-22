# Project and apps


## A project, the Django way

`mobix new mysite` makes the same layout as `django-admin startproject`, plus one app with screens:

```
mysite/
├── manage.py               # python manage.py runserver / startapp / createsuperuser / test / shell
├── mysite/
│   ├── __init__.py
│   ├── settings.py         # INSTALLED_APPS, DATABASES, LANGUAGE_CODE, APP_NAME, APP_ID...
│   └── urls.py             # path("", include("home.urls")), path("accounts/", include("mobix.auth.urls"))
├── home/                   # an app (mobix startapp home)
│   ├── __init__.py
│   ├── admin.py            # @admin.register(Model)
│   ├── apps.py             # class HomeConfig(AppConfig)
│   ├── models.py
│   ├── tests.py            # python manage.py test
│   ├── urls.py
│   └── views.py            # the screens
├── locale/                 # uz.json, ru.json: your translations
└── assets/                 # images; icon.png is the app icon
```

An app looks like a Django app. The views return screens instead of web pages:

```python
# notes/models.py
from mobix import db

class Note(db.Model):
    title = db.CharField(max_length=200)
    done = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
```

```python
# notes/views.py
from mobix import Screen, ui
from .models import Note

def index(request):
    field = ui.TextField(hint_text="What needs doing?", expand=True)

    def add(e):
        Note.objects.create(title=field.value)
        request.refresh()                      # run this view again and redraw it in place

    return Screen(
        title="Notes",
        body=[
            ui.Row([field, ui.IconButton(icon=ui.Icons.ADD, on_click=add)]),
            *[ui.ListTile(title=ui.Text(n.title),
                          on_click=lambda e, pk=n.pk: request.navigate("notes:detail", pk=pk))
              for n in Note.objects.order_by("-created")],
        ],
    )

def detail(request, pk):
    note = Note.objects.get(pk=pk)
    return Screen(title=note.title, body=[ui.Text(f"Created {note.created:%d %b %Y}")])
```

```python
# notes/urls.py
from mobix.urls import path
from . import views

app_name = "notes"
urlpatterns = [
    path("", views.index, name="index"),
    path("<int:pk>/", views.detail, name="detail"),
]
```

```python
# notes/admin.py
from mobix import admin
from .models import Note

@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ["title", "done", "created"]
    search_fields = ["title"]
    list_filter = ["done"]
```

```python
# mysite/urls.py
from mobix.urls import include, path

urlpatterns = [
    path("notes/", include("notes.urls")),
    path("accounts/", include("mobix.auth.urls")),   # login, register, account
]
```

```python
# mysite/settings.py (the parts you change most)
APP_NAME = "Notes"
APP_ID = "com.mycompany.notes"
INSTALLED_APPS = ["mobix.admin", "mobix.auth", "notes"]
DATABASES = {"default": {"ENGINE": "mobix.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
LANGUAGE_CODE = "en"
```

```python
# notes/tests.py
from mobix.test import TestCase
from .models import Note

class NoteTests(TestCase):
    def test_list(self):
        Note.objects.create(title="Milk")
        self.assertIn("Milk", self.open("notes:index").texts)
```

## Several apps in one project

Like Django, a bigger project is split into apps:

```bash
python manage.py startapp products
```

This creates `products/` with `admin.py`, `apps.py`, `models.py`, `tests.py`, `urls.py` and `views.py`, adds `"products"` to `INSTALLED_APPS` and `path("products/", include("products.urls"))` to the project's `urls.py`. App tables are named after the app (`products_product`), route names get the app's namespace (`request.navigate("products:index")`), and hot reload sees edits inside apps too. Like Django, Mobix imports each app's `admin.py`, and an `AppConfig.ready()` in `apps.py` runs at start.

## Commands

Every command also runs as `python manage.py <command>` inside a project.

| Command                    | What it does                                                                      |
|----------------------------|-----------------------------------------------------------------------------------|
| `python -m mobix new <name> [--template t] [--id com.x.app]` | Create a working project from a template (`blank` by default) |
| `python -m mobix templates`          | List templates: blank, notes, todo, crud, shop, chat                             |
| `python -m mobix startapp <name>`    | Add an app like Django's (admin.py, apps.py, models.py, tests.py, urls.py, views.py), added to INSTALLED_APPS and the project's urls.py |
| `python -m mobix runserver`          | Live preview in a phone-shaped window, plus the admin website. `--phone` (Wi-Fi), `--usb` (cable), `--device pixel7/iphone15/small/fold`, `--no-frame`, `--web`, `--no-admin` |
| `python -m mobix admin`              | Only the admin website: http://127.0.0.1:8000/admin/ (`--port`)                  |
| `python -m mobix makemigrations`     | Write a migration for fields you renamed, removed or changed ([guide](data.md#changing-models-later)); `showmigrations` lists them |
| `python -m mobix migrate`            | Create or update database tables (also happens automatically on start)           |
| `python -m mobix build apk`          | APKs to install on phones, one small file per CPU type. `--universal` for one file, `--arch` to choose CPUs, `--clean` to start over |
| `python -m mobix build aab`          | Android App Bundle to upload to Google Play (Play sends each phone only its part) |
| `python -m mobix sign`               | Create your upload key once (you type the password); builds are signed from then on |
| `python -m mobix createsuperuser`    | Create a staff account for the admin, like Django: the password shows as `*`, a weak one gets a warning you can skip |
| `python -m mobix test [app]`         | Run the apps' `tests.py` (unittest), each test with a fresh in-memory database    |
| `python -m mobix shell`              | A Python shell with your models loaded                                            |
| `python -m mobix check`              | Security and release checklist (app id, signing key, secrets in code, risky permissions) |
| `python -m mobix doctor`             | Check what building needs                                                         |
