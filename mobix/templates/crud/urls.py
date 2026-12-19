"""Every screen of the app, by URL. Open one with request.navigate("name")."""

from mobix import admin, auth, path

import views

urlpatterns = [
    path("/", views.contact_list, name="contacts"),
    path("/new", views.contact_new, name="contact-new"),
    path("/<int:pk>", views.contact_edit, name="contact-edit"),
    *auth.urls,
    *admin.urls,
]
