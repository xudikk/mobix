"""Screens of the news app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("news.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("article/<int:pk>/", views.article, name="article"),
    path("saved/", views.saved, name="saved"),
    path("settings/", views.news_settings, name="settings"),
]
