"""Every screen of the app, by URL. Open one with request.navigate("name")."""

from mobix import admin, auth, path

import views

urlpatterns = [
    path("/", views.chat, name="chat"),
    *auth.urls,
    *admin.urls,
]
