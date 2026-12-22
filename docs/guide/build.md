# Build, sign, publish


## App size

The shop template, built both ways in CI and run in the same Android emulator (Pixel 6, Android 14, December 2026; [`native-apk.yml`](https://github.com/xudikk/mobix/blob/main/.github/workflows/native-apk.yml)):

| | Mobix 0.9 (own client; speed and memory measured with 0.7) | 0.6 (Flet) |
|---|---|---|
| `shop-…-arm64-v8a.apk` (phones) | **38.2 MB** | 57.5 MB |
| `shop-…-x86_64.apk` (emulators) | 39.7 MB | 59.5 MB |
| Memory of the running app (PSS) | **109 MB** | 164 MB |
| Start to first screen, later launches (median, two CI runs) | **3.6 s / 5.0 s** | 4.1 s / 6.9 s |
| First launch after install (two CI runs) | **3.8 s / 6.1 s** | 5.8 s / 7.8 s |
| Python packages installed with `pip install mobix` | **4** (mobix, watchdog, certifi, segno) | 55 |

What fills the arm64 APK (compressed): the Flutter engine ~11.8 MB, Mobix's client compiled for the phone ~6.5 MB, the Python interpreter ~5.9 MB and its OpenSSL and SQLite ~6.7 MB, the Python standard library ~4.7 MB, your app plus Mobix ~0.7 MB. Python is python.org's own Android build (3.14); it exists for 64-bit phones (arm64-v8a) and emulators (x86_64), not for old 32-bit phones. A Kotlin app is a few MB and a plain Flutter app about 10 MB: an embedded Python costs space.

The emulator in CI has no graphics card, so every start there is slow; on a phone both are faster (not measured on a real phone yet). Start-up is read from a screen recording of each launch, the same way for both; it changes with the speed of the CI computer, so two runs are shown. `mobix build aab` makes the Google Play bundle (about 29 MB for the Notes app).

## Onto your phone

```bash
mobix build apk --install       # builds for the phone on the USB cable, installs the app and opens it
```

The phone needs USB debugging (Settings → About phone → tap Build number 7 times, then Developer options). Mobix looks for it before it builds, and builds for its processor. The app's data stays when you install a new version over it.

## Build time

The **first build on a computer downloads the build tools once**: Flutter (a 35 MB git clone of its version, then the Dart SDK, about 220 MB; the 1.9 GB archive only if git is missing), the Android SDK, Java 17 (about 200 MB), plus Gradle's packages. An APK needs no NDK and no CMake: the C bridge to Python comes ready from Mobix's release, and Mobix takes the debug symbols out of Flutter's engine itself (`mobix build aab` still downloads the NDK). A download that breaks goes on where it stopped, and a build that the connection broke runs again by itself; its whole output is in `build/mobix-native/build.log`. Android's SDK licenses are shown in the terminal the first time, for you to accept. The tools are kept in your home folder (`~/flutter/3.47.9`, `~/Android/sdk` or Android Studio's SDK, `~/java`, `~/.gradle`, and Python's Android build in `~/.mobix/python-android`) and shared by every Mobix project, so **later builds download nothing**. If you already have Flutter of the same version on your PATH, or the Android SDK in `ANDROID_HOME`, they are used as they are. `mobix doctor` shows what is already there.

Each project also keeps its last APK in `build/mobix-native/shell`. When only your Python code changed (the usual case), the next `mobix build apk` puts the new code into that APK and signs it again, without Flutter or Gradle: **2–4 seconds** (Windows CI). A new Mobix version, a new `APP_ID`, `APP_NAME`, `VERSION` or `BUILD_NUMBER`, another icon (`assets/icon.png`) or other `ANDROID_PERMISSIONS`, or other CPU types make a full build, which also reuses Gradle's work (11–18 s in CI with warm tools). `mobix build apk --clean` throws everything away and starts over; `MOBIX_FULL_BUILD=1` forces a full build. Before building, Mobix prints which tools it found and which it will download.

## Signing

```bash
mobix sign          # once per app: asks for a password, makes ~/.mobix/keys/<APP_ID>.jks
mobix build apk     # asks for the password, signs the release APK
```

The key lives in your home folder, not in the project, so it never ends up in git. The password is passed to the build tools only through their environment and is never written or printed. **Back up the `.jks` file**: Google Play accepts updates only with the same key. Without a key, `mobix build apk` uses a debug signature, which is fine for installing on your own phone. In CI, set `MOBIX_KEYSTORE` and `MOBIX_KEYSTORE_PASSWORD` from your secrets.

## How it works

```
 your Python  ──►  Mobix (routing, ORM, screens)  ──►  Mobix protocol  ──►  Mobix client (Flutter)
                   only what changed, MessagePack                         ├─ desktop window (runserver)
                                                                          ├─ Mobix Preview on a phone (runserver --phone)
                                                                          └─ Android APK (build)
 your models  ──►  admin website (runserver, mobix admin; stays on your computer)
```

* **Rendering: Mobix's own Flutter client.** Screens are Python objects with Flet's familiar API (`ui.Column`, `ui.Text`, …). Mobix keeps track of what you change and sends only that to its client over a small binary protocol; the client rebuilds only those widgets. Scrolling and animations run entirely in Flutter. The same client draws the desktop preview, Mobix Preview and the APK, so what you see while coding is what ships.
* **On the phone, Python runs inside the APK**: the official CPython Android build from python.org (PEP 738), started by a tiny C bridge. `mobix build apk` copies the client, Python, your project and the Mobix runtime into `build/mobix-native`, and runs the Flutter Android build. There is no Flet and no third-party packager in the way.
* **Three dependencies**: `watchdog` (live reload), `certifi` (HTTPS certificates) and `segno` (the QR code). Flet is an optional extra for the old renderer: `pip install "mobix[flet]"`, then `mobix build apk --flet` or `runserver --web`.
* **Live reload is in-process.** A file watcher re-imports your project's modules and redraws the screens that are open in place, keeping the back stack, in tens of milliseconds. An error shows as a red screen with the traceback; fix and save, and it comes back.
* **Why Flutter and not a Rust renderer?** Flutter's engine already draws at native speed and is what makes the apps look good; what was slow was the layer between Python and Flutter, and that is now Mobix's own. Rust is planned only for hot paths where it measurably helps (it also has to be cross-compiled for Android, so it has to earn its place).

## Speed

Measured with [`benchmarks/orm_bench.py`](https://github.com/xudikk/mobix/blob/main/benchmarks/orm_bench.py) (2,000 rows, SQLite, December 2026, a cloud computer; phones are slower, the ratios hold):

| Operation | 0.2 | 0.3 | |
|---|---|---|---|
| Write 2,000 rows, one `save()` each | 181 ms | 53 ms | 3.4× faster |
| …inside `db.atomic()` | – | 18.6 ms | 9.7× |
| …with `bulk_create()` | – | 9.2 ms | 19.7× |
| Read 2,000 rows | 10.6 ms | 6.9 ms | 1.5× |
| 200 filtered + sorted queries | 85.8 ms | 70.2 ms (29.2 ms with `db_index`) | 1.2× (2.9×) |
| `item.folder` on 2,000 rows | 36.7 ms | 5.0 ms with `select_related` | 7.3× |
| 2,000 `exists()` checks | 108 ms | 10.2 ms | 10.6× |
| `import mobix` | 440 ms | 45 ms | 9.8× |
| App start to first screen (import, load, migrate, draw) | 442 ms | 173 ms | 2.6× |

Where it came from: SQLite in WAL mode with `synchronous=NORMAL`, transactions, `executemany`, one-query relation loading, `SELECT 1 … LIMIT 1` for `exists()`, converting only the columns that need it, and loading Flutter widgets on first use instead of all ~400 at start. Rust was not needed for any of this: the time was in disk syncs and Python imports, not in computation. It will be used where measurements show computation is the bottleneck.
