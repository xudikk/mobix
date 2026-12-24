# Push: how it is made, and why

What was compared before `mobix.push` was written (December 2026), and what was decided.

## The ways to reach a closed app

| | Reaches a closed app | Battery | Needs | Verdict |
|---|---|---|---|---|
| **Firebase Cloud Messaging (FCM)** | yes, within seconds | none of its own: all apps share the one connection of Google Play services | a free Firebase project; Google Play services on the phone | **chosen** |
| UnifiedPush (ntfy and others) | yes | one connection, of the distributor app | a second app that each person installs and lets run in the background | good for F-Droid apps, too much to ask of everybody else |
| Huawei Push Kit | on Huawei phones | like FCM | another account, another SDK | may be added next to FCM later |
| Our own WebSocket (`mobix.realtime`) in a service that never stops | while Android lets it live | a connection of its own all day, and an icon that stays in the status bar | nothing | no: Android and the phone makers work against it |
| Asking the server now and then (`SYNC_BACKGROUND`) | every 15 minutes at best, often hours | small | nothing | there already, for data and not for news that can't wait |

## What was decided

- **Only apps that want it get it.** `PUSH_URL` in the settings and Firebase's `google-services.json` in the project put the Firebase library into the APK. All other apps stay as they are, without a line of Google's code.
- **No Gradle plugin of Google's.** `mobix build` reads `google-services.json` and writes the four values the library needs, as Firebase's documentation allows.
- **Nothing goes to Google before the person agrees.** Firebase's automatic start is off. `push.register(request)` asks for the permission, and only then the phone gets its address.
- **The address is Firebase's installation id (`fid`).** The older registration tokens (`getToken`) are deprecated since June 2026.
- **Messages carry data only, and the app itself draws the notification**, natively, without starting Python. So a tap opens a screen with the same key that protects `request.notify` (no other app can open screens), and a message that arrives twice is shown once: each has an `id`, and the phone remembers the last fifty.
- **The server's side is a small Django app**, `mobix.contrib.push`: one table, one address, one function `send()`. It speaks FCM's HTTP v1 API with Python's own `urllib`. Only signing Google's access request needs a package, `cryptography`, on the server alone (`pip install "mobix[push]"`). `firebase-admin` would bring a dozen more.

## When something goes wrong

| What | What happens |
|---|---|
| The phone is offline while registering | Firebase can't give it an address: `on_error` gets `failed`, call `register()` again |
| Your server is down or unreachable while registering | the app tries again while it is open, and at each start, until your server has the address |
| The phone is offline when you send | Firebase keeps the message (`ttl`, four weeks unless you say less) |
| Firebase is down (5xx) or unreachable | `send()` tries three times, then lists the phones in `result.failed` |
| Too many messages (429) | not tried again at once, unless Firebase names a wait of a few seconds |
| The app was uninstalled (`UNREGISTERED`) | the phone is removed from the table |
| An answer from Firebase got lost, so it is sent again | same `id`: shown once |
| The person logs out | the phone stops showing messages at once, also without internet |
