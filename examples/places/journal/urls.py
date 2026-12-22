from mobix.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("places/<int:pk>/", views.place, name="place"),
    path("reminder/", views.reminder, name="reminder"),
    path("web/", views.web, name="web"),
    path("video/", views.video, name="video"),
]
