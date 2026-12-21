# Changelog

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
