"""Every screen of the app, by URL. Open one with request.navigate("name")."""

from mobix import admin, auth, path

import views

urlpatterns = [
    path("/", views.home, name="home"),
    path("/settings", views.app_settings, name="settings"),
    *auth.urls,    # /login, /register, /account
    *admin.urls,   # /admin (staff only; create one with: mobix createsuperuser)
]
