# {{app_name}}

A [Mobix](https://github.com/xudikk/mobix) app.

```bash
mobix runserver     # live phone preview; save a file and it updates
mobix build apk     # build an APK into dist/
```

| File          | What goes there                                  |
|---------------|--------------------------------------------------|
| `settings.py` | name, Android id, version, theme                 |
| `urls.py`     | the list of screens (`path("/x", views.x)`)      |
| `views.py`    | the screens themselves                           |
| `models.py`   | your data (SQLite, tables made automatically)    |
| `assets/`     | images and `icon.png` (1024×1024) for the app    |
