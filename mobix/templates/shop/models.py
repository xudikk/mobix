"""Your data. Tables are created and updated automatically on start."""

from mobix import admin, db
from mobix.auth import User


class Category(db.Model):
    name = db.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]


class Product(db.Model):
    name = db.CharField(max_length=120, db_index=True)
    price = db.FloatField(default=0)
    description = db.TextField()
    stock = db.IntegerField(default=0)
    category = db.ForeignKey(Category, null=True)

    class Meta:
        ordering = ["name"]


class CartItem(db.Model):
    product = db.ForeignKey(Product)
    quantity = db.IntegerField(default=1)


class Order(db.Model):
    user = db.ForeignKey(User, null=True)
    total = db.FloatField(default=0)
    items = db.JSONField(null=True)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]


def seed():
    """Sample data on first start. Delete this once you have real products."""
    if Category.objects.exists():
        return
    with db.atomic():
        phones, laptops, audio = Category.objects.bulk_create(
            [Category(name="Phones"), Category(name="Laptops"), Category(name="Audio")])
        Product.objects.bulk_create([
            Product(name="Pixel Lite", price=299, stock=12, category=phones, description="6.1\" screen, 128 GB."),
            Product(name="Galaxy Mini", price=349, stock=8, category=phones, description="Compact and fast."),
            Product(name="AirBook 13", price=899, stock=5, category=laptops, description="13\" laptop, 16 GB RAM."),
            Product(name="ThinkPro 14", price=1099, stock=3, category=laptops, description="Business laptop."),
            Product(name="Buds Pro", price=79, stock=30, category=audio, description="Wireless earbuds."),
            Product(name="Studio Headphones", price=149, stock=10, category=audio, description="Over-ear, 30 h battery."),
        ])


admin.register(Product, list_display=["name", "price", "stock"], search_fields=["name"])
admin.register(Category)
admin.register(Order, list_display=["created", "total"])
