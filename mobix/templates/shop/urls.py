"""Every screen of the app, by URL. Open one with request.navigate("name")."""

from mobix import auth, path

import views

urlpatterns = [
    path("/", views.catalog, name="catalog"),
    path("/product/<int:pk>", views.product, name="product"),
    path("/cart", views.cart, name="cart"),
    path("/orders", views.orders, name="orders"),
    *auth.urls,
]
