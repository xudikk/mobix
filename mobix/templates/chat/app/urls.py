"""Screens of the chat app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("chat.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.chats, name="chats"),
    path("chat/<int:pk>/", views.chat, name="chat"),
    path("settings/", views.chat_settings, name="settings"),
]
