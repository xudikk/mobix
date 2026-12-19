"""Screens of the {{app}} app. The project's urls.py includes them with include("{{app}}.urls")."""

from mobix import path

from . import views

urlpatterns = [
    path("/{{app}}", views.index, name="{{app}}-index"),
]
