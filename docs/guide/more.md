# Languages, network, storage

## Languages

Mobix is English by default. Its own screens and the admin website (log in, sign up, account, admin, form errors, theme switches) also come in **Uzbek (`uz`)** and **Russian (`ru`)**, and every template ships `locale/uz.json` and `locale/ru.json`.

```python
from mobix.i18n import _

ui.Text(_("Hello"))                         # translated when drawn
_("{n} items", n=3)                         # with values
```

Add your own strings to `locale/<code>.json` (`{"Notes": "Eslatmalar"}`); they override Mobix's. `settings.LANGUAGES` lists the app's languages and `LANGUAGE_CODE` the default.

```python
ui.LanguageSwitch(request)       # buttons side by side
ui.LanguagePicker(request)       # a dropdown
from mobix import i18n; i18n.activate("ru")   # in code; remembered on the phone
```

## Talking to a server

```python
from mobix import http

api = http.Client("https://api.example.com", headers={"Authorization": f"Bearer {token}"}, timeout=15)
todos = api.get("/todos").raise_for_status().json()
api.post("/todos", json={"title": "Milk"})
```

HTTPS certificates are verified (certifi is bundled into every APK); plain `http://` needs `allow_http=True`.

Network calls are slow, so run them off the UI thread:

```python
def load(request):
    def show(items):
        ...                                  # back on the UI thread
    request.background(lambda: api.get("/todos").json(), then=show, error=lambda exc: request.toast(str(exc)))
```

or let [`ui.Deferred`](../design/motion.md#loading-skeletons) show a skeleton while it loads.

## Small saved values

```python
from mobix import storage

storage.set("onboarding_done", True)
storage.get("onboarding_done", False)        # kept across restarts
storage.delete("onboarding_done")
```

Values can be anything JSON can hold. They live in the app's private SQLite database, next to your models. Bigger data belongs in a model.
