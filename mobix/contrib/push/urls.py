from django.urls import path

from .views import DeviceView

urlpatterns = [path("", DeviceView.as_view(), name="mobix-push")]
