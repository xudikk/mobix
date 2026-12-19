from mobix import db


class Book(db.Model):
    title = db.CharField(max_length=200)
    author = db.CharField(max_length=120)
    pages = db.IntegerField(default=0)
    read = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return self.title
