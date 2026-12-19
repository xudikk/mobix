"""Every screen of the app, by URL. Open one with request.navigate("name")."""

from mobix import admin, auth, path

import views

urlpatterns = [
    path("/", views.home, name="home"),
    path("/notes/<int:pk>", views.note_detail, name="note-detail"),
    path("/about", views.about, name="about"),
    *auth.urls,    # /login, /register, /account
    *admin.urls,   # /admin (staff only; create one with: mobix createsuperuser)
]
