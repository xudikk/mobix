# Build, sign, publish


## App size

Measured on the generated Notes app (CI, December 2026):

| File | Size |
|---|---|
| `notes-…-arm64-v8a.apk` (modern phones) | **56.5 MB** |
| `notes-…-armeabi-v7a.apk` (old 32-bit phones) | 48.3 MB |
| `notes-….aab` (Google Play; each phone downloads only its part) | 72.0 MB |
| one universal APK for all CPUs (before Mobix's defaults) | 144.8 MB |

What fills the arm64 APK (compressed): the Flutter UI code compiled for the phone ~15 MB, the Flutter engine ~12 MB, the Python interpreter and its native modules ~17 MB (OpenSSL, SQLite, zstd, codecs…), the Python standard library ~4 MB, your app plus Mobix and Flet ~2 MB. A Kotlin app is a few MB and a plain Flutter app about 10 MB: an embedded Python costs space. Trimming the interpreter's unused native modules and a leaner Flutter shell are on the roadmap.

## Build time

The **first build on a computer downloads the build tools once**: Flutter (about 1 GB), the Android SDK (about 1 GB) and Java 17 (about 200 MB), plus Gradle's packages. On a slow connection that can take an hour. They are kept in your home folder (`~/flutter/<version>`, `~/Android/sdk` or Android Studio's SDK, `~/java`, `~/.gradle`) and shared by every Mobix project, so **later builds download nothing**. If you already have Flutter of the same version on your PATH, or the Android SDK in `ANDROID_HOME`, they are used as they are. `mobix doctor` shows what is already there.

Each project also keeps its last build in `build/mobix-stage/build`, so the next `mobix build apk` only redoes what changed instead of building the whole Flutter app again. `mobix build apk --clean` throws that away and starts over. Before building, Mobix prints which tools it found and which it will download.

## Signing

```bash
mobix sign          # once per app: asks for a password, makes ~/.mobix/keys/<APP_ID>.jks
mobix build apk     # asks for the password, signs the release APK
```

The key lives in your home folder, not in the project, so it never ends up in git. The password is passed to the build tools only through their environment and is never written or printed. **Back up the `.jks` file**: Google Play accepts updates only with the same key. Without a key, `mobix build apk` uses a debug signature, which is fine for installing on your own phone. In CI, set `MOBIX_KEYSTORE` and `MOBIX_KEYSTORE_PASSWORD` from your secrets.

## How it works

```
 your Python  ──►  Mobix (routing, ORM, screens)  ──►  Flet protocol  ──►  Flutter engine
                                                                           ├─ desktop window (runserver)
                                                                           ├─ phone browser over Wi-Fi (runserver --phone)
                                                                           └─ Android APK (build)
 your models  ──►  admin website (runserver, mobix admin; stays on your computer)
```

* **Rendering: Flutter.** Mobix builds its screens from [Flet](https://flet.dev)'s Python bindings for Flutter widgets. The same Flutter engine draws the desktop preview and the phone app, so what you see while coding is what ships.
* **On the phone, Python runs inside the APK** (CPython embedded by Flet's build pipeline). `mobix build apk` copies your project and the Mobix runtime into `build/mobix-stage`, writes the build metadata from `settings.py` and runs the Flutter Android build.
* **Live reload is in-process.** A file watcher re-imports your project's modules and redraws the screens that are open in place, keeping the back stack, in tens of milliseconds. An error shows as a red screen with the traceback; fix and save, and it comes back.
* **Why not write a new renderer now?** Flutter already gives native-speed UI; the time goes into what Python mobile frameworks lack: Django-style structure and batteries. Rust is planned only for hot paths where it measurably helps (it also has to be cross-compiled for Android, so it has to earn its place).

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
