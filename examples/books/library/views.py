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
