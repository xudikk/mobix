# {{app_name}}

A [Mobix](https://github.com/xudikk/mobix) app.

```bash
mobix runserver           # live phone preview + admin website; save a file and it updates
mobix runserver --phone   # also on your phone over Wi-Fi (scan the QR code)
mobix createsuperuser     # a staff account for the admin (http://127.0.0.1:8001/admin/)
mobix build apk           # APKs into dist/
mobix build aab           # bundle for Google Play
```

| File          | What goes there                                  |
|---------------|--------------------------------------------------|
| `settings.py` | name, Android id, version, theme                 |
| `urls.py`     | the list of screens (`path("/x", views.x)`)      |
| `views.py`    | the screens themselves                           |
| `models.py`   | your data (SQLite, tables made automatically)    |
| `locale/`     | translations: `uz.json`, `ru.json`               |
| `assets/`     | images and `icon.png` (1024×1024) for the app    |
