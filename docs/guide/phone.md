# Camera, files, location, notifications

A view asks the phone through its `request`. The answer comes back to your function, on the UI, when the person is done.

```python
def add(request):
    def got(photo):
        Place.objects.create(photo=photo.save("photos"))      # keep it; the path goes into a CharField
        request.refresh()

    return Screen(title="New place", body=[
        ui.FilledButton("Take a photo", on_click=lambda e: request.take_photo(got)),
        *[ui.Image(src=p.photo, height=200) for p in Place.objects.all()],
    ])
```

The whole example app is [`examples/places`](https://github.com/xudikk/mobix/tree/main/examples/places).

| Call | What the person sees | What you get |
|---|---|---|
| `request.take_photo(on_photo)` | the phone's camera app | a `PhoneFile` |
| `request.record_video(on_video, max_seconds=30)` | the camera app, for a video | a `PhoneFile` |
| `request.pick_image(on_pick, multiple=False)` | Android's photo picker | a `PhoneFile`, or a list with `multiple=True` |
| `request.pick_file(on_pick, types=["application/pdf"], multiple=False)` | the file chooser | the same |
| `request.get_location(on_location, precise=True)` | nothing, after the first question | `here.latitude`, `.longitude`, `.accuracy` (metres), `.distance_to(lat, lon)` |
| `request.notify(title, text, ...)` | a notification | its id |

When the person goes back without choosing, nothing is called.

**`PhoneFile`** has `.name`, `.mime`, `.size`, `.path` and `.read()`. It lies in a temporary folder: `.save("photos")` copies it into the app's own data and returns the path to keep. Photos are turned upright and made at most 2048 pixels wide or high (`max_size=0` for the original); that also takes the place where it was taken out of the picture.

## Permissions

Photos and files need **none**: Android's own screens give the app only what the person chose. Location and notifications are listed once in `settings.py`; the phone asks the person the first time they are used:

```python
ANDROID_PERMISSIONS = ["location", "notifications"]     # or "approximate_location", or full names
```

`mobix check` and `mobix build` tell you when the code uses one that isn't listed.

If something goes wrong, the person sees a short message in the app's language. Handle it yourself with `on_error`:

```python
def failed(error):                      # error.code: denied, denied_forever, off, timeout, no_camera...
    if error.code == "denied_forever":
        request.open_app_settings()

request.get_location(show, on_error=failed)
```

## Notifications

```python
from datetime import datetime, time, timedelta

request.notify("Order ready", "Table 4")                                    # now
request.notify("Tea", at=timedelta(minutes=5))                              # later, also when the app is closed
request.notify("Good morning", at=time(7, 30), every="day", id=1)           # every day; id=1 again replaces it
request.notify("New price", route="/products/5")                            # a tap opens this screen
request.cancel_notification(1)                                              # or all of them, without an id
```

They are made on the phone itself: no server and no Google account. Planned ones survive a restart of the phone and an update of the app. While the phone sleeps Android may hold one back for some minutes. Some makers (Xiaomi, Huawei, Oppo) stop them for apps that are not allowed to start by themselves; the person can allow it in the phone's battery settings. For notifications *sent from a server* see [Push notifications](push.md).

## In the preview

`runserver --phone` and `--usb` use the real phone: photos and files travel to your computer, where your Python runs. In the window on the computer a file dialog stands in for the camera and the pickers, `PREVIEW_LOCATION = (41.3111, 69.2797)` for the position, and a message in the window for a notification.

## In tests

```python
def test_where_i_am(self):
    self.page.phone_answers["location"] = (41.31, 69.28)        # "camera", "pick": a list of PhoneFile
    self.open("/").tap("I am here")                             # or a PhoneError("denied")
```

# Web pages and video

```python
ui.WebView("https://example.com/", expand=True)                 # in Screen(scroll=False), or with height=500
ui.WebView(html="<h1>Hello</h1>", height=200)
ui.Video("https://example.com/film.mp4", poster="film.jpg")     # or "clips/intro.mp4" from assets/
```

Both use what is already on the phone (Android's WebView and media player), so they bring no engine of their own into the APK.

**`ui.WebView`** opens https pages only. `allowed_hosts=["example.com"]` keeps the person on those sites, `javascript=False` switches scripts off, and links like `mailto:` and `tel:` open in their apps. The page has no access to the app, its files or its data. Events: `on_load`, `on_url_change` and `on_blocked` with the address in `e.data`, `on_error` with the reason. Methods: `load(url)`, `reload()`, `go_back()`.

**`ui.Video`** plays mp4, webm and HLS (`.m3u8`), as far as the phone knows the format, with a slider and full screen. Options: `autoplay`, `loop`, `muted`, `controls=False`, `aspect_ratio`. Events: `on_load` (its length in seconds), `on_change` (playing or not), `on_end`, `on_error`. Methods: `play()`, `pause()`, `seek(seconds)`, `set_volume(0.5)`.

The preview window on the computer shows a card in their place.
