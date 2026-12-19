"""Models of the wallet app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import Budget, Transaction


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ["date", "title", "category", "amount"]
    search_fields = ["title"]
    list_filter = ["category"]


admin.site.register(Budget)
