# Your first app in 15 minutes

We'll build **Books**: a reading list with a search box, a page for each book with a picture that flies in from the list, statistics with a chart, light and dark mode and an Uzbek translation. Then we'll build the APK.

<div class="grid" markdown>
![The list](img/tutorial-list.png){ width="24%" }
![A book](img/tutorial-detail.png){ width="24%" }
![Statistics](img/tutorial-stats.png){ width="24%" }
![Dark mode](img/tutorial-dark.png){ width="24%" }
</div>

These are real screenshots of the code below. The finished project is in [`examples/books`](https://github.com/xudikk/mobix/tree/main/examples/books).

## 1. Install and create the project (2 minutes)

You need Python 3.10 or newer.

```bash
python -m pip install mobix
python -m mobix new books
cd books
python manage.py startapp library
```

`mobix new` made a Django-style project (`manage.py`, `books/settings.py`, `books/urls.py`) with a `home` app. `startapp` added the `library` app and wired it into `INSTALLED_APPS` and `books/urls.py`. We'll make `library` the whole app, so replace `books/urls.py` with:

```python title="books/urls.py"
from mobix.urls import include, path

urlpatterns = [
    path("", include("library.urls")),
    path("accounts/", include("mobix.auth.urls")),
]
```

and remove `"home",` from `INSTALLED_APPS` in `books/settings.py` (you can delete the `home` folder too).

## 2. Start the live preview (1 minute)

```bash
python manage.py runserver
```

A phone-shaped window opens. Leave it open: every time you save a file it redraws in place, so you see each step below as soon as you save.

## 3. The model (1 minute)

```python title="library/models.py"
from mobix import db


class Book(db.Model):
    title = db.CharField(max_length=200)
    author = db.CharField(max_length=120)
    pages = db.IntegerField(default=0)
    read = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return self.title
```

The `library_book` table is created, and new columns added, when the app starts. (`makemigrations` is only for [renaming, removing or changing](guide/data.md#changing-models-later) a field later.)

## 4. The screens (6 minutes)

A view takes the `request` and returns a `Screen`. Mobix's components (`ui.Header`, `ui.ListItem`, `ui.Cover`…) follow the app's theme, so the screens look designed without any styling.

```python title="library/views.py"
from mobix import Screen, Tab, ui
from mobix.i18n import _

from .models import Book

TABS = [
    Tab("Books", "/", "menu_book"),
    Tab("Stats", "/stats/", "insights"),
    Tab("Settings", "/settings/", "settings"),
]


def cover(book, size):
    """The same picture in the list and on the book's page: ui.Hero flies it between them."""
    pic = ui.Cover("auto_stories", seed=book.title, height=size, radius=size * 0.25)
    return ui.Hero(f"book-{book.pk}", ui.Container(pic, width=size if size < 100 else None))


def book_list(request):
    query = request.query.get("q", "").lower()
    books = [b for b in Book.objects.all() if query in b.title.lower()]

    rows = [
        ui.ListItem(b.title, b.author, leading=cover(b, 52),
                    trailing=ui.Tag(_("Read"), "#16A34A") if b.read else None,
                    on_click=lambda e, pk=b.pk: request.navigate("library:detail", pk=pk))
        for b in books
    ]
    return Screen(appbar=False, tabs=TABS, fab=ui.FloatingActionButton(
        icon=ui.icon("add"), on_click=lambda e: request.navigate("library:add")), body=[
        ui.Header(_("My books"), _("{n} on the shelf", n=len(books))),
        ui.SearchField(_("Search books"), on_submit=lambda e: request.refresh(q=e.control.value)),
        *(ui.Stagger(rows) if rows else [ui.Empty(_("Tap + to add your first book."), "auto_stories",
                                                  title=_("No books yet"))]),
    ])


def add_book(request):
    title = ui.TextField(label=_("Title"), autofocus=True)
    author = ui.TextField(label=_("Author"))
    pages = ui.TextField(label=_("Pages"), keyboard_type=ui.KeyboardType.NUMBER)

    def save(e):
        if not (title.value or "").strip():
            title.error = _("Required")
            title.update()
            return
        Book.objects.create(title=title.value.strip(), author=(author.value or "").strip(),
                            pages=int(pages.value or 0))
        request.toast(_("Saved"))
        request.back(refresh=True)

    return Screen(title=_("New book"), body=[title, author, pages,
                                              ui.Button(_("Save"), save, icon="check", expand=True)])


def detail(request, pk):
    book = Book.objects.get(pk=pk)

    def toggle(e):
        book.read = not book.read
        book.save()
        request.refresh()

    return Screen(title="", body=ui.Stagger([
        cover(book, 220),
        ui.Heading(book.title),
        ui.Text(f"{book.author} · {book.pages} " + _("pages"), size=15, color=ui.Colors.OUTLINE),
        ui.Button(_("Mark as unread") if book.read else _("Mark as read"), toggle,
                  icon="undo" if book.read else "check", variant="tonal" if book.read else "primary",
                  expand=True),
    ]))


def stats(request):
    books = list(Book.objects.all())
    done = [b for b in books if b.read]
    return Screen(title=_("Stats"), tabs=TABS, body=ui.Stagger([
        ui.Row([ui.StatCard(_("Books"), str(len(books)), icon="menu_book"),
                ui.StatCard(_("Read"), str(len(done)), icon="check_circle", color="#16A34A")], spacing=12),
        ui.Surface(ui.Donut([(_("Read"), len(done)), (_("To read"), len(books) - len(done))],
                            center=f"{len(done)}/{len(books)}")),
        ui.Progress(len(done) / len(books) if books else 0, _("Reading goal")),
    ]))


def library_settings(request):
    return Screen(title=_("Settings"), tabs=TABS, body=[
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                          ui.Container(ui.LanguageSwitch(request), padding=10)], _("Appearance")),
    ])
```

A few things to notice:

- `Tab("Books", "/", "menu_book")` takes an icon **name**; the active tab fills it in and the pill bar slides between tabs.
- `ui.Stagger(rows)` makes the rows fade up one after another when the screen opens (not when it's refreshed).
- `request.refresh(q=...)` redraws the screen with a new query string; `request.query.get("q")` reads it back. That's how the search works without any global state.
- `ui.Cover(..., seed=book.title)` draws a picture from the title until you have real covers (`image="https://..."`).

## 5. The URLs (1 minute)

```python title="library/urls.py"
from mobix.urls import path

from . import views

app_name = "library"

urlpatterns = [
    path("", views.book_list, name="index"),
    path("add/", views.add_book, name="add"),
    path("book/<int:pk>/", views.detail, name="detail"),
    path("stats/", views.stats, name="stats"),
    path("settings/", views.library_settings, name="settings"),
]
```

Save, and the preview shows your list. Tap **+**, add a few books, open one, mark it read, look at **Stats**.

## 6. Change the look (1 minute)

Open `books/settings.py`:

```python title="books/settings.py"
THEME = "soft"          # try "glass" too
THEME_COLOR = "teal"
```

Save. The whole app (colours, fonts, corners, the tab bar, how screens open) changes at once. The switch on the **Settings** tab lets users pick light, dark or auto, and remembers it on the phone. See [Themes](design/themes.md).

## 7. Translate it (2 minutes)

Every `_("…")` is a translatable string. Mobix already translates its own texts (Light, Dark, Save…) into Uzbek and Russian. Add yours in `locale/uz.json`:

```json title="locale/uz.json"
{
  "Books": "Kitoblar",
  "Stats": "Statistika",
  "My books": "Kitoblarim",
  "{n} on the shelf": "Javonda {n} ta",
  "Search books": "Kitob qidirish",
  "Tap + to add your first book.": "Birinchi kitobni qo'shish uchun + ni bosing.",
  "No books yet": "Hali kitob yo'q",
  "New book": "Yangi kitob",
  "Title": "Nomi",
  "Author": "Muallif",
  "Pages": "Sahifalar",
  "pages": "sahifa",
  "Required": "Majburiy",
  "Read": "O'qilgan",
  "To read": "O'qiladi",
  "Mark as read": "O'qildi deb belgilash",
  "Mark as unread": "O'qilmagan deb belgilash",
  "Reading goal": "O'qish maqsadi"
}
```

Switch the language on the **Settings** tab: everything redraws in Uzbek.

## 8. The admin and a test (1 minute)

```python title="library/admin.py"
from mobix import admin

from .models import Book


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ["title", "author", "pages", "read"]
    search_fields = ["title", "author"]
    list_filter = ["read"]
```

```bash
python manage.py createsuperuser
```

With `runserver` running, open <http://127.0.0.1:8000/admin/> and add books from the browser. A test, Django style:

```python title="library/tests.py"
from mobix.test import TestCase

from .models import Book


class BookTests(TestCase):
    def test_list_and_detail(self):
        Book.objects.create(title="Dune", author="Frank Herbert", pages=600)
        screen = self.open("library:index")
        self.assertIn("Dune", screen.texts)
        screen.tap("Dune")
        self.assertIn("Mark as read", self.screen.texts)
```

```bash
python manage.py test
```

## 9. Build the APK

```bash
python -m mobix build apk
```

The first build downloads Flutter, the Android SDK and Java once (it takes a while); later builds take about a minute. The APKs are in `dist/`: copy `books-0.1.0-arm64-v8a.apk` to your phone and open it. For Google Play: `mobix sign` once, then `mobix build aab`. See [Build, sign, publish](guide/build.md).

**That's it: a real, good-looking app in about 15 minutes.** Next: browse the [components](design/components.md), or start your next app from a [template](templates.md).
