from mobix.urls import include, path

urlpatterns = [
    path("", include("library.urls")),
    path("accounts/", include("mobix.auth.urls")),
]
