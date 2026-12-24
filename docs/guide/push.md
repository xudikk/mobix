# Push notifications

Your Django server sends, the phone shows it, also while the app is closed, and a tap opens the right screen.

```python
from mobix.contrib.push import send

send(order.customer, "Order ready", "Table 4", route=f"/orders/{order.pk}")
```

Firebase Cloud Messaging carries the messages ([why](push-design.md)). It is free, needs a Google account of yours, and phones with Google Play services.

!!! warning "New"
    Tested with a real Django server and a Firebase played by the tests; the Android side is only compiled. It has not run against Google's Firebase or on a phone yet.

For notifications the phone makes itself, at a time or right now, use [`request.notify`](phone.md#notifications): it needs none of this.

## 1. Firebase, once

In the [Firebase console](https://console.firebase.google.com) make a project and add an Android app with your `APP_ID`. You need two files, and they are not alike:

| File | Where it goes | Secret? |
|---|---|---|
| `google-services.json` | in the app, next to `manage.py` | no, it is part of the APK |
| the service account's key (Project settings → Service accounts → Generate new private key) | on your server, **outside the app and outside git** | **yes**: whoever has it can send in your name |

`mobix build` refuses to build when the second one lies in the app's folder.

## 2. Your Django server

```bash
python -m pip install "mobix[push]"          # adds one package, cryptography, for signing Google's request
```

```python
# settings.py
INSTALLED_APPS = [..., "rest_framework", "mobix.contrib.push"]
MOBIX_PUSH = {"CREDENTIALS": "/etc/myshop/firebase.json"}

# urls.py
path("api/push/", include("mobix.contrib.push.urls")),
```

Then `python manage.py migrate`. The address takes the phones of people your REST framework knows (its own authentication, for example `TokenAuthentication`).

```python
result = send(to, title, text="", route=None, key=None, channel=None, ttl=None, id=None)
```

- `to`: a user, a queryset or list of users, or `Device` objects. All phones of a person get it.
- `route`: the screen a tap opens. `key="order-4"`: a newer message takes the place of the older one. `channel`: its name in the phone's notification settings. `ttl`: seconds it is kept for a phone that is off.
- `result.sent`, `result.removed` (the app was uninstalled: those phones are forgotten) and `result.failed`, pairs of a device and the reason. `if result:` means that nothing failed.
- Wrong settings raise `PushError`. A Firebase that is down does not: it is tried three times, and then the phones are in `failed`.

`send()` waits for Firebase. For more than a few people call it from a task (Celery, a management command). To try the rest again later, with the same `id`, so that no phone shows it twice:

```python
if result.failed:
    send(result.unsent, "Order ready", "Table 4", id=result.id)
```

## 3. The app

```python
# settings.py
PUSH_URL = "https://example.com/api/push/"
```

```python
from mobix import push, sync

def logged_in(request, token):
    sync.login(token)                       # the person's token on your server (also without synced models)
    push.register(request)                  # Android asks the person; then your server hears of this phone

def log_out(request):
    push.unregister(request)                # first this, it still needs the token
    sync.logout()
```

`push.register(request, on_done=None, on_error=None)`: `on_error` gets a `PhoneError` with `.code` `denied`, `denied_forever`, `no_push` (this build has no push) or `failed`. When your server can't be reached, the app tries again by itself. `push.unregister` stops messages at once, also without internet. `push.is_registered()` is there for a switch in your settings screen.

The next `mobix build` takes Firebase in; its permission is added for you. Apps without `PUSH_URL` get none of it. In `runserver` there is no push: `push.register` says so.

## In tests

```python
self.page.phone_answers["push_register"] = "a-phone"        # or a PhoneError("denied")
```

## Good to know

- Google passes the messages on and can read them. Send "You have a new message", not the message, when it is private.
- An app closed with "Force stop" gets nothing until it is opened again, and so do apps that some makers (Xiaomi, Huawei, Oppo) keep from starting.
- Phones without Google Play services (new Huawei phones) can't be reached this way.
