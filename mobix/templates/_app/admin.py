from mobix import admin

from .models import {{App}}Item


@admin.register({{App}}Item)
class {{App}}ItemAdmin(admin.ModelAdmin):
    list_display = ["name", "created"]
    search_fields = ["name"]
