# Mobix

**Build beautiful Android apps in Python, the Django way.**

Developed by **Xudoyberdi Egamberdiyev** (also written Xudayberdi Egamberdiyev, GitHub [@xudikk](https://github.com/xudikk)). About the author: [neocoder.uz/about.html](https://neocoder.uz/about.html).
Routing, models, ready-made themes, animations and components, a live phone preview and a one-command APK, out of the box. Flutter draws every pixel.

```bash
python -m pip install mobix
python -m mobix new mysite           # like django-admin startproject (or: --template shop|chat|finance|news)
cd mysite
python manage.py runserver           # phone preview window + admin at http://127.0.0.1:8000/admin/
python manage.py createsuperuser     # an account for the admin
python manage.py startapp blog       # like Django: admin.py, apps.py, models.py, tests.py, urls.py, views.py
python manage.py runserver --phone   # also on your real phone over Wi-Fi (scan the QR code); --usb for the cable
python -m mobix build apk            # APKs to install: dist/mysite-0.1.0-arm64-v8a.apk …
python -m mobix build aab            # Google Play bundle: dist/mysite-0.1.0.aab
```

`python -m mobix <command>`, `python manage.py <command>` (inside a project) and the short `mobix <command>` are the same thing. The first two also work where Windows blocks `.exe` files: [see below](#when-windows-blocks-exe-files).

**Documentation: [xudikk.github.io/mobix](https://xudikk.github.io/mobix/)**: [First app in 15 minutes](https://xudikk.github.io/mobix/first-app/) · [Themes](https://xudikk.github.io/mobix/design/themes/) · [Components](https://xudikk.github.io/mobix/design/components/) · [Motion](https://xudikk.github.io/mobix/design/motion/) · [Templates](https://xudikk.github.io/mobix/templates/) · [Guide](https://xudikk.github.io/mobix/guide/project/). Runnable examples: [`examples/books`](https://github.com/xudikk/mobix/tree/main/examples/books) (the tutorial) and [`examples/gallery`](https://github.com/xudikk/mobix/tree/main/examples/gallery) (every component), [`examples/places`](https://github.com/xudikk/mobix/tree/main/examples/places) (camera, location, notifications, map page and video).

<p>
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-shop.png" width="200" alt="Shop template, clean theme">
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-finance-glass-dark.png" width="200" alt="Finance template, glass theme, dark">
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-chat-soft.png" width="200" alt="Chat template, soft theme">
  <img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/phone-news-dark.png" width="200" alt="News template, dark">
</p>

*Real screenshots of `mobix runserver`: the shop (clean theme), finance (glass, dark), chat (soft) and news (clean, dark) templates, exactly as `mobix new` makes them. The preview is a phone, not a box: rounded body, status bar with the clock, camera cut-out and gesture bar, at the device's real size. Save a file and the screen updates in place, no rebuild, no restart.*

> **Status: alpha (0.10).** The core works and is tested; the API may still change. See [What works today](#what-works-today).

---

## Why Mobix

If you know Django you already know Mobix. A project is a folder of plain Python files with familiar names, and every piece you need to ship a real app is included:

| You need                 | Mobix gives you                                                          |
|--------------------------|--------------------------------------------------------------------------|
| Screens and navigation   | `urls.py` with `path("notes/<int:pk>/", views.detail, name="detail")`, `include()`, `app_name` |
| Data that survives       | `models.py` with a small ORM over SQLite; tables are created for you     |
| Changing models later    | `makemigrations`: rename, remove or convert a field, and people keep their data when they update |
| Accounts                 | `mobix.auth`: sign up, log in, log out, `@login_required`, sessions      |
| Forms                    | `mobix.forms`: validation with errors under each field, `ModelForm`      |
| An admin website         | `mobix.admin`: in your browser, with a sidebar of your apps and models, dashboard, search, filters, add, edit, delete, light and dark themes, works on small screens; staff only |
| Safe defaults            | scrypt password hashes, login throttling, parameterised SQL, `mobix check` |
| Talking to a server      | `mobix.http`: HTTPS/JSON client; `request.background()` keeps the UI smooth |
| Sync, offline too        | `@sync.register("notes/")` on a model: it stays in step with a Django REST server, and works without internet; `SYNC_BACKGROUND = True` also while the app is closed (new, see [Not yet](#what-works-today)) |
| Push from your server    | `mobix.push` in the app, `mobix.contrib.push` on Django: `send(user, "Order ready", route="/orders/4")` (new, see [Not yet](#what-works-today)) |
| The phone itself         | `request.take_photo()`, `pick_image()`, `pick_file()`, `get_location()`, `notify(..., at=...)` |
| Web pages and video      | `ui.WebView(url)`, `ui.Video(src)`: the phone's own web view and player, no extra engine in the APK |
| Live updates             | `mobix.realtime`: a WebSocket client that reconnects by itself; `room.listen(request, ...)` redraws the screen on each message (`mobix realtime` for a test server) |
| Small saved settings     | `mobix.storage`: `storage.set("theme", "dark")`, kept across restarts     |
| A modern look            | `THEME = "clean"` (or `material`, `soft`, `glass`): colours, fonts (Inter, Manrope), corners, shadows, light/dark, in one line |
| Motion                   | screens slide, fade or zoom in; cards fade up one by one (`ui.Stagger`), shrink under the finger (`ui.Pressable`); skeletons while loading; `ui.Hero` |
| Ready components         | `ui.Carousel`, `ui.Promo`, `ui.ListItem`, `ui.StatCard`, `ui.LineChart`, `ui.BarChart`, `ui.Donut`, `ui.ProfileHeader`, `ui.SettingsGroup`, `ui.Empty`… |
| Bottom tabs              | `Screen(tabs=[Tab("Notes", "/", "list"), …])`: an animated pill bar     |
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

Every command also runs as `python manage.py <command>` inside a project, and as the short `mobix <command>`.

| Command                    | What it does                                                                      |
|----------------------------|-----------------------------------------------------------------------------------|
| `python -m mobix new <name> [--template t] [--id com.x.app]` | Create a working project from a template (`blank` by default) |
| `python -m mobix templates`          | List templates: blank, notes, todo, crud, shop, chat                             |
| `python -m mobix startapp <name>`    | Add an app like Django's (admin.py, apps.py, models.py, tests.py, urls.py, views.py), added to INSTALLED_APPS and the project's urls.py |
| `python -m mobix runserver`          | Live preview in a phone-shaped window, plus the admin website. `--phone` (Wi-Fi), `--usb` (cable), `--device pixel7/iphone15/small/fold`, `--no-frame`, `--web` (in a browser window), `--no-admin` |
| `python -m mobix admin`              | Only the admin website: http://127.0.0.1:8000/admin/ (`--port`)                  |
| `python -m mobix makemigrations`     | Write a migration for fields you renamed, removed or changed; `mobix showmigrations` lists them |
| `python -m mobix migrate`            | Create or update database tables (also happens automatically on start)           |
| `python -m mobix build apk`          | APKs to install on phones, one small file per CPU type. After a Python-only change it rebuilds in seconds. `--install` puts it on the phone on the USB cable and opens it. `--universal` for one file, `--arch` to choose CPUs, `--clean` to start over |
| `python -m mobix build aab`          | Android App Bundle to upload to Google Play (Play sends each phone only its part) |
| `python -m mobix sign`               | Create your upload key once (you type the password); builds are signed from then on |
| `python -m mobix realtime`           | A WebSocket relay to try live messages with (development only, `--port`)        |
| `python -m mobix createsuperuser`    | Create a staff account for the admin, like Django: the password shows as `*`, a weak one gets a warning you can skip |
| `python -m mobix test [app]`         | Run the apps' `tests.py` (unittest), each test with a fresh in-memory database    |
| `python -m mobix shell`              | A Python shell with your models loaded                                            |
| `python -m mobix check`              | Security and release checklist (app id, signing key, secrets in code, risky permissions) |
| `python -m mobix doctor`             | Check what building needs                                                         |


## Templates

```bash
python -m mobix new myapp             # blank: home, profile and settings with theme switches
python -m mobix new myshop --template shop  # a store that looks finished from the first minute
python -m mobix new money -t finance --theme soft --color teal  # any template in any look
python -m mobix templates             # see them all
```

| Template | What you get | Look |
|---|---|---|
| `blank` (default) | Home with a welcome banner, profile, settings with light/dark, language and a live theme picker | clean, indigo |
| `shop` | Search, banner carousel, category chips, product grid, product page with a flying picture, cart with steppers, checkout (login required), orders, profile | clean, orange |
| `chat` | Online contacts, chats with unread badges, chat bubbles, typing dots, replies from your server (`CHAT_API_URL`) or a demo bot | soft, blue |
| `finance` | Balance card, quick actions, weekly spending chart, donut by category, budgets with progress bars, transactions, add an expense | glass, violet |
| `news` | Top stories carousel, topics, article page, bookmarks; the feed loads with a skeleton (`ui.Deferred`) | clean, rose |
| `notes` | Notes with a detail screen | soft, amber |
| `todo` | Tasks with priorities and All / Active / Done tabs | clean, teal |
| `crud` | A contacts book: list, search, create, edit, delete with a ModelForm | material, indigo |

Every template is English with Uzbek and Russian translations, works in light and dark mode, and is tested on every push. Pictures are drawn (`ui.Cover`) until you add real photos.

## Several apps in one project

Like Django, a bigger project is split into apps:

```bash
python manage.py startapp products
```

This creates `products/` with `admin.py`, `apps.py`, `models.py`, `tests.py`, `urls.py` and `views.py`, adds `"products"` to `INSTALLED_APPS` and `path("products/", include("products.urls"))` to the project's `urls.py`. App tables are named after the app (`products_product`), route names get the app's namespace (`request.navigate("products:index")`), and hot reload sees edits inside apps too. Like Django, Mobix imports each app's `admin.py`, and an `AppConfig.ready()` in `apps.py` runs at start.

## The phone preview

`mobix runserver` opens a frameless, transparent window shaped like a phone: rounded body, status bar with a live clock, signal, Wi-Fi and battery, a punch-hole camera or Dynamic Island, and the gesture bar. The screen has the device's real size in logical pixels (Pixel 7: 412×915, iPhone 15: 393×852). Esc works as Android Back, the status bar drags the window, and the small × on the frame closes it.

```bash
python -m mobix runserver --device iphone15  # pixel7 (default), iphone15, small, fold
python -m mobix runserver --no-frame  # a plain window
```

Set `PREVIEW_DEVICE` in `settings.py` to make a device your default. On a small screen the preview window scales the phone down to fit the screen's height; **Ctrl +**, **Ctrl −** and **Ctrl 0** zoom it, and Mobix remembers the size (`MOBIX_PREVIEW_ZOOM=0.8` sets it by hand).

**It moves like a phone.** The phone body is drawn once and stays. Opening a screen slides it in from the right while the one below moves a little to the left, like Android; Back slides it out and the screen underneath is exactly as you left it (scroll position, typed text). Switching tabs, `request.refresh()` and hot reload redraw the screen in place: nothing closes and opens again. In the built app the same rule holds: a refresh changes the page that is already open instead of pushing a new one.

## On your real phone, over Wi-Fi

```bash
python -m mobix runserver --phone  # over Wi-Fi: scan the QR code
python -m mobix runserver --usb  # over the USB cable: no Wi-Fi, no firewall, opens by itself
```

**`--phone`** prints a QR code and an address like `http://192.168.1.20:8550/k3m9qxa2fd`. Scan it with the phone's camera (phone and computer on the same Wi-Fi): a page opens with **Open the app** and, for the first time, **Install Mobix Preview**. The app runs on the phone at its real size, with real touch and the real keyboard, drawn by the same client as your APK. The phone-shaped window opens on the computer as well, every save reloads both, and no APK of your app is built. When you stop `runserver` the phone waits, and it opens the app again by itself when the server is back. The code after the `/` belongs to the project and stays the same (`--new-code` makes a new one); without it nobody else on the Wi-Fi gets in. Pictures from `assets/` are sent to the phone when it asks for them. `--no-window` serves phones only.

**`--usb`** needs USB debugging on the phone (Settings → About phone → tap Build number 7 times, then Developer options → USB debugging) and Android's `adb`, which `mobix build apk` has already installed. Mobix installs Mobix Preview, opens the app on the phone and connects it through the cable.

**If the phone can't connect**, both sides say why. Most often it is one of these:

- *Windows Firewall.* Mobix looks at its rules, and asks before it opens the port for your own network (Windows then asks you to confirm). Answering no prints the command to do it by hand.
- *Another network.* The phone is on mobile data, a guest Wi-Fi or a VPN. The phone shows both addresses when they don't match.
- *A router that keeps devices apart* (offices, cafés, hotels): use `--usb`.
- *"App not installed"* when updating Mobix Preview from 0.7.3 or older: remove the old one from the phone once. From 0.8.0 on, updates install over it.

The browser version of the old renderer is still there for a phone without Mobix Preview: `pip install "mobix[flet]"` and `mobix runserver --web --phone`.

## When Windows blocks .exe files

Smart App Control in Windows 11, and the app rules of some companies and schools, stop programs without a signature. The small `.exe` files that `pip` makes have none (`mobix.exe`, and `django-admin.exe` or `pip.exe` just the same), and neither has Mobix's own preview window. You don't need to turn the protection off:

- **Start everything through Python**, which is signed:

  ```bash
  python -m pip install mobix
  python -m mobix new mysite
  cd mysite
  python manage.py runserver
  ```

  Django has the same way around `django-admin.exe`: `python -m django startproject mysite`.
- **The preview opens by itself in an app window of Microsoft Edge** (or Chrome) when Windows blocks Mobix's own window. `runserver` says so in one line. It is the same Flutter client with the same live reload, taps and keyboard; it can't stay on top of other windows. The page is served only to this computer, with a key that works once.

The browser window also opens on a Mac or Linux computer when Mobix's own window is missing or doesn't start, and `python manage.py runserver --web` asks for it. The first time, Mobix downloads that preview (7 MB) from its GitHub release.

## Design: themes, motion and components

Apps made with Mobix look modern from the first screen. One line in `settings.py` picks the look of the whole app:

```python
THEME = "clean"          # "clean" (default), "material", "soft" or "glass"
THEME_COLOR = "indigo"   # indigo, violet, blue, sky, teal, emerald, amber, orange, rose, pink, slate… or "#0ea5e9"
THEME_MODE = "system"    # "light", "dark" or "system"; users can switch in the app
# FONT = "Inter"         # or "Manrope", "system", or your own file in assets/fonts
# TRANSITION = "slide"   # "slide", "fade", "zoom", "material" or "none"
```

<img src="https://raw.githubusercontent.com/xudikk/mobix/main/docs/themes.png" width="100%" alt="The shop template in the clean, material, soft and glass themes">

| Theme | Feels like |
|---|---|
| `clean` | Calm and minimal: white cards with a hairline border, Inter, an animated pill tab bar, screens slide in |
| `material` | Google's Material 3 as Flutter draws it, colours from `THEME_COLOR` |
| `soft` | Rounder, a pastel gradient background, gentle coloured shadows, Manrope headings, a floating tab bar |
| `glass` | Frosted cards over a deep gradient and a light accent glow. The most striking one; the glow stays subtle on purpose |

Every theme has a light and a dark side. `ui.ThemeModeSwitch(request)` lets users pick light, dark or auto (remembered on the phone), `ui.LanguageSwitch(request)` switches the language, and `ui.ThemePicker(request)` tries all four themes live while you design. Fonts are bundled (Inter and Manrope, SIL Open Font License) and go into the APK with your assets.

**Components that follow the theme.** Plain Python functions, so they mix with every Flutter widget:

```python
from mobix import Screen, Tab, ui

TABS = [Tab("Home", "/", "home"), Tab("Stats", "/stats", "insights"), Tab("Profile", "/profile", "person")]

def home(request):
    return Screen(appbar=False, tabs=TABS, body=ui.Stagger([          # each card fades up after the one before
        ui.Header("Discover", "Good evening", trailing=[ui.IconAction("notifications", badge=2)]),
        ui.SearchField("Search products"),
        ui.Carousel([ui.Promo("Summer sale", "-30% on audio", "Shop now", icon="headphones"),
                     ui.Promo("Free delivery", "On orders over $50", colors=["#10B981", "#0D9488"])]),
        ui.Section("Spending", "See all", lambda e: request.navigate("stats")),
        ui.Surface(ui.LineChart([12, 18, 9, 24, 30, 21, 35], labels=list("MTWTFSS"))),
        ui.Row([ui.StatCard("Income", "$2,750", "+12%", "south_west"),
                ui.StatCard("Spent", "$370", "-4%", "north_east")]),
        ui.ListItem("Coffee", "Food · 09:30", icon="restaurant", trailing="-$4.50"),
    ]))
```

| Group | Components |
|---|---|
| Layout and cards | `Surface` (the theme's card; `on_click` makes it pressable), `Section`, `Header`, `Grid`, `HorizontalList` |
| Content | `ListItem`, `StatCard`, `Promo`, `Carousel`, `Cover` (a picture or a drawn gradient), `Avatar`, `Tag`, `IconBadge`, `Rating`, `Progress`, `Heading` |
| Input | `Button` (primary, tonal, outline, ghost), `SearchField`, `ChipBar`, `Segmented`, `Stepper`, `IconAction` |
| Charts | `LineChart`, `BarChart`, `Donut`, `Sparkline` (drawn by Flutter's canvas, no extra packages in the APK) |
| Pages | `ProfileHeader`, `SettingsGroup` + `SettingsItem`, `ThemeModeSwitch`, `LanguageSwitch`, `ThemePicker`, `Empty` (an illustrated empty state with a button) |
| Motion | `Appear`, `Stagger`, `Pressable`, `Skeleton`, `SkeletonList`, `SkeletonCard`, `Deferred` (skeleton, then content once loading ends), `Hero` |
| Icons | `ui.icon("home")` gives the Material icon in the theme's style (rounded, outlined…); `Tab("Home", "/", "home")` fills it in when active |

**Motion, without thinking about it.** Screens come in with the theme's transition (slide, fade or zoom) in the preview and on the phone. `ui.Appear` and `ui.Stagger` play when a screen opens and not when it is refreshed, so adding to a cart doesn't make the list dance again. `MOTION = False` in settings turns entrance animations off.

## API in one page

**Views** take a `request` (plus URL parameters) and return a `Screen`, a list of controls, or a raw `ft.View`.

```python
Screen(title="", body=[...], subtitle="", actions=[...], fab=None, navigation_bar=None,
       drawer=None, scroll=True, padding=16, spacing=12, appbar=True, tabs=[...], background=None)

request.navigate("note-detail", pk=3)   # by name, or request.navigate("/about"); slides in
request.navigate("home", replace=True)  # clear the back stack (no slide, like after login)
request.back(refresh=True)              # go back and redraw the previous screen in place
request.refresh()                       # redraw this screen in place (after changing data)
request.refresh(tab="done")             # ...with a new ?query: small screen state lives in the URL
request.toast("Saved")                  # short message at the bottom
request.params, request.query           # URL params and ?query
request.pick_date(on_pick)              # the calendar; on_pick gets a datetime.date (pick_time: the clock)
request.open_url("https://…")           # also mailto:, tel:, sms:, geo:
request.share("text"); request.copy("text"); request.haptic("light")
```

**UI**: `mobix.ui` is a Flutter widget set with Flet's Python API, drawn by Mobix's own client (`ui.Text`, `ui.Column`, `ui.Row`, `ui.TextField`, `ui.ListTile`, `ui.Checkbox`, `ui.FilledButton`, `ui.Icons`, `ui.Colors`, …; see [flet.dev/docs/controls](https://flet.dev/docs/controls)), plus Mobix's themed components (`ui.Surface`, `ui.ListItem`, `ui.Carousel`, `ui.LineChart`, `ui.Empty`… see [Design](#design-themes-motion-and-components)), `ui.Title` and `ui.Muted`.

A refresh sends only what changed, so the keyboard, the cursor and the scroll position stay. Give rows that can change places a `key=`.

**Models**: fields `CharField`, `TextField`, `IntegerField`, `FloatField`, `BooleanField`, `DateField`, `DateTimeField(auto_now_add=, auto_now=)`, `JSONField`, `ForeignKey(Model)`.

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

TABS = [Tab("Notes", "/", "checklist"), Tab("About", "/about", "info")]  # icon names or ui.Icons; labels translated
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
- **The app's own connection**: Python and the Flutter client talk over a local socket, and a client must show a random pairing code first. In an APK the code is made on the phone at every launch, so another app on the same phone can't connect to your app's Python and read or drive its screens. `runserver --phone` prints its code in the address and QR code. Messages from a client are limited to 8 MB, and Mobix Preview can fetch pictures only from the project's `assets/` folder and the files the app itself keeps (`media/`).
- **Signing keys** stay outside the project; passwords are never written or printed.
- **`mobix check`** flags placeholder app ids, a missing upload key, secrets in code (anything in an APK can be read) and permissions Google Play asks you to justify.

## How it works

```
 your Python  ──►  Mobix (routing, ORM, screens)  ──►  Mobix protocol  ──►  Mobix client (Flutter)
                   only what changed, MessagePack                         ├─ desktop window (runserver)
                                                                          ├─ Mobix Preview on a phone (runserver --phone)
                                                                          └─ Android APK (build)
 your models  ──►  admin website (runserver, mobix admin; stays on your computer)
```

* **Rendering: Mobix's own Flutter client.** Screens are Python objects with Flet's familiar API (`ui.Column`, `ui.Text`, …). Mobix keeps track of what you change and sends only that to its client over a small binary protocol; the client rebuilds only those widgets. Scrolling and animations run entirely in Flutter. The same client draws the desktop preview, Mobix Preview and the APK, so what you see while coding is what ships.
* **On the phone, Python runs inside the APK**: the official CPython Android build from python.org (PEP 738), started by a tiny C bridge. `mobix build apk` copies the client, Python, your project and the Mobix runtime into `build/mobix-native`, and runs the Flutter Android build. There is no Flet and no third-party packager in the way.
* **Three dependencies**: `watchdog` (live reload), `certifi` (HTTPS certificates) and `segno` (the QR code). Flet is an optional extra for the old renderer: `pip install "mobix[flet]"`, then `mobix build apk --flet`.
* **Live reload is in-process.** A file watcher re-imports your project's modules and redraws the screens that are open in place, keeping the back stack, in tens of milliseconds. An error shows as a red screen with the traceback; fix and save, and it comes back.
* **Why Flutter and not a Rust renderer?** Flutter's engine already draws at native speed and is what makes the apps look good; what was slow was the layer between Python and Flutter, and that is now Mobix's own. Rust is planned only for hot paths where it measurably helps (it also has to be cross-compiled for Android, so it has to earn its place).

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

The shop template, built both ways in CI and run in the same Android emulator (Pixel 6, Android 14, December 2026; [`native-apk.yml`](https://github.com/xudikk/mobix/blob/main/.github/workflows/native-apk.yml)):

| | Mobix 0.9 (own client; speed and memory measured with 0.7) | 0.6 (Flet) |
|---|---|---|
| `shop-…-arm64-v8a.apk` (phones) | **38.2 MB** | 57.5 MB |
| `shop-…-x86_64.apk` (emulators) | 39.7 MB | 59.5 MB |
| Memory of the running app (PSS) | **109 MB** | 164 MB |
| Start to first screen, later launches (median, two CI runs) | **3.6 s / 5.0 s** | 4.1 s / 6.9 s |
| First launch after install (two CI runs) | **3.8 s / 6.1 s** | 5.8 s / 7.8 s |
| Python packages installed with `pip install mobix` | **4** (mobix, watchdog, certifi, segno) | 55 |

What fills the arm64 APK (compressed): the Flutter engine ~11.8 MB, Mobix's client compiled for the phone ~6.5 MB, the Python interpreter ~5.9 MB and its OpenSSL and SQLite ~6.7 MB, the Python standard library ~4.7 MB, your app plus Mobix ~0.7 MB. Python is python.org's own Android build (3.14); it exists for 64-bit phones (arm64-v8a) and emulators (x86_64), not for old 32-bit phones. A Kotlin app is a few MB and a plain Flutter app about 10 MB: an embedded Python costs space.

The emulator in CI has no graphics card, so every start there is slow; on a phone both are faster (not measured on a real phone yet). Start-up is read from a screen recording of each launch, the same way for both; it changes with the speed of the CI computer, so two runs are shown. `mobix build aab` makes the Google Play bundle (about 29 MB for the Notes app).

## Build time

The **first build on a computer downloads the build tools once**: Flutter (a 35 MB git clone plus the Dart SDK, about 220 MB), the Android SDK, and Java 17 (about 200 MB), plus Gradle's packages. After that, a build where only your Python changed takes a few seconds: Mobix puts the new code into the last APK and signs it again. Android's SDK licenses are shown in the terminal the first time, for you to accept. The tools are kept in your home folder (`~/flutter/3.47.9`, `~/Android/sdk` or Android Studio's SDK, `~/java`, `~/.gradle`, and Python's Android build in `~/.mobix/python-android`) and shared by every Mobix project, so **later builds download nothing**. If you already have Flutter of the same version on your PATH, or the Android SDK in `ANDROID_HOME`, they are used as they are. `mobix doctor` shows what is already there.

Each project also keeps its last build in `build/mobix-native`, so the next `mobix build apk` only redoes what changed (about 10 seconds after an edit in CI) instead of building the whole Flutter app again. `mobix build apk --clean` throws that away and starts over. Before building, Mobix prints which tools it found and which it will download.

## Signing

```bash
python -m mobix sign  # once per app: asks for a password, makes ~/.mobix/keys/<APP_ID>.jks
python -m mobix build apk  # asks for the password, signs the release APK
```

The key lives in your home folder, not in the project, so it never ends up in git. The password is passed to the build tools only through their environment and is never written or printed. **Back up the `.jks` file**: Google Play accepts updates only with the same key. Without a key, `mobix build apk` uses a debug signature, which is fine for installing on your own phone. In CI, set `MOBIX_KEYSTORE` and `MOBIX_KEYSTORE_PASSWORD` from your secrets.

## What works today

Tested (`pytest`, more than 260 tests) and run for real:

- `mobix new` and `startapp` in Django's layout, `python manage.py` commands, every template's own `tests.py`, routing, navigation, the ORM and auto-migration
- `mobix runserver` in a real Flutter desktop window: navigation with sliding screens, tabs, refresh in place, and hot reload in ~30 ms
- every template in all four themes, light and dark, in the real preview window (the screenshots above); switching the theme, light/dark and the language live by clicking in the window
- `mobix runserver --phone` and `--usb`: Mobix Preview in an Android emulator, and two clients connected at once, like a phone and the window; the addresses and the firewall check on Windows (a real phone on a real Wi-Fi was not tested here)
- the APK with Mobix's own client and python.org's Python, built in CI and opened in an Android emulator, screen for screen like the Flet build
- the admin website: sign-in, search, filters, add, edit, delete, CSRF and Host checks, over real HTTP
- `mobix sign` key creation (password via environment only)
- sign up, log in, log out and password rules in the real preview window; throttling in tests
- `mobix build apk` and `mobix build aab`: built by the CI workflow on every push, with Flutter downloaded by Mobix itself ([`ci.yml`](https://github.com/xudikk/mobix/blob/main/.github/workflows/ci.yml), artifact `mobix-notes-sample`)
- renaming, removing and converting fields on databases of older versions, also when a version was skipped; an update of an installed app in the emulator
- in an Android emulator, on every push: location, the file picker, the camera app, a notification while the app is closed and a tap on it, a web page and a video to its end (no real phone yet)
- sync against a real Django REST Framework server with two phones, and against a server that breaks off, refuses and answers nonsense

Written, but not yet run on a phone or in an emulator: syncing while the app is closed (`SYNC_BACKGROUND`). Its Python side is tested in a process without a screen against a server that breaks off, refuses and is down; its Android side is only compiled. The same goes for push notifications from a server (`mobix.push`, `mobix.contrib.push`): tested from a real Django server to a Firebase played by the tests, never yet with Google's own.

Not yet: iOS.

## Roadmap

1. **0.1 – Prototype**: `new`, `runserver`, `build apk`, `sign`, ORM, routing.
2. **0.2 – Batteries**: `build aab`, smaller builds, forms, auth, admin, security checks.
3. **0.3 – Speed and building blocks**: faster ORM and start-up, transactions, bulk writes, indexes, HTTP client, storage, tabs, i18n.
4. **0.4 – Templates**: six project templates, `startapp`, phone-shaped preview, Material 3 defaults.
5. **0.5 – Feels like a phone**: screens slide in and out, refresh in place, `runserver --phone` over Wi-Fi, the admin as a website.
6. **0.6 – Design**: four themes with light and dark, bundled fonts, transitions and entrance animations, skeletons, 30+ themed components with charts, shop, chat, finance and news templates, a documentation site.
7. **0.7 – Own client**: Mobix draws with its own Flutter client and protocol instead of Flet, python.org's Python in the APK, Mobix Preview for phones, 4 packages instead of 55, smaller and lighter APKs.
8. **0.8 – Preview and speed**: `runserver --phone` that connects or says why not, `--usb`, a first build that survives a broken download, refreshes that send only what changed, tabs, date and time pickers, Markdown, share and open links.
9. **0.9 – Data and devices** (this): renaming and removing columns without losing data, camera, files, location and notifications, offline-first sync with a Django or REST backend, web pages and video in a screen, `build apk --install`.
10. **Later**: iOS, the browser preview on the own client; Rust only where profiling shows computation is the bottleneck.

## Compared with

- **Flet**: Mobix keeps Flet's Python widget API, so Flet code and docs carry over, but draws with its own client and builds with python.org's Python; it adds the project structure, routing, ORM, live in-place reload and the build/sign workflow. Mobix 0.6 and earlier ran on Flet, and `mobix[flet]` still can.
- **Kivy**: Mobix uses Flutter's native-looking widgets instead of its own canvas.
- **BeeWare / Briefcase**: native platform widgets; Mobix favours one Flutter UI everywhere and a Django-like layout.

## For AI assistants

[`llms.txt`](https://github.com/xudikk/mobix/blob/main/llms.txt) is a compact, complete description of the API for code-writing assistants.

## Contributing

```bash
git clone https://github.com/xudikk/mobix && cd mobix
python -m pip install -e ".[test]"
pytest
```

## Author

Mobix is developed by **Xudoyberdi Egamberdiyev** ([@xudikk](https://github.com/xudikk)).

MIT licensed.
