# Preview and phone


## The phone preview

`mobix runserver` opens a frameless, transparent window shaped like a phone: rounded body, status bar with a live clock, signal, Wi-Fi and battery, a punch-hole camera or Dynamic Island, and the gesture bar. The screen has the device's real size in logical pixels (Pixel 7: 412×915, iPhone 15: 393×852). Esc works as Android Back, the status bar drags the window, and the small × on the frame closes it.

```bash
mobix runserver --device iphone15    # pixel7 (default), iphone15, small, fold
mobix runserver --no-frame           # a plain window
```

Set `PREVIEW_DEVICE` in `settings.py` to make a device your default. On a small screen the preview window scales the phone down to fit the screen's height; **Ctrl +**, **Ctrl −** and **Ctrl 0** zoom it, and Mobix remembers the size (`MOBIX_PREVIEW_ZOOM=0.8` sets it by hand).

**It moves like a phone.** The phone body is drawn once and stays. Opening a screen slides it in from the right while the one below moves a little to the left, like Android; Back slides it out and the screen underneath is exactly as you left it (scroll position, typed text). Switching tabs, `request.refresh()` and hot reload redraw the screen in place: nothing closes and opens again. In the built app the same rule holds: a refresh changes the page that is already open instead of pushing a new one.

## On your real phone, over Wi-Fi

```bash
mobix runserver --phone
```

prints your computer's address with a pairing code (like `192.168.1.20:8550/k3m9qxa2fd`) and a QR code. Install **Mobix Preview** on the phone once (`mobix-preview.apk` from the GitHub release of your Mobix version), then scan the QR code with the camera or type the address in Mobix Preview (phone and computer on the same Wi-Fi). The app runs on the phone at its real size, with real touch and the real keyboard, drawn by the same client as your APK. The phone-shaped window opens on the computer as well. Every save reloads both. No APK of your app is built. The pairing code is new every run and only a phone that shows it gets the app, so others on the same Wi-Fi can't open it. `--no-window` serves phones only. (The browser version of the old renderer is still there: `pip install "mobix[flet]"` and `mobix runserver --web --phone`.)
