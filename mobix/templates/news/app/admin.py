"""Models of the news app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Article


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ["title", "topic", "author", "featured", "published"]
    search_fields = ["title", "summary"]
    list_filter = ["topic", "featured"]
