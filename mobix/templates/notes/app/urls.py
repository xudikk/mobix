"""Screens of the notes app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("notes.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("notes/<int:pk>/", views.note_detail, name="note-detail"),
    path("about/", views.about, name="about"),
]
