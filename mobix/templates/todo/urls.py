"""Every screen of the app, by URL. Open one with request.navigate("name")."""

from mobix import admin, auth, path

import views

urlpatterns = [
    path("/", views.all_tasks, name="all"),
    path("/active", views.active_tasks, name="active"),
    path("/done", views.done_tasks, name="done"),
    *auth.urls,
    *admin.urls,
]
