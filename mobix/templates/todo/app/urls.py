"""Screens of the tasks app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("tasks.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.all_tasks, name="all"),
    path("active/", views.active_tasks, name="active"),
    path("done/", views.done_tasks, name="done"),
]
