# Mobix

**Build Android apps in Python, the Django way.**
Routing, models, a live phone preview and a one-command APK, out of the box. Flutter draws every pixel.

```bash
pip install git+https://github.com/xudikk/mobix   # PyPI release coming soon
mobix new notes
cd notes
mobix runserver        # phone-sized preview window, updates on every save
mobix build apk        # APKs to install: dist/notes-0.1.0-arm64-v8a.apk …
mobix build aab        # Google Play bundle: dist/notes-0.1.0.aab
```

<p>
  <img src="docs/preview-home.png" width="260" alt="The generated Notes app in the Mobix preview window">
  <img src="docs/preview-reload.png" width="260" alt="The same screen a moment after views.py was saved">
</p>

*Left: the app that `mobix new` generates, running in `mobix runserver`. Right: the same window a moment after `views.py` was edited and saved. No rebuild, no restart, same screen.*

> **Status: alpha (0.2).** The core works and is tested; the API may still change. See [What works today](#what-works-today).

---

## Why Mobix

If you know Django you already know Mobix. A project is a folder of plain Python files with familiar names, and every piece you need to ship a real app is included:

| You need                 | Mobix gives you                                                          |
|--------------------------|--------------------------------------------------------------------------|
| Screens and navigation   | `urls.py` with `path("/notes/<int:pk>", views.detail, name="note")`      |
| Data that survives       | `models.py` with a small ORM over SQLite; tables are created for you     |
| Accounts                 | `mobix.auth`: sign up, log in, log out, `@login_required`, sessions      |
| Forms                    | `mobix.forms`: validation with errors under each field, `ModelForm`      |
| An admin                 | `mobix.admin`: browse, search, add, edit, delete rows, staff only        |
| Safe defaults            | scrypt password hashes, login throttling, parameterised SQL, `mobix check` |
| Fast feedback            | `mobix runserver`: a phone-sized window that reloads in ~10 ms on save   |
| An app on your phone     | `mobix build apk`: one command, small per-CPU APKs, shrunk automatically |
| A Google Play upload     | `mobix build aab`: the bundle Play asks for                              |
| A Play Store–ready file  | `mobix sign` once, then every build is signed with your upload key       |
| Native look and speed    | Flutter renders the UI (Material 3, 60 fps), on the phone and in preview |

## A whole app in four files

```python
# models.py
from mobix import db

class Note(db.Model):
    title = db.CharField(max_length=200)
    done = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)
```

```python
# urls.py
from mobix import path
import views

urlpatterns = [
    path("/", views.home, name="home"),
    path("/notes/<int:pk>", views.note_detail, name="note-detail"),
]
```

```python
# views.py
from mobix import Screen, ui
from models import Note

def home(request):
    field = ui.TextField(hint_text="What needs doing?", expand=True)

    def add(e):
        Note.objects.create(title=field.value)
        request.refresh()                      # run this view again and redraw

    return Screen(
        title="Notes",
        body=[
            ui.Row([field, ui.IconButton(icon=ui.Icons.ADD, on_click=add)]),
            *[ui.ListTile(title=ui.Text(n.title),
                          on_click=lambda e, pk=n.pk: request.navigate("note-detail", pk=pk))
              for n in Note.objects.order_by("-created")],
        ],
    )

def note_detail(request, pk):
    note = Note.objects.get(pk=pk)
    return Screen(title=note.title, body=[ui.Text(f"Created {note.created:%d %b %Y}")])
```

```python
# settings.py
APP_NAME = "Notes"
APP_ID = "com.mycompany.notes"
VERSION = "1.0.0"
```

## Commands

| Command                    | What it does                                                                      |
|----------------------------|-----------------------------------------------------------------------------------|
| `mobix new <name> [--id com.x.app]` | Create a working project (a Notes app you can change)                     |
| `mobix runserver`          | Live preview in a phone-sized desktop window that stays on top. `--no-top`, `--web`, `--lan` |
| `mobix migrate`            | Create or update database tables (also happens automatically on start)           |
| `mobix build apk`          | APKs to install on phones, one small file per CPU type. `--universal` for one file, `--arch` to choose CPUs |
| `mobix build aab`          | Android App Bundle to upload to Google Play (Play sends each phone only its part) |
| `mobix sign`               | Create your upload key once (you type the password); builds are signed from then on |
| `mobix createsuperuser`    | Create a staff account for the admin (password typed by you, checked for strength) |
| `mobix check`              | Security and release checklist (app id, signing key, secrets in code, risky permissions) |
| `mobix doctor`             | Check what building needs                                                         |

`mobix runserver --lan` serves the app on your Wi-Fi so you can open it in your phone's browser while you code.

## Project layout

```
notes/
├── main.py        # entry point (calls mobix.run())
├── settings.py    # name, Android id, version, theme, permissions
├── urls.py        # every screen, by URL
├── views.py       # the screens
├── models.py      # your data
└── assets/        # images; icon.png is the app icon
```

## API in one page

**Views** take a `request` (plus URL parameters) and return a `Screen`, a list of controls, or a raw `ft.View`.

```python
Screen(title="", body=[...], actions=[...], fab=None, navigation_bar=None,
       drawer=None, scroll=True, padding=16, appbar=True)

request.navigate("note-detail", pk=3)   # by name, or request.navigate("/about")
request.navigate("home", replace=True)  # clear the back stack
request.back(refresh=True)              # go back and redraw the previous screen
request.refresh()                       # redraw this screen
request.toast("Saved")                  # short message at the bottom
request.params, request.query           # URL params and ?query
```

**UI**: `mobix.ui` is the full Flutter widget set as exposed by Flet (`ui.Text`, `ui.Column`, `ui.Row`, `ui.TextField`, `ui.ListTile`, `ui.Checkbox`, `ui.FilledButton`, `ui.Icons`, `ui.Colors`, …; see [flet.dev/docs/controls](https://flet.dev/docs/controls)), plus `ui.Title`, `ui.Muted` and `ui.Empty`.

**Models**: fields `CharField`, `TextField`, `IntegerField`, `FloatField`, `BooleanField`, `DateTimeField(auto_now_add=, auto_now=)`, `JSONField`, `ForeignKey(Model)`.

```python
Note.objects.create(title="x")
Note.objects.get(pk=1)                       # raises Note.DoesNotExist
Note.objects.filter(done=False, title__icontains="milk").order_by("-created")[:10]
Note.objects.exclude(done=True).count()
Note.objects.filter(done=True).update(done=False)
Note.objects.get_or_create(title="x")
note.save(); note.delete(); note.refresh_from_db()
```
Lookups: `exact`, `ne`, `gt`, `gte`, `lt`, `lte`, `contains`, `icontains`, `startswith`, `in`, `isnull`. New fields become new columns automatically; removing or renaming a column is not automatic yet.

## Accounts, forms and admin

New projects come with them turned on:

```python
# settings.py
INSTALLED_APPS = ["mobix.auth", "mobix.admin"]

# urls.py
from mobix import admin, auth, path
urlpatterns = [..., *auth.urls, *admin.urls]   # /login /register /account /admin

# models.py
admin.register(Note, list_display=["title", "done"], search_fields=["title"])
```

```python
from mobix import Screen, auth, forms, ui

@auth.login_required                       # not logged in -> login screen -> back here
def profile(request):
    return Screen(title=request.user.username)

class FeedbackForm(forms.Form):
    email = forms.EmailField()
    rating = forms.IntegerField(min_value=1, max_value=5)
    message = forms.TextField(required=False)

def feedback(request):
    form = FeedbackForm()
    def send(e):
        if form.is_valid():                # errors appear under the fields
            save(form.cleaned_data)
    return Screen(title="Feedback", body=[*form.controls, ui.FilledButton("Send", on_click=send)])
```

`forms.model_form(Note, fields=[...])` or `class NoteForm(forms.ModelForm)` builds a form from a model, with `form.save()`.

## Security

- **Passwords**: salted scrypt hashes (OWASP parameters), checked in constant time. Weak, all-number and common passwords are refused.
- **Logins**: 5 wrong passwords for a username pause logins for 5 minutes. Unknown usernames take as long as known ones, so they can't be guessed by timing. A session lasts `SESSION_DAYS` and only a SHA-256 hash of its token is stored.
- **Database**: every value goes through SQLite parameters; field and table names come only from your models, so queries can't be injected.
- **Errors**: tracebacks show only in `runserver`; a built app shows a short message.
- **Redirects** after login only go to screens inside the app.
- **Signing keys** stay outside the project; passwords are never written or printed.
- **`mobix check`** flags placeholder app ids, a missing upload key, secrets in code (anything in an APK can be read) and permissions Google Play asks you to justify.

## How it works

```
 your Python  ──►  Mobix (routing, ORM, screens)  ──►  Flet protocol  ──►  Flutter engine
                                                                           ├─ desktop window (runserver)
                                                                           └─ Android APK (build)
```

* **Rendering: Flutter.** Mobix builds its screens from [Flet](https://flet.dev)'s Python bindings for Flutter widgets. The same Flutter engine draws the desktop preview and the phone app, so what you see while coding is what ships.
* **On the phone, Python runs inside the APK** (CPython embedded by Flet's build pipeline). `mobix build apk` copies your project and the Mobix runtime into `build/mobix-stage`, writes the build metadata from `settings.py` and runs the Flutter Android build.
* **Live reload is in-process.** A file watcher re-imports your project's modules and redraws the screens that are open, keeping the back stack, in a few milliseconds. An error shows as a red screen with the traceback; fix and save, and it comes back.
* **Why not write a new renderer now?** Flutter already gives native-speed UI; the time goes into what Python mobile frameworks lack: Django-style structure and batteries. Rust is planned only for hot paths where it measurably helps (it also has to be cross-compiled for Android, so it has to earn its place).

## Signing

```bash
mobix sign          # once per app: asks for a password, makes ~/.mobix/keys/<APP_ID>.jks
mobix build apk     # asks for the password, signs the release APK
```

The key lives in your home folder, not in the project, so it never ends up in git. The password is passed to the build tools only through their environment and is never written or printed. **Back up the `.jks` file**: Google Play accepts updates only with the same key. Without a key, `mobix build apk` uses a debug signature, which is fine for installing on your own phone. In CI, set `MOBIX_KEYSTORE` and `MOBIX_KEYSTORE_PASSWORD` from your secrets.

## What works today

Tested (`pytest`, 28 tests) and run for real:

- `mobix new`, the generated app, routing, navigation, the ORM and auto-migration
- `mobix runserver` in a real Flutter desktop window: adding notes, navigation, and hot reload in ~10 ms
- `mobix sign` key creation (password via environment only)
- sign up, log in, log out and password rules in the real preview window; admin and throttling in tests
- `mobix build apk` and `mobix build aab`: built by the CI workflow on every push (`.github/workflows/ci.yml`, artifact `mobix-notes-sample`, sizes in the run summary)

Not yet: iOS, push notifications.

## Roadmap

1. **0.1 – Prototype**: `new`, `runserver`, `build apk`, `sign`, ORM, routing.
2. **0.2 – Batteries** (this): `build aab`, smaller builds, forms, auth, admin, security checks. Next: i18n, settings screen.
3. **0.3 – Data**: real migrations (rename/remove), relations helpers, an on-device admin screen, sync to a REST/Django backend.
4. **0.4 – Speed**: Rust core for hot paths (query building, JSON, image work) via PyO3, measured before and after.
5. **0.5 – Devices**: phone companion app that shows `runserver` live over Wi-Fi, push notifications, camera, location.

## Compared with

- **Flet**: Mobix is built on Flet's Flutter bindings and adds the project structure, routing, ORM, live in-place reload and the build/sign workflow.
- **Kivy**: Mobix uses Flutter's native-looking widgets instead of its own canvas.
- **BeeWare / Briefcase**: native platform widgets; Mobix favours one Flutter UI everywhere and a Django-like layout.

## For AI assistants

[`llms.txt`](llms.txt) is a compact, complete description of the API for code-writing assistants.

## Contributing

```bash
git clone https://github.com/xudikk/mobix && cd mobix
pip install -e ".[test]"
pytest
```

MIT licensed.
