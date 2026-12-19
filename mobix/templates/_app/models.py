from mobix import db

# Create your models here. Tables ({{app}}_<model>) are created and updated on start.


class {{App}}Item(db.Model):
    name = db.CharField(max_length=120)
    created = db.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
