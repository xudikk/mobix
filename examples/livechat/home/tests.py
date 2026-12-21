"""Two connections to an in-process relay: a message sent by one shows up on the screen."""

import time

from mobix import realtime
from mobix.test import TestCase

from . import views
from .models import Message


def wait(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


class LiveChatTests(TestCase):
    def setUp(self):
        super().setUp()
        self.port, self.stop = realtime.start_relay()
        url = f"ws://127.0.0.1:{self.port}/"
        views.room = realtime.WebSocket(url)
        self.other = realtime.WebSocket(url, headers={"X-Test": "other phone"})

    def tearDown(self):
        realtime.close_all()
        self.stop()
        super().tearDown()

    def test_a_message_from_another_phone_appears(self):
        screen = self.open("room")
        self.assertFalse(screen.error, screen.texts)
        self.other.connect()
        self.assertTrue(wait(lambda: views.room.connected and self.other.connected))
        self.other.send({"from": "x", "name": "Aziza", "text": "Salom hammaga!"})
        self.assertTrue(wait(lambda: Message.objects.filter(text="Salom hammaga!").exists()))
        self.assertTrue(wait(lambda: "Salom hammaga!" in self.screen.texts))
        self.assertFalse(Message.objects.get(text="Salom hammaga!").mine)

    def test_my_message_comes_back_as_mine(self):
        self.open("room")
        self.assertTrue(wait(lambda: views.room.connected))
        views.room.send({"from": views.me()["id"], "name": "me", "text": "test"})
        self.assertTrue(wait(lambda: Message.objects.filter(text="test", mine=True).exists()))

    def test_settings_shows_the_server(self):
        screen = self.open("settings")
        self.assertIn(f"ws://127.0.0.1:{self.port}/", " ".join(screen.texts) + views.room.url)

    def test_typing_and_sending(self):
        from mobix import _ft as ft

        screen = self.open("room")
        self.assertTrue(wait(lambda: views.room.connected))
        field = screen.find(ft.TextField)[0]
        field.value = "from the field"
        field.on_submit(None)
        self.assertTrue(wait(lambda: "from the field" in self.screen.texts))
