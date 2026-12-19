from mobix import admin

from .models import Book


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ["title", "author", "pages", "read"]
    search_fields = ["title", "author"]
    list_filter = ["read"]
