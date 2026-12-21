"""Register your models here to manage them in the admin website.

    from mobix import admin
    from .models import Item

    @admin.register(Item)
    class ItemAdmin(admin.ModelAdmin):
        list_display = ["name", "done"]
"""

from mobix import admin  # noqa: F401
