# Changelog

## 0.7.0 (unreleased)

Mobix no longer depends on Flet. It draws with its own Flutter client and puts python.org's Python in the APK.

- **Own client and protocol.** Screens keep Flet's Python API (`ui.Column`, `ui.Text`, …), but Mobix tracks what changed and sends only that to its own Flutter client over a small MessagePack protocol; the client rebuilds only those widgets. Every screen of the shop, chat, finance and news templates looks the same as with Flet (17 screens compared pixel by pixel).
- **Faster preview window.** Start to first screen 2.05 s → 0.86 s, tap to redraw about 60 ms → 15 ms, Python's memory 52 → 36 MB (Linux, shop template). Live reload stays at about 30 ms. The window is downloaded once by the first `mobix runserver` (about 30 MB).
- **APK with python.org's Python.** `mobix build apk` builds Mobix's client with CPython's official Android build (3.14, PEP 738) started by a small C bridge: 37.3 MB instead of 57.5 MB for the shop template, 109 MB of memory instead of 164 MB, and the first screen 10–30% sooner after a launch in the same CI emulator (3.6 s vs 4.1 s and 5.0 s vs 6.9 s in two runs). Python starts while Flutter's engine starts, and compiles its files on the phone once. 64-bit phones (arm64-v8a) and emulators (x86_64); there is no official Python for 32-bit phones, so `armeabi-v7a` is no longer built.
- **Build tools without Flet.** The first build downloads Flutter 3.47.9, JDK 17 and the Android SDK if they are missing (Android's licenses are shown for you to accept). Release signing with the key from `mobix sign`, and `mobix build aab`, work as before.
- **Mobix Preview for phones.** `runserver --phone` serves the app to the Mobix Preview app (`mobix-preview.apk` on each GitHub release); scanning the printed QR code fills in the address.
- **4 packages instead of 55.** `pip install mobix` installs mobix, watchdog, certifi and segno. Flet is an optional extra for the old renderer: `pip install "mobix[flet]"`, then `mobix build apk --flet`, `runserver --web` or `MOBIX_RENDERER=flet`.
- Widgets drawn by the own client: the ones Mobix's components and templates use (listed in `llms.txt`). Other Flet controls (Tabs, DatePicker, Markdown, WebView…) need the `flet` extra for now.
