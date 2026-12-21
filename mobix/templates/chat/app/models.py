"""Your data. Tables are created and updated automatically on start."""

from mobix import db, storage


class Contact(db.Model):
    name = db.CharField(max_length=80)
    status = db.CharField(max_length=120, blank=True)
    online = db.BooleanField(default=False)
    bot = db.BooleanField(default=False)     # answered by get_reply() in views.py

    class Meta:
        ordering = ["pk"]


class Message(db.Model):
    contact = db.ForeignKey(Contact, null=True)
    text = db.TextField()
    mine = db.BooleanField(default=True)
    read = db.BooleanField(default=False)
    created = db.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]


SEEDED = __name__ + ".seeded"   # the storage key that says the sample data was added


def seed():
    """Sample chats, once, on the very first start. Delete this once you have real people.

    It never comes back: a flag in storage remembers it, so "delete all" really empties the app.
    """
    if storage.get(SEEDED):
        return
    if Contact.objects.exists() or Message.objects.exists():   # an app that ran before this flag existed
        storage.set(SEEDED, True)
        return
    with db.atomic():
        bot, aziza, timur, team, lola = Contact.objects.bulk_create([
            Contact(name="Mobix Bot", status="Always here", online=True, bot=True),
            Contact(name="Aziza Karimova", status="Designer", online=True),
            Contact(name="Timur Rashidov", status="On a trip", online=False),
            Contact(name="Product Team", status="5 members", online=True),
            Contact(name="Lola Usmonova", status="Busy", online=False),
        ])
        Message.objects.bulk_create([
            Message(contact=bot, text="Hi! I'm a demo bot. Write me anything.", mine=False, read=False),
            Message(contact=aziza, text="The new screens look great!", mine=False, read=False),
            Message(contact=aziza, text="Can we ship them on Friday?", mine=False, read=False),
            Message(contact=timur, text="See you next week", mine=True, read=True),
            Message(contact=team, text="Standup moved to 10:30", mine=False, read=True),
            Message(contact=lola, text="Thanks, got it", mine=False, read=True),
        ])
        storage.set(SEEDED, True)   # in the same transaction: added together, or not at all
