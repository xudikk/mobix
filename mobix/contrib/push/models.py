from django.conf import settings
from django.db import models


class Device(models.Model):
    """One app on one phone, and the person who is logged in there."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mobix_devices")
    fid = models.CharField(max_length=255, unique=True)         # Firebase's installation id
    created = models.DateTimeField(auto_now_add=True)
    seen = models.DateTimeField(auto_now=True)                  # the app was opened then, give or take a week

    def __str__(self) -> str:
        return f"{self.user} {self.fid[:6]}…"
