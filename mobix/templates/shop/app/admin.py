"""Models of the shop app in the admin website (mobix runserver → http://127.0.0.1:8000/admin/)."""

from mobix import admin

from .models import CartItem, Category, Order, Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "price", "stock", "category"]
    search_fields = ["name"]
    list_filter = ["category"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["created", "user", "total"]


admin.site.register(Category)
admin.site.register(CartItem)
