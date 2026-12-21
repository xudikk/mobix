"""Your data. Tables are created and updated automatically on start."""

from mobix import db, storage
from mobix.auth import User


class Category(db.Model):
    name = db.CharField(max_length=60, unique=True)
    icon = db.CharField(max_length=40, default="shopping_bag")   # a Material icon name
    color = db.CharField(max_length=7, default="#6366F1")        # picture gradient start
    color2 = db.CharField(max_length=7, default="#8B5CF6")       # picture gradient end

    class Meta:
        ordering = ["pk"]


class Product(db.Model):
    name = db.CharField(max_length=120, db_index=True)
    price = db.FloatField(default=0)
    old_price = db.FloatField(null=True)        # shown crossed out when set
    description = db.TextField()
    stock = db.IntegerField(default=0)
    rating = db.FloatField(default=4.5)
    badge = db.CharField(max_length=20, blank=True)   # "New", "-20%"...
    image = db.CharField(max_length=300, blank=True)  # a URL or assets/ path; empty = a drawn picture
    category = db.ForeignKey(Category, null=True)

    class Meta:
        ordering = ["pk"]


class CartItem(db.Model):
    product = db.ForeignKey(Product)
    quantity = db.IntegerField(default=1)


class Order(db.Model):
    user = db.ForeignKey(User, null=True)
    total = db.FloatField(default=0)
    items = db.JSONField(null=True)
    status = db.CharField(max_length=20, default="Processing")
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]


SEEDED = __name__ + ".seeded"   # the storage key that says the sample data was added


def seed():
    """Sample data, once, on the very first start. Delete this once you have real products.

    It never comes back: a flag in storage remembers it, so "delete all" really empties the app.
    """
    if storage.get(SEEDED):
        return
    if Category.objects.exists() or Product.objects.exists():   # an app that ran before this flag existed
        storage.set(SEEDED, True)
        return
    with db.atomic():
        phones, laptops, audio, watches = Category.objects.bulk_create([
            Category(name="Phones", icon="smartphone", color="#6366F1", color2="#8B5CF6"),
            Category(name="Laptops", icon="laptop_mac", color="#0EA5E9", color2="#2563EB"),
            Category(name="Audio", icon="headphones", color="#F97316", color2="#E11D48"),
            Category(name="Watches", icon="watch", color="#10B981", color2="#0D9488"),
        ])
        Product.objects.bulk_create([
            Product(name="Pixel Lite", price=299, old_price=349, stock=12, rating=4.6, badge="-15%", category=phones,
                    description="A bright 6.1\" screen, 128 GB and a camera that loves low light."),
            Product(name="Galaxy Mini", price=349, stock=8, rating=4.4, category=phones,
                    description="Compact, fast and with a battery that lasts the whole day."),
            Product(name="AirBook 13", price=899, stock=5, rating=4.8, badge="New", category=laptops,
                    description="A 13\" laptop with 16 GB of memory, silent and light as a notebook."),
            Product(name="ThinkPro 14", price=1099, stock=3, rating=4.7, category=laptops,
                    description="A business laptop with a great keyboard and a matte 14\" screen."),
            Product(name="Buds Pro", price=79, old_price=99, stock=30, rating=4.5, badge="Hit", category=audio,
                    description="Wireless earbuds with noise cancelling and 24 hours in the case."),
            Product(name="Studio Headphones", price=149, stock=10, rating=4.9, category=audio,
                    description="Over-ear headphones with a warm sound and a 30 hour battery."),
            Product(name="Pulse Watch", price=199, stock=7, rating=4.3, badge="New", category=watches,
                    description="Heart rate, sleep and workouts on an always-on screen."),
            Product(name="Trail Watch", price=259, stock=4, rating=4.6, category=watches,
                    description="GPS, a compass and 14 days of battery for long trips."),
        ])
        storage.set(SEEDED, True)   # in the same transaction: added together, or not at all
