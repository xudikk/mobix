"""Screens of the chat app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("chat.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.chat, name="chat"),
]
