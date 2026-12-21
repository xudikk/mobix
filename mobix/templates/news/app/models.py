"""Your data. Tables are created and updated automatically on start."""

import datetime as dt

from mobix import db, storage

# topic -> (icon, gradient colours). The screens draw a cover from them until an article has an image.
TOPICS = {
    "Tech": ("memory", ("#6366F1", "#06B6D4")),
    "Science": ("science", ("#0EA5E9", "#10B981")),
    "Business": ("trending_up", ("#F59E0B", "#EF4444")),
    "Sport": ("sports_soccer", ("#22C55E", "#0D9488")),
    "Travel": ("flight_takeoff", ("#EC4899", "#8B5CF6")),
    "Culture": ("theater_comedy", ("#E11D48", "#F97316")),
}


class Article(db.Model):
    title = db.CharField(max_length=200)
    summary = db.TextField()
    body = db.TextField()
    topic = db.CharField(max_length=30, default="Tech")
    author = db.CharField(max_length=80, default="Editorial team")
    minutes = db.IntegerField(default=4)          # reading time
    image = db.CharField(max_length=300, blank=True)
    featured = db.BooleanField(default=False)
    saved = db.BooleanField(default=False)
    published = db.DateTimeField(null=True)

    class Meta:
        ordering = ["-published"]


LOREM = ("Mobix draws this article with the same components you use in your own screens. "
         "Replace the sample data in models.py, or load articles from your API with mobix.http "
         "inside request.background(), and the layout stays the same.\n\n"
         "Every card fades in when the screen opens, pictures fly between screens with ui.Hero, "
         "and the whole app follows THEME in settings.py: clean, material, soft or glass.")


SEEDED = __name__ + ".seeded"   # the storage key that says the sample data was added


def seed():
    """Sample articles, once, on the very first start. Delete this once you load real news.

    It never comes back: a flag in storage remembers it, so "delete all" really empties the app.
    """
    if storage.get(SEEDED):
        return
    if Article.objects.exists():   # an app that ran before this flag existed
        storage.set(SEEDED, True)
        return
    now = dt.datetime.now().replace(microsecond=0)
    rows = [
        ("Phones get a week of battery with the new chips", "Tech", "Aziza Karimova", 5, True, 1),
        ("A telescope spots water on a distant planet", "Science", "Timur Rashidov", 7, True, 3),
        ("Small shops grow faster with simple apps", "Business", "Lola Usmonova", 4, True, 5),
        ("The final ends with a goal in the last minute", "Sport", "Sardor Aliyev", 3, False, 8),
        ("Ten quiet places to visit in the spring", "Travel", "Malika Tosheva", 6, False, 20),
        ("A new museum opens its doors to young artists", "Culture", "Jamshid Qodirov", 4, False, 26),
        ("Why everyone is learning Python this year", "Tech", "Aziza Karimova", 5, False, 30),
    ]
    with db.atomic():
        Article.objects.bulk_create([Article(
            title=t, topic=topic, author=a, minutes=m, featured=f, published=now - dt.timedelta(hours=h),
            summary=t + ". " + LOREM.split(".")[0] + ".", body=LOREM) for t, topic, a, m, f, h in rows])
        storage.set(SEEDED, True)   # in the same transaction: added together, or not at all
