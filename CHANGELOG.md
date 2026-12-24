# Changelog

## Unreleased

**Sync while the app is closed**

- **`SYNC_BACKGROUND = True`** sends what was changed without internet as soon as there is a connection, and fetches news about every `SYNC_BACKGROUND_EVERY` seconds (an hour), also when the app is closed. Android's own JobScheduler does it: no service that keeps running, nothing new in the APK, longer and longer pauses while the server can't be reached. Off by default. Not yet run on a phone or in an emulator.
- `mobix check` says when `SYNC_BACKGROUND` has no `SYNC_URL`, or asks for less than Android's 15 minutes.

**Push notifications from your server**

- **`mobix.push`** in the app and **`mobix.contrib.push`**, a small app for your Django server: `send(user, "Order ready", route="/orders/4")` reaches the person's phones through Firebase Cloud Messaging, and a tap opens that screen. Phones that uninstalled the app are forgotten, and a message sent twice is shown once.
- Only apps with `PUSH_URL` and `google-services.json` get the Firebase library, and Firebase hears of a phone only after the person agreed.
- `mobix build` and `mobix check` stop at a server's private key in the app's folder.
- Not yet run against Google's Firebase or on a phone: that needs a Firebase project of your own. See [Push notifications](docs/guide/push.md).

No new packages for apps. A server that sends push needs `cryptography`: `pip install "mobix[push]"`. Existing apps need no change.

## 0.10.0

**The preview opens where Windows blocks it**

- **Smart App Control and company app rules no longer stop the preview.** Mobix's own window is a program without a signature, and some Windows computers refuse those. The same client then opens in an app window of Microsoft Edge or Chrome, by itself, with live reload, taps and keyboard as before; `runserver` says why in one line. Where the own window works, nothing changes.
- **A missing window is no dead end either.** 0.9.0 and 0.7.3 were released without the file for macOS, and `runserver` ended with "Check the internet connection". It now says what is missing and opens the browser window. A Mac build that GitHub cancels while it waits for a computer is started again by itself.
- `runserver --web` shows that browser window on request and no longer needs Flet (`--web --phone` still does).
- The page is served to this computer only: a key that works once, a cookie scripts can't read, and a connection no other website can open.
- **`python -m mobix ...` is the way the docs run commands now**, and `python -m pip`, `python -m django`: they need no `.exe`. `mobix ...` stays as the short form.

**Fixes**

- Mobix Preview on a phone showed the system's font instead of the app's own (Inter, Manrope, your `FONT`): the font files arrived but were not used.

No new packages. Existing apps need no change.

## 0.9.0

**Data**

- **Rename, remove and change fields without losing people's data.** `mobix makemigrations` compares the models with what was shipped, asks ("Did you rename title to name?") and writes a migration like Django's. Phones run the ones they haven't had, once, also when they skipped versions; each is all or nothing. `RunPython` moves data with your models. `mobix build` warns when a field is gone without a migration.
- **`mobix.sync`: models that stay in step with a Django REST (or any REST) server and work without internet.** `@sync.register("notes/")` on the model and `SYNC_URL` in the settings. Only changed fields are sent, a refused record is kept with the server's reason, and a broken server deletes nothing on the phone.

**The phone**

- **Camera, photos, files, location and notifications:** `request.take_photo`, `record_video`, `pick_image`, `pick_file`, `get_location`, `notify` (now, later, every day; a tap opens a screen), `cancel_notification`. Camera and files need no permission. They work in `runserver --phone` too, and tests can say what the phone answers.
- **`ui.WebView` and `ui.Video`**, with the phone's own web view and player.
- **`mobix build apk --install`:** builds for the phone on the cable, installs and opens the app.
- New example: `examples/places`.

**Fixes**

- **`assets/icon.png` is the app's icon again.** Since 0.7 every APK had Flutter's own icon.
- **`ANDROID_PERMISSIONS` reaches the APK again.** Since 0.7 it was ignored. Short names work: `"location"`, `"notifications"`.
- A field without a default that was taken out of a model made every new row fail (`NOT NULL constraint failed`); so did `null=True` added later. A required `ForeignKey` added to a table with rows stopped the app at start.
- An app whose project can't be loaded shows what went wrong instead of a blank screen.
- `realtime`: a message sent in the very moment the connection opened could wait until the next reconnect.
- `mobix.http` no longer carries an `Authorization` header along when a server redirects to another one, and refuses a redirect from https to http.

0.8.0 was released on GitHub only, its upload to PyPI never started: `pip install -U mobix` goes from 0.7.3 to 0.9.0 and brings everything listed under 0.8.0 too. A published release now starts the upload by itself, whether or not GitHub reports its tag.

No new packages. Existing apps need no change. Install Mobix Preview 0.9.0 on the phone for the new features in `runserver --phone`.

## 0.8.0

**Fixes**

- **Fix: what was typed into a field without `on_change` never reached Python.** `field.value` read in a button's handler, and every `forms.Form`, got the old text. The client reports each change now, with or without a handler.
- **Fix: `page.pop_dialog()` and `dialog.open = False` did not close a dialog** (only a tap beside it did). A `BottomSheet` was drawn as a dialog; it slides up from the bottom now.
- **Fix: `Radio`, `RadioGroup`, `Badge` and `NavigationDrawer`** were listed as supported but drew "can't draw yet". The app bar shows the menu button when a screen has a drawer. A wrapped `Row` keeps its `alignment` (your own messages in the chat template stand on the right again). A `Dropdown` shows its `error_text`, and a `TextField` calls `on_click`.

**Speed**

- **`request.refresh()` sends only what changed.** A view builds all its controls again; each new one now takes the place of the one that stood there, instead of the phone throwing the screen away and laying it out from nothing. Ticking one row of a 1,000-row list sends 30 bytes instead of 209 KB. A search box keeps the keyboard and the cursor while its `on_change` refreshes the list, a list inside a screen keeps its scroll position, and `animate=` plays between the old and the new value. Give rows a `key=` when they change places.
- A saved file is picked up 0.17 s sooner, and an app's fonts load side by side.

**New**

- `ui.Tabs` / `ui.Tab`, `ui.DatePicker`, `ui.TimePicker`, `ui.Markdown`, and `ui.Text(spans=[ui.TextSpan(...)])` with links, without Flet.
- `forms.DateField`, `forms.TimeField` and `db.DateField` (a date input in the web admin).
- `request.pick_date(...)`, `request.pick_time(...)`, `request.open_url(...)` (https, mailto, tel, sms, geo), `request.copy(...)`, `request.share(...)`, `request.haptic(...)`.

**Preview on a phone and the first build**


- **Fix: the first `mobix build apk` could fail and the second one work.** A download that was cut off halfway counted as complete, so unpacking Java, the Android tools or Python for Android stopped the build (`BadZipFile`, `IncompleteRead`); the next run downloaded it again. Downloads now continue from where they stopped, up to 6 times, are checked for their full length, and a damaged archive is downloaded again. Folders that an antivirus holds for a moment on Windows (`WinError 5`) are waited for. When Gradle itself fails because of the connection, a locked file or too little memory, Mobix says so and runs it again by itself; the whole output is kept in `build/mobix-native/build.log`.
- **No NDK for an APK any more.** Gradle needed the Android NDK (more than 1 GB unpacked) only to take the debug symbols out of Flutter's engine; Mobix does that itself in 0.1 s, with the same size (37.4 MB). Flutter and Python for Android now download side by side with Java and the Android SDK. First build on Windows CI: 363–442 s before, 287–363 s now (its network varies). `mobix build aab` still uses the NDK.
- An Android SDK without its command-line tools (from a game engine, for example) gets them; a Java too old for Gradle in `JAVA_HOME` is passed over; declining Android's license says so instead of failing later.
- **`runserver --phone` works, or says why not.** The QR code is a normal web address now: many phone cameras do nothing with a `mobix://` code. It opens a page that leads into Mobix Preview (and to its download). The address printed is the Wi-Fi's, also on a computer with VirtualBox, WSL or a VPN. On Windows, Mobix checks the firewall and offers to open the port for your own network. The terminal says when a phone arrives, and what to check when none does.
- **`runserver --usb`:** the phone on the cable, without Wi-Fi or firewall. Mobix Preview is installed and opened for you.
- **Mobix Preview** connects by itself after a scan, comes back by itself when `runserver` starts again (the pairing code of a project stays the same now), and explains a failed connection after 4–8 seconds instead of trying for minutes: another network, a firewall, a wrong code, an old version. It is signed with one key from now on, so updates install over it (remove the 0.7.3 one once).
- **Fix: the first screen could get lost.** When Python answered before Flutter had built its first frame, that message was dropped and the app stayed blank. It is kept now.
- A port that is in use gives the next free one instead of an error.

## 0.7.3

- **Every button of every template is pressed in CI now.** A new test opens each screen of the eight templates and the three examples and calls every handler on it (buttons, list items, switches, fields, the tabs, dialog buttons) the way the phone would, one at a time from a fresh screen; then again after the app's own "delete all" button and once more with every table empty. About 530 presses; a red error screen or a logged error fails it. It also catches 0.7.1's finance bug when that is put back.
- **On Android too (Emulator UI workflow, on demand for now):** it builds the finance, chat, news and shop templates and `examples/livechat` as APKs and runs each in its own emulator: Android's monkey (random taps, swipes, typing), then every element uiautomator sees, while logcat is saved; any Python traceback, crash or ANR fails it. The live chat talks to `mobix realtime` on the CI machine. uiautomator still stalls on screens that keep animating, so it runs only when started by hand until that is solved.
- **Fix: the chat template's demo bot failed on most messages.** `_("You said: {text}", text=...)` clashed with `gettext`'s own first argument; `gettext`'s text is now positional only, so `text=` (and any name) works as a placeholder.
- **Fix: background work could read a row as nothing.** The UI thread and background work (`request.background`, WebSocket listeners) share one SQLite connection, and rows were read after its lock was let go; another thread's query in between could make a read return `None` (found by the press-everything test as "JSON object must be str, not NoneType" in `storage.get`). Every statement's rows are now read while the lock is held.
- **Python's output reaches logcat in an APK** (`adb logcat -s python.stderr python.stdout`): `print()` and the traceback behind an error screen. Before, they went nowhere.
- **The NDK is installed before Gradle runs**, and installed again if the download breaks (it broke once in CI with "Error reading Zip content" and failed the whole build).
- The error screen's Try again found the wrong screen after a screen had been replaced in place; fixed.
- **Fix: the fast rebuild did not happen on Linux.** APKs without an upload key are now signed with Android's debug key passed explicitly to Gradle and to apksigner (keytool makes it if the computer has none), so the rebuild finds it. A full build now says why it is full ("Full build: version changed").
- CI: the macOS wheel check moved to its own workflow (releases, weekly, on demand); its runner often waited in GitHub's queue until it was cancelled, which marked every push as failed.

## 0.7.2

- **Fix: "Delete all transactions" in the finance template showed an IntegrityError screen.** The next home screen added the sample data again, and the budgets' unique category failed. Sample data (finance, news, chat, shop) is now added once and remembered in `storage`, also in apps that ran 0.7.1 before; deleting everything now leaves the app empty.
- **A readable error screen.** In an APK it says what broke in one line (`IntegrityError: UNIQUE constraint failed: …`) with **Try again** and **Back** (or **Home**); the traceback stays in `runserver`, which also gets Try again. A screen that fails while redrawing after a button (`request.refresh()`) stays as it was and shows the reason in a message. A button handler that raises now shows a message instead of doing nothing.
- **Rebuilds in seconds.** After one full build, `mobix build apk` keeps the APK's Flutter part; when only your Python changed it swaps `app.zip` inside it and signs it again (zipalign + apksigner): **2–4 s on Windows CI instead of a Gradle build** (11–18 s there with warm tools; longer on a slower PC). A new Mobix version, app id, name, version or CPU list makes a full build again; so do `--clean` and `MOBIX_FULL_BUILD=1`. The app's PyPI packages are installed again only when `REQUIREMENTS` changes.
- **A smaller first build.** Flutter is now a shallow `git clone` of its version (35 MB, then the Dart SDK 220 MB) instead of the 1.9 GB archive (the archive stays as the fallback without git). The C bridge to Python comes ready from the release (`libmobixpy-py3.14-<abi>.so`, a few KB), so CMake is no longer downloaded or run. The NDK is still downloaded once: Gradle needs it to strip Flutter's engine. First build on Windows CI: 442 s → 363 s (CI's network is fast; at home the 1.7 GB less matters more). Gradle uses its build cache, a 4 GB heap instead of 8 GB, and the smaller "bin" distribution.
- **Real-time: `mobix.realtime`.** A WebSocket client with no extra packages: `room = realtime.WebSocket("wss://…")`, `room.listen(request, on_message)` redraws the screen on each message, `room.send({...})` (JSON) is kept while offline, and the connection comes back by itself. `mobix realtime` runs a relay to try it; `examples/livechat` is a chat room built with it; docs/guide/realtime.md shows servers with Django Channels and FastAPI.

## 0.7.1

- **Fix: Mobix installed with pip could not draw its icons.** The 0.7.0 package left out `mobix/render/icons.txt`, so the first screen of every template failed after `pip install mobix==0.7.0` (and in APKs built from it). A new CI job installs the built package in a fresh environment and starts every template, so a missing file is caught before a release.
- Downloads (the preview window, Flutter, Python for Android) trust this computer's certificates and certifi's together: certifi alone failed behind networks that inspect HTTPS (`SSL_CERT_FILE`).
- **Fix: an old venv with Flet ran the app in Flet.** 0.7.0 used Flet whenever its own preview window was not downloaded yet and Flet was installed, and then failed inside Flet's own window download on Windows (`WinError 5` in `~/.flet/client`). Mobix now always uses its own client; Flet only with `MOBIX_RENDERER=flet`, `--web` or `build apk --flet`.
- A Mobix Preview picture request for a path on another Windows drive is refused instead of breaking the connection.
- CI now installs the wheel on Windows, macOS and Linux, starts every template, probes `runserver` (pairing code included), and builds an APK on Windows from the wheel.
- The pairing code check no longer imports `hmac` at start-up.

## 0.7.0

Mobix no longer depends on Flet. It draws with its own Flutter client and puts python.org's Python in the APK.

- **Own client and protocol.** Screens keep Flet's Python API (`ui.Column`, `ui.Text`, …), but Mobix tracks what changed and sends only that to its own Flutter client over a small MessagePack protocol; the client rebuilds only those widgets. Every screen of the shop, chat, finance and news templates looks the same as with Flet (17 screens compared pixel by pixel).
- **Faster preview window.** Start to first screen 2.05 s → 0.86 s, tap to redraw about 60 ms → 15 ms, Python's memory 52 → 36 MB (Linux, shop template). Live reload stays at about 30 ms. The window is downloaded once by the first `mobix runserver` (about 30 MB).
- **APK with python.org's Python.** `mobix build apk` builds Mobix's client with CPython's official Android build (3.14, PEP 738) started by a small C bridge: 37.3 MB instead of 57.5 MB for the shop template, 109 MB of memory instead of 164 MB, and the first screen 10–30% sooner after a launch in the same CI emulator (3.6 s vs 4.1 s and 5.0 s vs 6.9 s in two runs). Python starts while Flutter's engine starts, and compiles its files on the phone once. 64-bit phones (arm64-v8a) and emulators (x86_64); there is no official Python for 32-bit phones, so `armeabi-v7a` is no longer built.
- **Build tools without Flet.** The first build downloads Flutter 3.47.9, JDK 17 and the Android SDK if they are missing (Android's licenses are shown for you to accept). Release signing with the key from `mobix sign`, and `mobix build aab`, work as before.
- **Mobix Preview for phones.** `runserver --phone` serves the app to the Mobix Preview app (`mobix-preview.apk` on each GitHub release); scanning the printed QR code fills in the address.
- **4 packages instead of 55.** `pip install mobix` installs mobix, watchdog, certifi and segno. Flet is an optional extra for the old renderer: `pip install "mobix[flet]"`, then `mobix build apk --flet`, `runserver --web` or `MOBIX_RENDERER=flet`.
- **Checked before release (Dec 21): fixes.**
  - *Security:* a client must now show a random pairing code before it gets the app. In an APK the code is made at each launch, so another app on the same phone can no longer connect to the app's Python on 127.0.0.1 and read or drive its screens. `runserver --phone` prints the code in the address and QR code (`IP:8550/k3m9qxa2fd`), so others on the same Wi-Fi can't open your app. Client messages are limited to 8 MB (a stranger could make Python reserve 4 GB with one header) and the first message must come within 10 s.
  - *Connection:* any connection that closed used to stop `runserver` (a port scanner was enough); now only the real window does. After a window or phone disconnects, its session stops sending, background work and its file watcher stop (watchers used to pile up with every phone reconnect), and `page.on_disconnect` is called. A sync handler that returns a coroutine (`on_click=lambda e: load(e)`) now redraws when it ends. Properties set from another thread can no longer break a send ("dictionary changed size during iteration"). `list *= n` on a control's list is now noticed.
  - *Client:* big messages (fonts sent to a phone) were copied again for every network chunk; now once. Mobix Preview shows pictures from `assets/` (the phone asks the computer for them, only inside `assets/`).
- **Faster taps and start-up.** The soft press of cards and buttons (`Pressable`) now plays in Flutter on the phone: it answers the finger at once, and a tap sends one message to Python instead of three (and gets one redraw back instead of three). A built app loads the project (settings, models, database, urls) while Flutter's engine is still starting, so its first screen needs less work after the connection.
- **Compared with plain Flutter in CI.** The Native APK workflow builds the shop home screen written directly in Dart (`benchmarks/flutter_baseline`) and measures it in the same emulator as the Mobix APK.
- Widgets drawn by the own client: the ones Mobix's components and templates use (listed in `llms.txt`). Other Flet controls (Tabs, DatePicker, Markdown, WebView…) need the `flet` extra for now.
