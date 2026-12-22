# Real-time: WebSocket

Live chats, prices, scores, delivery tracking, notifications while the app is open: anything a
server pushes to the phone the moment it happens. Mobix has a WebSocket client built in
(`mobix.realtime`, no extra packages), and it works the same in `mobix runserver` and in the APK.

```python
# chat/views.py
from mobix import Screen, realtime, settings, ui

room = realtime.WebSocket(settings.REALTIME_URL)     # once, at module level: one connection for the app


def chat(request):
    room.listen(request, lambda msg: Message.objects.create(text=msg["text"]))   # then the screen redraws
    field = ui.TextField(expand=True)
    send = lambda e: room.send({"text": field.value})  # dicts and lists go as JSON
    return Screen(title=f"Chat ({room.status})", body=[
        ui.Column([ui.Text(m.text) for m in Message.objects.all()], expand=True),
        ui.Row([field, ui.IconButton(icon=ui.icon("send"), on_click=send)]),
    ])
```

That is all there is to it:

* **`realtime.WebSocket(url, headers=None)`** makes the connection object. Make it at module level.
  The same URL and headers give back the same connection, so live reload does not open a second one.
  `headers` is where a token goes: `headers={"Authorization": f"Bearer {token}"}`.
* **`room.listen(request, on_message=None, on_status=None)`** in a view: for every message,
  `on_message(msg)` runs on the UI thread, then the screen redraws (return `False` to skip the redraw).
  The screen also redraws when the connection opens or drops, so it can show `room.status`.
  Calling it again on a redraw replaces the old listener; a screen that is closed stops listening.
* **`room.send(data)`**: `dict`/`list` go as JSON, `str` as text, `bytes` as binary. While offline it
  is kept (up to 100 messages) and sent when the connection is back.
* **Messages in**: a JSON object or list arrives as a `dict`/`list` (`json=False` keeps text as text),
  other text as `str`, binary as `bytes`. `room.last` is the newest, `room.messages` the newest 50.
* **Staying connected**: it connects on the first `listen` or `send` (or `room.connect()`), sends a
  ping every 20 s, and after a lost network tries again after 1, 2, 4 … up to 30 s.
  `room.status` is `"connecting"`, `"open"` or `"closed"`; `room.error` says why it last failed.
  `room.close()` closes it for good.
* `wss://` uses the phone's and certifi's certificates, like `mobix.http`.

## Try it: `mobix realtime`

```bash
python -m mobix realtime       # a relay on ws://<your IP>:8765/: every message goes to everyone
python -m mobix runserver      # the app; set REALTIME_URL = "ws://127.0.0.1:8765/"
```

The relay is for development (no accounts, no rooms, no limits beyond 16 MB per message). On a
phone, use your computer's address from the first line `mobix realtime` prints, on the same Wi-Fi.
The example `examples/livechat` is a whole chat room built this way: two phones, or the
preview and a phone, see each other's messages at once.

In tests, `port, stop = realtime.start_relay()` runs the relay inside the test process.

## Your server

Any server that speaks WebSocket works. Two common ones:

**Django Channels** (`pip install channels daphne`), a room everyone in it hears:

```python
# consumers.py
from channels.generic.websocket import AsyncJsonWebsocketConsumer


class ChatConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("room", self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        await self.channel_layer.group_discard("room", self.channel_name)

    async def receive_json(self, content):
        await self.channel_layer.group_send("room", {"type": "chat.message", "message": content})

    async def chat_message(self, event):
        await self.send_json(event["message"])

# routing.py: websocket_urlpatterns = [path("ws/chat/", ChatConsumer.as_asgi())]
# the app: realtime.WebSocket("wss://example.com/ws/chat/")
```

**FastAPI**:

```python
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()
clients: set[WebSocket] = set()


@app.websocket("/ws/chat/")
async def chat(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            msg = await ws.receive_json()
            for c in list(clients):
                await c.send_json(msg)
    except WebSocketDisconnect:
        clients.discard(ws)
```

Use `wss://` (TLS) in production, and check who is connecting: send a token in `headers` and
verify it in `connect()` / before `ws.accept()`.

## Notes

* A WebSocket lives while the app runs. When Android stops the app in the background, the
  connection ends; it comes back when the app is opened again. Messages for a closed app need
  push notifications (planned).
* Every message runs your `on_message` and a redraw: for many messages per second (prices),
  keep the newest value and return `False`, and redraw on a timer instead.
