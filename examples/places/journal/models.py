"""Data models of the journal app. Tables are created and updated automatically when the app starts.

To keep the places on your server too, add SYNC_URL to settings.py and register the model:

    from mobix import sync

    @sync.register("places/")          # docs/guide/sync.md has the Django side
    class Place(db.Model): ...
"""

from mobix import db


class Place(db.Model):
    title = db.CharField(max_length=100)
    photo = db.CharField(max_length=500, null=True)      # the path from photo.save("photos")
    latitude = db.FloatField(null=True)
    longitude = db.FloatField(null=True)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return self.title
