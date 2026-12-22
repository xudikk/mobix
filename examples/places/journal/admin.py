"""Models of the journal app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Place


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ["title", "latitude", "longitude", "created"]
    search_fields = ["title"]
