# Livechat

A live chat room made with [Mobix](https://github.com/xudikk/mobix) and its WebSocket client
(`mobix.realtime`): every phone that opens the app sees every message the moment it is sent.

```bash
python -m mobix realtime             # terminal 1: a relay server on ws://<your IP>:8765/
python manage.py runserver           # terminal 2: the app (REALTIME_URL in livechat/settings.py)
python manage.py runserver --phone   # on your phone too (Python runs on the computer, 127.0.0.1 works)
python -m mobix build apk            # an APK: set REALTIME_URL to ws://<your IP>:8765/ first
python manage.py test                # two connections to an in-process relay
```

The whole connection is `room = realtime.WebSocket(settings.REALTIME_URL)` and one
`room.listen(request, received)` in the view (`home/views.py`). See the guide:
docs/guide/realtime.md (Django Channels and FastAPI servers are there too).

The usual commands:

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
| `livechat/settings.py`  | name, Android id, version, INSTALLED_APPS, DATABASES, theme |
| `livechat/urls.py`      | which app's screens live where: `path("blog/", include("blog.urls"))` |
| `home/models.py`        | the app's data (SQLite, tables made automatically)        |
| `home/views.py`         | the app's screens                                         |
| `home/urls.py`          | the app's screens by URL: `path("<int:pk>/", views.detail, name="detail")` |
| `home/admin.py`         | `@admin.register(Model)` to manage it in the admin        |
| `home/tests.py`         | tests: `python manage.py test`                            |
| `locale/`                       | translations: `uz.json`, `ru.json`                        |
| `assets/`                       | images and `icon.png` (1024×1024) for the app             |
