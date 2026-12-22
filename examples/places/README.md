# Places

A small [Mobix](https://github.com/xudikk/mobix) app that shows what the phone itself can do: take a photo,
ask where it is, pick a file, set a reminder that comes when the app is closed, and show a web page and a video
inside a screen. It is all in `journal/views.py`, a few lines each. The guide: docs/guide/phone.md.

```bash
python manage.py runserver           # phone preview + admin at http://127.0.0.1:8000/admin/
python manage.py runserver --phone   # also on your phone over Wi-Fi (scan the QR code)
python manage.py createsuperuser     # an account for the admin
python manage.py startapp blog       # another app
python manage.py test                # every app's tests.py
python -m mobix build apk            # APKs into dist/
python -m mobix build aab            # bundle for Google Play
```

(`mobix <command>` does the same as `python manage.py <command>`.)

| Path                            | What goes there                                           |
|---------------------------------|-----------------------------------------------------------|
| `places/settings.py`  | name, Android id, version, INSTALLED_APPS, DATABASES, theme |
| `places/urls.py`      | which app's screens live where: `path("blog/", include("blog.urls"))` |
| `journal/models.py`        | the app's data (SQLite, tables made automatically)        |
| `journal/views.py`         | the app's screens                                         |
| `journal/urls.py`          | the app's screens by URL: `path("<int:pk>/", views.detail, name="detail")` |
| `journal/admin.py`         | `@admin.register(Model)` to manage it in the admin        |
| `journal/tests.py`         | tests: `python manage.py test`                            |
| `locale/`                       | translations: `uz.json`, `ru.json`                        |
| `assets/`                       | images and `icon.png` (1024×1024) for the app             |
