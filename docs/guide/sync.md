# Sync with a server

`mobix.sync` keeps models in step with your Django (or any REST) server. The app always works with the phone's own database, so it is as fast as before and works without internet. What was changed is sent when there is a connection, and what others changed comes back.

```python
# settings.py
SYNC_URL = "https://example.com/api/"
SYNC_EVERY = 60          # seconds between looks for news while the app is open; 0: only after changes here
```

```python
# notes/models.py
from mobix import db, sync

@sync.register("notes/")                     # https://example.com/api/notes/
class Note(db.Model):
    title = db.CharField(max_length=200)
    done = db.BooleanField(default=False)
```

That is all in the app: views, forms and `save()` stay as they are. SQLite itself writes down each change, so `update()`, `bulk_create()` and deletes that cascade count too.

## The server

A plain Django REST Framework view is enough:

```python
class NoteViewSet(viewsets.ModelViewSet):
    serializer_class = NoteSerializer                    # fields = "__all__"
    def get_queryset(self):
        return Note.objects.filter(owner=self.request.user)
```

Anything else works that answers with JSON: `GET notes/` a list (or `{"results": [...], "next": url}` pages), `POST notes/`, `PATCH notes/5/`, `DELETE notes/5/`, each record with an `id`.

With such a server every look downloads the whole list, fine for some thousands of records. For more, and so that a record is never made twice when the internet breaks in the middle of sending, give the server's model three fields:

```python
class Note(models.Model):
    uid = models.UUIDField(unique=True, null=True)               # the phone's own number for the record
    updated = models.DateTimeField(auto_now=True, db_index=True)
    deleted = models.BooleanField(default=False)
    ...

class NoteViewSet(viewsets.ModelViewSet):
    def get_queryset(self):
        rows = Note.objects.filter(owner=self.request.user).order_by("updated")
        after = self.request.query_params.get("updated_after")
        return rows.filter(updated__gte=after) if after else rows

    def perform_destroy(self, note):
        note.deleted = True                                      # so the other phones hear of it
        note.save()
```

```python
@sync.register("notes/", uid="uid", since="updated_after")
class Note(db.Model): ...
```

Use `save()` on the server, not `update()`: only `save()` moves `updated` on.

## Accounts

```python
r = api.post("login/", json={"username": name, "password": password})     # mobix.http, your server's own login
sync.login(r.json()["token"])                    # "Authorization: Token ..."; scheme="Bearer" for JWT
sync.logout()                                    # forgets the token and deletes the synced rows on this phone
```

`logout()` also drops changes that were not sent: look at `sync.status().pending` first.

## What the person sees

```python
state = sync.status()
ui.Muted(state.text)                             # "Everything is synced.", "Waiting to be sent: 3"... translated
for note, why in state.problems: ...             # records the server refused, with its own words
ui.IconAction("sync", on_click=lambda e: sync.now(request))        # sync now, then redraw
```

While the app is open the screen redraws by itself when news came in, unless a text field on it has something typed in.

## Good to know

- **The same record changed in two places:** only the changed fields are sent, so both edits stay. When it was the same field, the one that arrives last wins.
- **A record the server refuses** (too long, not allowed) stays on the phone, appears in `problems`, and is sent again after the next edit.
- **A server that is down or answers nonsense** changes nothing on the phone. Records disappear here only when a complete, valid list no longer has them, or when they come marked `deleted`.
- **ForeignKeys** are translated between the phone's ids and the server's, when both models are registered.
- **Rows made before the model was registered** are uploaded the first time; `existing=False` keeps them on the phone. Leave sample data out of synced models: every phone would send its own copy.
- `fields=[...]`, `exclude=[...]`, `rename={"title": "name"}` and `readonly=True` choose what travels.
- Photos: a path is only text. Upload the file with `mobix.http` and sync the address your server gives back.
- **Security:** https only (plain http just for `localhost` and addresses in your own network, while you develop). The token goes to `SYNC_URL`'s server and nowhere else, not along with a redirect or a "next page" on another host.
- Syncing runs while the app is open. For a closed app see [below](#while-the-app-is-closed).

## While the app is closed

```python
# settings.py
SYNC_BACKGROUND = True            # off by default
SYNC_BACKGROUND_EVERY = 3600      # seconds; Android allows 900 (15 minutes) at least
```

Two things then go on without the app on the screen:

- **What was changed without internet is sent** soon after there is a connection again, also when the person left the app before.
- **News from the server is fetched** about every `SYNC_BACKGROUND_EVERY` seconds, so the app opens with fresh data.

When the server can't be reached, or is down or busy (5xx, 408, 429), Android tries again after 30 seconds, then after longer and longer pauses, up to 5 hours. Nothing is lost meanwhile: changes stay written down in the phone's database, as always. With the `uid` recipe above a record isn't made twice either, when a round is cut off in the middle.

It is Android's own JobScheduler that starts the app's Python for a moment, without a screen and only with a connection, so it is easy on the battery and adds nothing to the APK. The regular look waits while the battery is low (Android 8 and newer). There is no service that keeps running and no icon in the status bar.

**Android decides the exact moment.** While the phone sleeps, in battery saver, or for an app that is rarely opened, it can take hours: use this for fresh data, not for alarms. Some makers (Xiaomi, Huawei, Oppo) stop it for apps that are not allowed to start by themselves. An app that was closed with "Force stop" does nothing until it is opened again.

The app has to be opened once after it was installed. Turning the setting on or off is a new build, since it adds two permissions Android doesn't ask the person about (`ACCESS_NETWORK_STATE`, `RECEIVE_BOOT_COMPLETED`). In `runserver`, also with `--phone`, the setting does nothing: your Python runs on the computer there.

To try it with a phone on the cable, close the app and tell Android that the time has come:

```bash
adb shell cmd jobscheduler run -f com.example.mysite 7301      # your APP_ID
adb logcat -s mobix python.stderr
```
