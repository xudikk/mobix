# {{app_name}}

A [Mobix](https://github.com/xudikk/mobix) app, laid out like a Django project.

```bash
python manage.py runserver           # phone preview + admin at http://127.0.0.1:8000/admin/
python manage.py runserver --phone   # also on your phone over Wi-Fi (scan the QR code)
python manage.py createsuperuser     # an account for the admin
python manage.py startapp blog       # another app
python manage.py test                # every app's tests.py
mobix build apk                      # APKs into dist/
mobix build aab                      # bundle for Google Play
```

(`mobix <command>` does the same as `python manage.py <command>`.)

| Path                            | What goes there                                           |
|---------------------------------|-----------------------------------------------------------|
| `{{project_name}}/settings.py`  | name, Android id, version, INSTALLED_APPS, DATABASES, theme |
| `{{project_name}}/urls.py`      | which app's screens live where: `path("blog/", include("blog.urls"))` |
| `{{main_app}}/models.py`        | the app's data (SQLite, tables made automatically)        |
| `{{main_app}}/views.py`         | the app's screens                                         |
| `{{main_app}}/urls.py`          | the app's screens by URL: `path("<int:pk>/", views.detail, name="detail")` |
| `{{main_app}}/admin.py`         | `@admin.register(Model)` to manage it in the admin        |
| `{{main_app}}/tests.py`         | tests: `python manage.py test`                            |
| `locale/`                       | translations: `uz.json`, `ru.json`                        |
| `assets/`                       | images and `icon.png` (1024×1024) for the app             |
