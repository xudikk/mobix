"""Your data. Tables are created and updated automatically on start."""

import datetime as dt

from mobix import db, storage

# name -> (icon, colour). Add your own; the screens pick them up.
CATEGORIES = {
    "Food": ("restaurant", "#F97316"),
    "Transport": ("directions_car", "#0EA5E9"),
    "Shopping": ("shopping_bag", "#EC4899"),
    "Bills": ("receipt_long", "#8B5CF6"),
    "Fun": ("sports_esports", "#10B981"),
    "Health": ("favorite", "#EF4444"),
    "Salary": ("payments", "#22C55E"),
    "Other": ("category", "#64748B"),
}


class Transaction(db.Model):
    title = db.CharField(max_length=80)
    amount = db.FloatField(default=0)          # negative = spent, positive = received
    category = db.CharField(max_length=30, default="Other")
    date = db.DateTimeField(null=True)

    class Meta:
        ordering = ["-date"]

    def save(self, *args, **kwargs):
        if self.date is None:
            self.date = dt.datetime.now().replace(microsecond=0)
        return super().save(*args, **kwargs)


class Budget(db.Model):
    category = db.CharField(max_length=30, unique=True)
    limit = db.FloatField(default=0)


SEEDED = __name__ + ".seeded"   # the storage key that says the sample data was added


def seed():
    """Sample money, once, on the very first start. Delete this once you track your own.

    It never comes back: a flag in storage remembers it, so "delete all" really empties the app.
    """
    if storage.get(SEEDED):
        return
    if Transaction.objects.exists() or Budget.objects.exists():   # an app that ran before this flag existed
        storage.set(SEEDED, True)
        return
    now = dt.datetime.now().replace(microsecond=0, second=0)
    day = dt.timedelta(days=1)
    sample = [
        ("Salary", 2400, "Salary", 6), ("Groceries", -64.2, "Food", 6), ("Metro card", -20, "Transport", 5),
        ("Coffee", -4.5, "Food", 5), ("Electricity", -58, "Bills", 4), ("Cinema", -18, "Fun", 4),
        ("Sneakers", -89.9, "Shopping", 3), ("Lunch", -12.8, "Food", 3), ("Taxi", -9.4, "Transport", 2),
        ("Pharmacy", -23.1, "Health", 2), ("Freelance", 350, "Salary", 1), ("Dinner out", -41, "Food", 1),
        ("Internet", -25, "Bills", 0), ("Coffee", -3.9, "Food", 0),
    ]
    with db.atomic():
        Transaction.objects.bulk_create([Transaction(title=t, amount=a, category=c, date=now - n * day - dt.timedelta(
            hours=i % 5)) for i, (t, a, c, n) in enumerate(sample)])   # never in the future
        Budget.objects.bulk_create([Budget(category="Food", limit=300), Budget(category="Shopping", limit=150),
                                    Budget(category="Fun", limit=80), Budget(category="Transport", limit=60)])
        storage.set(SEEDED, True)   # in the same transaction: added together, or not at all
