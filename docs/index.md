# Mobix

**Build beautiful Android apps in Python, the Django way.**

Routing, models, accounts, an admin website, ready-made themes, animations and components, a live phone preview and a one-command APK. Flutter draws every pixel. Developed by **Xudoyberdi Egamberdiyev**.

<div class="grid" markdown>
![Shop template](phone-shop.png){ width="23%" }
![Finance template in the glass theme](phone-finance-glass-dark.png){ width="23%" }
![Chat template in the soft theme](phone-chat-soft.png){ width="23%" }
![News template in dark mode](phone-news-dark.png){ width="23%" }
</div>

```bash
python -m pip install mobix
python -m mobix new mysite           # like django-admin startproject
cd mysite
python manage.py runserver           # live phone preview + admin at http://127.0.0.1:8000/admin/
python -m mobix build apk            # an APK for your phone, in dist/
```

## Why Mobix

- **You already know it.** `manage.py`, `settings.py`, `urls.py`, apps with `models.py`, `views.py` and `admin.py`, `startapp`, `createsuperuser`, `test`. Views return screens instead of web pages.
- **It looks finished.** Four themes (`clean`, `material`, `soft`, `glass`) with light and dark, bundled fonts, transitions, entrance animations and 30+ components that follow the theme.
- **Fast feedback.** `runserver` opens a phone-shaped window that redraws in place in ~30 ms when you save. `--phone` shows the app on your real phone over Wi-Fi.
- **Batteries included.** ORM over SQLite with migrations, forms, accounts, an admin website, sync with a Django REST server that works offline, translations, an HTTP client, storage, tests.
- **The whole phone.** Camera, photos, files, location, notifications, web pages and video, with one call each.
- **One command to ship.** `mobix build apk` and `mobix build aab` for Google Play, `mobix sign` for your upload key.

## Where to go next

| I want to… | Read |
|---|---|
| Make a real app now | [First app in 15 minutes](first-app.md) |
| Change how the app looks | [Themes](design/themes.md) |
| See every component with code | [Components](design/components.md) |
| Start from something finished | [Templates](templates.md) |
| Understand the project layout | [Project and apps](guide/project.md) |
| Use the camera, location or notifications | [Camera, files, location](guide/phone.md) |
| Keep data on my server, and work offline | [Sync with a server](guide/sync.md) |
| Put the app on my phone or Google Play | [Build, sign, publish](guide/build.md) |
