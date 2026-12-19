"""Screens of the contacts app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("contacts.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.contact_list, name="contacts"),
    path("new/", views.contact_new, name="contact-new"),
    path("<int:pk>/", views.contact_edit, name="contact-edit"),
]
