"""Push notifications to Mobix apps, from a Django server.

    # settings.py of your server                      pip install "mobix[push]"
    INSTALLED_APPS = [..., "rest_framework", "mobix.contrib.push"]
    MOBIX_PUSH = {"CREDENTIALS": "/etc/myshop/firebase.json"}      # Firebase console: Service accounts, new key

    # urls.py
    path("api/push/", include("mobix.contrib.push.urls"))          # PUSH_URL of the app; then: manage.py migrate

    from mobix.contrib.push import send

    send(order.customer, "Order ready", "Table 4", route=f"/orders/{order.pk}")
"""

from .fcm import PushError, Result, send

__all__ = ["send", "Result", "PushError"]
