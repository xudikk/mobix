# Preview and phone


## The phone preview

`mobix runserver` opens a frameless, transparent window shaped like a phone: rounded body, status bar with a live clock, signal, Wi-Fi and battery, a punch-hole camera or Dynamic Island, and the gesture bar. The screen has the device's real size in logical pixels (Pixel 7: 412×915, iPhone 15: 393×852). Esc works as Android Back, the status bar drags the window, and the small × on the frame closes it.

```bash
python -m mobix runserver --device iphone15  # pixel7 (default), iphone15, small, fold
python -m mobix runserver --no-frame  # a plain window
```

Set `PREVIEW_DEVICE` in `settings.py` to make a device your default. On a small screen the preview window scales the phone down to fit the screen's height; **Ctrl +**, **Ctrl −** and **Ctrl 0** zoom it, and Mobix remembers the size (`MOBIX_PREVIEW_ZOOM=0.8` sets it by hand).

**It moves like a phone.** The phone body is drawn once and stays. Opening a screen slides it in from the right while the one below moves a little to the left, like Android; Back slides it out and the screen underneath is exactly as you left it (scroll position, typed text). Switching tabs, `request.refresh()` and hot reload redraw the screen in place: nothing closes and opens again. In the built app the same rule holds: a refresh changes the page that is already open instead of pushing a new one.

## On your real phone, over Wi-Fi

```bash
python -m mobix runserver --phone  # over Wi-Fi: scan the QR code
python -m mobix runserver --usb  # over the USB cable: no Wi-Fi, no firewall, opens by itself
```

**`--phone`** prints a QR code and an address like `http://192.168.1.20:8550/k3m9qxa2fd`. Scan it with the phone's camera (phone and computer on the same Wi-Fi): a page opens with **Open the app** and, for the first time, **Install Mobix Preview**. The app runs on the phone at its real size, with real touch and the real keyboard, drawn by the same client as your APK. The phone-shaped window opens on the computer as well, every save reloads both, and no APK of your app is built. When you stop `runserver` the phone waits, and it opens the app again by itself when the server is back. The code after the `/` belongs to the project and stays the same (`--new-code` makes a new one); without it nobody else on the Wi-Fi gets in. Pictures from `assets/` are sent to the phone when it asks for them. `--no-window` serves phones only.

**`--usb`** needs USB debugging on the phone (Settings → About phone → tap Build number 7 times, then Developer options → USB debugging) and Android's `adb`, which `mobix build apk` has already installed. Mobix installs Mobix Preview, opens the app on the phone and connects it through the cable.

**If the phone can't connect**, both sides say why. Most often it is one of these:

- *Windows Firewall.* Mobix looks at its rules, and asks before it opens the port for your own network (Windows then asks you to confirm). Answering no prints the command to do it by hand.
- *Another network.* The phone is on mobile data, a guest Wi-Fi or a VPN. The phone shows both addresses when they don't match.
- *A router that keeps devices apart* (offices, cafés, hotels): use `--usb`.
- *"App not installed"* when updating Mobix Preview from 0.7.3 or older: remove the old one from the phone once. From 0.8.0 on, updates install over it.

## When Windows blocks .exe files

Smart App Control in Windows 11, and the app rules of some companies and schools, stop programs without a signature. The small `.exe` files that `pip` makes have none (`mobix.exe`, and `django-admin.exe` or `pip.exe` just the same), and neither has Mobix's own preview window. You don't need to turn the protection off:

- **Start everything through Python**, which is signed:

  ```bash
  python -m pip install mobix
  python -m mobix new mysite
  cd mysite
  python manage.py runserver
  ```

  Django has the same way around `django-admin.exe`: `python -m django startproject mysite`.
- **The preview opens by itself in an app window of Microsoft Edge** (or Chrome) when Windows blocks Mobix's own window. `runserver` says so in one line. It is the same Flutter client with the same live reload, taps and keyboard; it can't stay on top of other windows. The page is served only to this computer, with a key that works once.

The browser window also opens on a Mac or Linux computer when Mobix's own window is missing or doesn't start, and `python manage.py runserver --web` asks for it. The first time, Mobix downloads that preview (7 MB) from its GitHub release.

A phone's browser, without Mobix Preview, still needs the old renderer: `pip install "mobix[flet]"` and `mobix runserver --web --phone`.
