from mobix.test import TestCase

from .models import {{App}}Item

# Create your tests here. Run them with: python manage.py test


class {{App}}Tests(TestCase):
    def test_index_lists_items(self):
        {{App}}Item.objects.create(name="First")
        screen = self.open("{{app}}:index")
        self.assertIn("First", screen.texts)
