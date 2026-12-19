"""Screens of the shop app, by URL. Open one with request.navigate("name").

The project's urls.py mounts them with path("", include("shop.urls")).
"""

from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("product/<int:pk>/", views.product, name="product"),
    path("cart/", views.cart, name="cart"),
    path("orders/", views.orders, name="orders"),
    path("profile/", views.profile, name="profile"),
]
