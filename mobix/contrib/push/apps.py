from django.apps import AppConfig


class PushConfig(AppConfig):
    name = "mobix.contrib.push"
    label = "mobix_push"
    verbose_name = "Push notifications"
    default_auto_field = "django.db.models.BigAutoField"
