"""Screens of the wallet app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("wallet.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("stats/", views.stats, name="stats"),
    path("transactions/", views.transactions, name="transactions"),
    path("add/", views.add, name="add"),
    path("settings/", views.wallet_settings, name="settings"),
]
