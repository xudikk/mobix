"""Screens of the chat app, by URL."""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.chat_room, name="room"),
    path("settings/", views.app_settings, name="settings"),
]
