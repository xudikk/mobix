from mobix.test import TestCase

from .models import Book


class BookTests(TestCase):
    def test_list_and_detail(self):
        Book.objects.create(title="Dune", author="Frank Herbert", pages=600)
        screen = self.open("library:index")
        self.assertIn("Dune", screen.texts)
        screen.tap("Dune")
        self.assertIn("Mark as read", self.screen.texts)
