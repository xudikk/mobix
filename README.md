# Mobix

**Build Android apps in Python, the Django way.**

Developed by **Xudoyberdi Egamberdiyev**.
Routing, models, a live phone preview and a one-command APK, out of the box. Flutter draws every pixel.

```bash
pip install mobix
mobix new mysite                     # like django-admin startproject
cd mysite
python manage.py runserver           # phone preview window + admin at http://127.0.0.1:8000/admin/
python manage.py createsuperuser     # an account for the admin
python manage.py startapp blog       # like Django: admin.py, apps.py, models.py, tests.py, urls.py, views.py
python manage.py runserver --phone   # also on your real phone over Wi-Fi (scan the QR code)
mobix build apk                      # APKs to install: dist/mysite-0.1.0-arm64-v8a.apk …
mobix build aab                      # Google Play bundle: dist/mysite-0.1.0.aab
```

`mobix <command>` and `python manage.py <command>` are the same thing.

<p>
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-shop.png" width="200" alt="Shop template in the Mobix phone preview">
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-todo.png" width="200" alt="To-do template">
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-form.png" width="200" alt="A form built from a model">
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-chat-dark.png" width="200" alt="Chat template in dark mode">
</p>

*Real screenshots of `mobix runserver`: the shop, todo, crud and chat templates (the last in dark mode). The preview is a phone, not a box: rounded body, status bar with the clock, camera cut-out and gesture bar, at the device's real size. Save a file and the screen updates in place, no rebuild, no restart.*

> **Status: alpha (0.5).** The core works and is tested; the API may still change. See [What works today](#what-works-today).

---

## Why Mobix

If you know Django you already know Mobix. A project is a folder of plain Python files with familiar names, and every piece you need to ship a real app is included:

| You need                 | Mobix gives you                                                          |
|--------------------------|--------------------------------------------------------------------------|
| Screens and navigation   | `urls.py` with `path("notes/<int:pk>/", views.detail, name="detail")`, `include()`, `app_name` |
| Data that survives       | `models.py` with a small ORM over SQLite; tables are created for you     |
| Accounts                 | `mobix.auth`: sign up, log in, log out, `@login_required`, sessions      |
| Forms                    | `mobix.forms`: validation with errors under each field, `ModelForm`      |
| An admin website         | `mobix.admin`: in your browser, with a sidebar of your apps and models, dashboard, search, filters, add, edit, delete, light and dark themes, works on small screens; staff only |
| Safe defaults            | scrypt password hashes, login throttling, parameterised SQL, `mobix check` |
| Talking to a server      | `mobix.http`: HTTPS/JSON client; `request.background()` keeps the UI smooth |
| Small saved settings     | `mobix.storage`: `storage.set("theme", "dark")`, kept across restarts     |
| Bottom tabs              | `Screen(tabs=[Tab("Notes", "/", ui.Icons.LIST), …])`                     |
| Several languages        | `mobix.i18n`: `_("Notes")` + `locale/uz.json`, switch at runtime          |
| Fast feedback            | `mobix runserver`: a phone-shaped window that reloads in ~30 ms on save; `--phone` for your real phone over Wi-Fi |
| An app on your phone     | `mobix build apk`: one command, small per-CPU APKs, shrunk automatically |
| A Google Play upload     | `mobix build aab`: the bundle Play asks for                              |
| A Play Store–ready file  | `mobix sign` once, then every build is signed with your upload key       |
| Native look and speed    | Flutter renders the UI (Material 3, 60 fps), on the phone and in preview |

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

## Commands

Every command also runs as `python manage.py <command>` inside a project.

| Command                    | What it does                                                                      |
|----------------------------|-----------------------------------------------------------------------------------|
| `mobix new <name> [--template t] [--id com.x.app]` | Create a working project from a template (`blank` by default) |
| `mobix templates`          | List templates: blank, notes, todo, crud, shop, chat                             |
| `mobix startapp <name>`    | Add an app like Django's (admin.py, apps.py, models.py, tests.py, urls.py, views.py), added to INSTALLED_APPS and the project's urls.py |
| `mobix runserver`          | Live preview in a phone-shaped window, plus the admin website. `--phone` (Wi-Fi), `--device pixel7/iphone15/small/fold`, `--no-frame`, `--web`, `--no-admin` |
| `mobix admin`              | Only the admin website: http://127.0.0.1:8000/admin/ (`--port`)                  |
| `mobix migrate`            | Create or update database tables (also happens automatically on start)           |
| `mobix build apk`          | APKs to install on phones, one small file per CPU type. `--universal` for one file, `--arch` to choose CPUs, `--clean` to start over |
| `mobix build aab`          | Android App Bundle to upload to Google Play (Play sends each phone only its part) |
| `mobix sign`               | Create your upload key once (you type the password); builds are signed from then on |
| `mobix createsuperuser`    | Create a staff account for the admin, like Django: the password shows as `*`, a weak one gets a warning you can skip |
| `mobix test [app]`         | Run the apps' `tests.py` (unittest), each test with a fresh in-memory database    |
| `mobix shell`              | A Python shell with your models loaded                                            |
| `mobix check`              | Security and release checklist (app id, signing key, secrets in code, risky permissions) |
| `mobix doctor`             | Check what building needs                                                         |


## Templates

```bash
mobix new myapp                    # blank: home + settings tabs, accounts, admin website
mobix new myshop --template shop   # catalog, product page, cart, checkout, orders
mobix templates                    # see them all
```

| Template | What you get |
|---|---|
| `blank` (default) | Home and Settings tabs, language picker, accounts and the admin website turned on |
| `notes` | Notes with a detail screen |
| `todo` | Tasks with priorities and All / Active / Done tabs |
| `crud` | A contacts book: list, search, create, edit, delete with a ModelForm |
| `shop` | Categories, products, cart, checkout (login required), orders, sample data |
| `chat` | Chat bubbles, replies from your server (`CHAT_API_URL`) or a demo bot, in the background |

Every template is English with Uzbek and Russian translations, and each one is tested on every push.

## Several apps in one project

Like Django, a bigger project is split into apps:

```bash
python manage.py startapp products
```

This creates `products/` with `admin.py`, `apps.py`, `models.py`, `tests.py`, `urls.py` and `views.py`, adds `"products"` to `INSTALLED_APPS` and `path("products/", include("products.urls"))` to the project's `urls.py`. App tables are named after the app (`products_product`), route names get the app's namespace (`request.navigate("products:index")`), and hot reload sees edits inside apps too. Like Django, Mobix imports each app's `admin.py`, and an `AppConfig.ready()` in `apps.py` runs at start.

## The phone preview

`mobix runserver` opens a frameless, transparent window shaped like a phone: rounded body, status bar with a live clock, signal, Wi-Fi and battery, a punch-hole camera or Dynamic Island, and the gesture bar. The screen has the device's real size in logical pixels (Pixel 7: 412×915, iPhone 15: 393×852). Esc works as Android Back, the status bar drags the window, and the small × on the frame closes it.

```bash
mobix runserver --device iphone15    # pixel7 (default), iphone15, small, fold
mobix runserver --no-frame           # a plain window
```

Set `PREVIEW_DEVICE` in `settings.py` to make a device your default. On a small screen the preview window scales the phone down to fit the screen's height; **Ctrl +**, **Ctrl −** and **Ctrl 0** zoom it, and Mobix remembers the size (`MOBIX_PREVIEW_ZOOM=0.8` sets it by hand).

**It moves like a phone.** The phone body is drawn once and stays. Opening a screen slides it in from the right while the one below moves a little to the left, like Android; Back slides it out and the screen underneath is exactly as you left it (scroll position, typed text). Switching tabs, `request.refresh()` and hot reload redraw the screen in place: nothing closes and opens again. In the built app the same rule holds: a refresh changes the page that is already open instead of pushing a new one.

## On your real phone, over Wi-Fi

```bash
mobix runserver --phone
```

prints your computer's address and a QR code. Scan it with the phone's camera (phone and computer on the same Wi-Fi) and the app opens in the phone's browser, at the phone's real size, with real touch and the real keyboard. The phone-shaped window opens on the computer as well. Every save reloads both. In Chrome, **⋮ → Add to Home screen** gives it an icon and opens it full screen like an installed app. Nothing is installed and no APK is built. While it runs, anyone on the same Wi-Fi can open it, so use it on your own network. `--no-window` serves phones only.

## Look and feel

Apps use Material 3 out of the box: a color scheme from `THEME_COLOR`, rounded cards (20 px), filled rounded text fields, pill buttons, floating snack bars, rounded dialogs, a 72 px navigation bar and predictive back animations on Android. `THEME_MODE = "system"` follows the phone's light or dark mode. Switch the language with `ui.LanguagePicker(request)`.

## API in one page

**Views** take a `request` (plus URL parameters) and return a `Screen`, a list of controls, or a raw `ft.View`.

```python
Screen(title="", body=[...], actions=[...], fab=None, navigation_bar=None,
       drawer=None, scroll=True, padding=16, appbar=True, tabs=[...])

request.navigate("note-detail", pk=3)   # by name, or request.navigate("/about"); slides in
request.navigate("home", replace=True)  # clear the back stack (no slide, like after login)
request.back(refresh=True)              # go back and redraw the previous screen in place
request.refresh()                       # redraw this screen in place (after changing data)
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

Fast paths for real data:

```python
with db.atomic():                                   # one transaction: all or nothing, much faster
    for row in rows: Item.objects.create(**row)
Item.objects.bulk_create([Item(title=t) for t in titles])        # many rows at once
Item.objects.select_related("folder")              # loads every item.folder in one extra query
Item.objects.values_list("title", flat=True)       # plain values, no objects
price = db.FloatField(db_index=True)               # or class Meta: indexes = [("folder", "price")]
```

**More building blocks**

```python
from mobix import Tab, http, storage
from mobix.i18n import _

TABS = [Tab("Notes", "/", ui.Icons.CHECKLIST), Tab("About", "/about", ui.Icons.INFO_OUTLINE)]  # labels translated when drawn
return Screen(title=_("Notes"), tabs=TABS, body=[...])   # bottom navigation, tabs don't stack

api = http.Client("https://api.example.com", headers={"Authorization": f"Bearer {token}"})
request.background(lambda: api.get("/todos").json(), then=show_todos)  # network off the UI thread

storage.set("theme", "dark"); storage.get("theme", "system")
```

**Languages.** Mobix is English by default. Its own screens and the admin website (log in, sign up, account, admin, form errors, error screens) also come in **Uzbek (`uz`)** and **Russian (`ru`)**, and new projects ship `locale/uz.json` and `locale/ru.json` plus a language picker. Add your own strings to `locale/<code>.json` (`{"Notes": "Eslatmalar"}`); they override Mobix's. `i18n.activate("ru")` switches and remembers the language. Translations for more languages are welcome as pull requests to `mobix/locale/`. HTTPS certificates are verified (certifi is bundled into every APK); plain `http://` needs `allow_http=True`.

## Accounts, forms and admin

New projects come with them turned on:

```python
# mysite/settings.py
INSTALLED_APPS = ["mobix.admin", "mobix.auth", "notes"]
LOGIN_URL = "login"                 # where @login_required sends people (a route name or a URL)

# mysite/urls.py
urlpatterns = [..., path("accounts/", include("mobix.auth.urls"))]   # /accounts/login, /register, /account

# notes/admin.py
@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ["title", "done"]

admin.site.register(Tag)            # default options
```

**The admin is a website, not part of the app.** `python manage.py runserver` starts it next to the preview and prints its address, http://127.0.0.1:8000/admin/ (or run only `mobix admin`). Open it in your browser and sign in with an account from `python manage.py createsuperuser`. Models are grouped by app; every registered model gets a list with search, filters and pages, and add, edit and delete forms; users get a "new password" field and passwords are never shown. It works on the project's development database. Nothing of it goes into the APK and the phone app has no admin screens; if your app needs its own management screens, build them as normal Mobix screens.

`ModelAdmin` options: `list_display`, `search_fields`, `list_filter` (boolean and foreign key fields), `fields`, `exclude`, `readonly_fields`, `ordering`, `list_per_page`, `icon` (sidebar icon: `users`, `box`, `cart`, `receipt`, `note`, `tag`, `folder`, `chat`, `check`, `contacts`, `star`, `table`; guessed from the model name when left out). `admin.site.register()`, `admin.site.unregister()`, `admin.site.is_registered()` work as in Django.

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
- **Admin website**: listens on 127.0.0.1 only and refuses other Host headers (no DNS rebinding); active staff accounts only, with the same password checks and login limit; HttpOnly, SameSite=Strict session cookie of which only a hash is kept; a CSRF token and an Origin check on every form; a strict Content-Security-Policy with no scripts at all, X-Frame-Options DENY and no-store; tracebacks never reach the browser.
- **Signing keys** stay outside the project; passwords are never written or printed.
- **`mobix check`** flags placeholder app ids, a missing upload key, secrets in code (anything in an APK can be read) and permissions Google Play asks you to justify.

## How it works

```
 your Python  ──►  Mobix (routing, ORM, screens)  ──►  Flet protocol  ──►  Flutter engine
                                                                           ├─ desktop window (runserver)
                                                                           ├─ phone browser over Wi-Fi (runserver --phone)
                                                                           └─ Android APK (build)
 your models  ──►  admin website (runserver, mobix admin; stays on your computer)
```

* **Rendering: Flutter.** Mobix builds its screens from [Flet](https://flet.dev)'s Python bindings for Flutter widgets. The same Flutter engine draws the desktop preview and the phone app, so what you see while coding is what ships.
* **On the phone, Python runs inside the APK** (CPython embedded by Flet's build pipeline). `mobix build apk` copies your project and the Mobix runtime into `build/mobix-stage`, writes the build metadata from `settings.py` and runs the Flutter Android build.
* **Live reload is in-process.** A file watcher re-imports your project's modules and redraws the screens that are open in place, keeping the back stack, in tens of milliseconds. An error shows as a red screen with the traceback; fix and save, and it comes back.
* **Why not write a new renderer now?** Flutter already gives native-speed UI; the time goes into what Python mobile frameworks lack: Django-style structure and batteries. Rust is planned only for hot paths where it measurably helps (it also has to be cross-compiled for Android, so it has to earn its place).

## Speed

Measured with [`benchmarks/orm_bench.py`](https://github.com/xudikk/mobix/blob/main/benchmarks/orm_bench.py) (2,000 rows, SQLite, December 2026, a cloud computer; phones are slower, the ratios hold):

| Operation | 0.2 | 0.3 | |
|---|---|---|---|
| Write 2,000 rows, one `save()` each | 181 ms | 53 ms | 3.4× faster |
| …inside `db.atomic()` | – | 18.6 ms | 9.7× |
| …with `bulk_create()` | – | 9.2 ms | 19.7× |
| Read 2,000 rows | 10.6 ms | 6.9 ms | 1.5× |
| 200 filtered + sorted queries | 85.8 ms | 70.2 ms (29.2 ms with `db_index`) | 1.2× (2.9×) |
| `item.folder` on 2,000 rows | 36.7 ms | 5.0 ms with `select_related` | 7.3× |
| 2,000 `exists()` checks | 108 ms | 10.2 ms | 10.6× |
| `import mobix` | 440 ms | 45 ms | 9.8× |
| App start to first screen (import, load, migrate, draw) | 442 ms | 173 ms | 2.6× |

Where it came from: SQLite in WAL mode with `synchronous=NORMAL`, transactions, `executemany`, one-query relation loading, `SELECT 1 … LIMIT 1` for `exists()`, converting only the columns that need it, and loading Flutter widgets on first use instead of all ~400 at start. Rust was not needed for any of this: the time was in disk syncs and Python imports, not in computation. It will be used where measurements show computation is the bottleneck.

## App size

Measured on the generated Notes app (CI, December 2026):

| File | Size |
|---|---|
| `notes-…-arm64-v8a.apk` (modern phones) | **56.5 MB** |
| `notes-…-armeabi-v7a.apk` (old 32-bit phones) | 48.3 MB |
| `notes-….aab` (Google Play; each phone downloads only its part) | 72.0 MB |
| one universal APK for all CPUs (before Mobix's defaults) | 144.8 MB |

What fills the arm64 APK (compressed): the Flutter UI code compiled for the phone ~15 MB, the Flutter engine ~12 MB, the Python interpreter and its native modules ~17 MB (OpenSSL, SQLite, zstd, codecs…), the Python standard library ~4 MB, your app plus Mobix and Flet ~2 MB. A Kotlin app is a few MB and a plain Flutter app about 10 MB: an embedded Python costs space. Trimming the interpreter's unused native modules and a leaner Flutter shell are on the roadmap.

## Build time

The **first build on a computer downloads the build tools once**: Flutter (about 1 GB), the Android SDK (about 1 GB) and Java 17 (about 200 MB), plus Gradle's packages. On a slow connection that can take an hour. They are kept in your home folder (`~/flutter/<version>`, `~/Android/sdk` or Android Studio's SDK, `~/java`, `~/.gradle`) and shared by every Mobix project, so **later builds download nothing**. If you already have Flutter of the same version on your PATH, or the Android SDK in `ANDROID_HOME`, they are used as they are. `mobix doctor` shows what is already there.

Each project also keeps its last build in `build/mobix-stage/build`, so the next `mobix build apk` only redoes what changed instead of building the whole Flutter app again. `mobix build apk --clean` throws that away and starts over. Before building, Mobix prints which tools it found and which it will download.

## Signing

```bash
mobix sign          # once per app: asks for a password, makes ~/.mobix/keys/<APP_ID>.jks
mobix build apk     # asks for the password, signs the release APK
```

The key lives in your home folder, not in the project, so it never ends up in git. The password is passed to the build tools only through their environment and is never written or printed. **Back up the `.jks` file**: Google Play accepts updates only with the same key. Without a key, `mobix build apk` uses a debug signature, which is fine for installing on your own phone. In CI, set `MOBIX_KEYSTORE` and `MOBIX_KEYSTORE_PASSWORD` from your secrets.

## What works today

Tested (`pytest`, 75 tests) and run for real:

- `mobix new` and `startapp` in Django's layout, `python manage.py` commands, every template's own `tests.py`, routing, navigation, the ORM and auto-migration
- `mobix runserver` in a real Flutter desktop window: navigation with sliding screens, tabs, refresh in place, and hot reload in ~30 ms
- `mobix runserver --phone`: the app served over the network with the QR code; the desktop window connected to that server like a phone does (a phone's browser itself was not tested here)
- the admin website: sign-in, search, filters, add, edit, delete, CSRF and Host checks, over real HTTP
- `mobix sign` key creation (password via environment only)
- sign up, log in, log out and password rules in the real preview window; throttling in tests
- `mobix build apk` and `mobix build aab`: built by the CI workflow on every push ([`ci.yml`](https://github.com/xudikk/mobix/blob/main/.github/workflows/ci.yml), artifact `mobix-notes-sample`, sizes in the run summary)

Not yet: iOS, push notifications.

## Roadmap

1. **0.1 – Prototype**: `new`, `runserver`, `build apk`, `sign`, ORM, routing.
2. **0.2 – Batteries**: `build aab`, smaller builds, forms, auth, admin, security checks.
3. **0.3 – Speed and building blocks**: faster ORM and start-up, transactions, bulk writes, indexes, HTTP client, storage, tabs, i18n.
4. **0.4 – Templates and design**: six project templates, `startapp`, phone-shaped preview, Material 3 defaults.
5. **0.5 – Feels like a phone** (this): screens slide in and out, refresh in place, `runserver --phone` over Wi-Fi, the admin as a website.
6. **0.6 – Data**: real migrations (rename/remove columns), sync with a REST/Django backend, settings screen.
7. **0.7 – Smaller and faster**: trim the embedded Python's unused native modules, a leaner Flutter shell, Rust only where profiling shows computation is the bottleneck.
8. **0.8 – Devices**: a Mobix companion app for Android (runserver without the browser), push notifications, camera, location.

## Compared with

- **Flet**: Mobix is built on Flet's Flutter bindings and adds the project structure, routing, ORM, live in-place reload and the build/sign workflow.
- **Kivy**: Mobix uses Flutter's native-looking widgets instead of its own canvas.
- **BeeWare / Briefcase**: native platform widgets; Mobix favours one Flutter UI everywhere and a Django-like layout.

## For AI assistants

[`llms.txt`](https://github.com/xudikk/mobix/blob/main/llms.txt) is a compact, complete description of the API for code-writing assistants.

## Contributing

```bash
git clone https://github.com/xudikk/mobix && cd mobix
pip install -e ".[test]"
pytest
```

## Author

Mobix is developed by **Xudoyberdi Egamberdiyev** ([@xudikk](https://github.com/xudikk)).

MIT licensed.
