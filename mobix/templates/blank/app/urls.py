"""Screens of the home app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("home.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("profile/", views.profile, name="profile"),
    path("settings/", views.app_settings, name="settings"),
]
