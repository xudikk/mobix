# Screens and navigation

The whole public API on one page: screens, navigation, models, UI.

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
```

**UI**: `mobix.ui` is the full Flutter widget set as exposed by Flet (`ui.Text`, `ui.Column`, `ui.Row`, `ui.TextField`, `ui.ListTile`, `ui.Checkbox`, `ui.FilledButton`, `ui.Icons`, `ui.Colors`, …; see [flet.dev/docs/controls](https://flet.dev/docs/controls)), plus Mobix's themed components (`ui.Surface`, `ui.ListItem`, `ui.Carousel`, `ui.LineChart`, `ui.Empty`… see [Components](../design/components.md)), `ui.Title` and `ui.Muted`.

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

TABS = [Tab("Notes", "/", "checklist"), Tab("About", "/about", "info")]  # icon names or ui.Icons; labels translated
return Screen(title=_("Notes"), tabs=TABS, body=[...])   # bottom navigation, tabs don't stack

api = http.Client("https://api.example.com", headers={"Authorization": f"Bearer {token}"})
request.background(lambda: api.get("/todos").json(), then=show_todos)  # network off the UI thread

storage.set("theme", "dark"); storage.get("theme", "system")
```

**Languages.** Mobix is English by default. Its own screens and the admin website (log in, sign up, account, admin, form errors, error screens) also come in **Uzbek (`uz`)** and **Russian (`ru`)**, and new projects ship `locale/uz.json` and `locale/ru.json` plus a language picker. Add your own strings to `locale/<code>.json` (`{"Notes": "Eslatmalar"}`); they override Mobix's. `i18n.activate("ru")` switches and remembers the language. Translations for more languages are welcome as pull requests to `mobix/locale/`. HTTPS certificates are verified (certifi is bundled into every APK); plain `http://` needs `allow_http=True`.
