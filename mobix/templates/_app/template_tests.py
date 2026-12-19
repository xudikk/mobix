from mobix.test import TestCase

# Create your tests here. Run them with: python manage.py test


class {{App}}Tests(TestCase):
    def test_first_screen_opens(self):
        screen = self.open("/")
        self.assertFalse(screen.error, screen.texts)
