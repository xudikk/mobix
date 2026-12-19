"""The gallery's screens."""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.cards, name="cards"),
    path("input/", views.inputs, name="input"),
    path("charts/", views.charts, name="charts"),
    path("pages/", views.pages, name="pages"),
]
