from mobix.urls import path

from . import views

app_name = "library"

urlpatterns = [
    path("", views.book_list, name="index"),
    path("add/", views.add_book, name="add"),
    path("book/<int:pk>/", views.detail, name="detail"),
    path("stats/", views.stats, name="stats"),
    path("settings/", views.library_settings, name="settings"),
]
