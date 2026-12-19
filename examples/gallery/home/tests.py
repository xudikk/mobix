from mobix.test import TestCase


class GalleryTests(TestCase):
    def test_every_screen_opens(self):
        for route in ("/", "/input/", "/charts/", "/pages/"):
            screen = self.open(route)
            self.assertFalse(screen.error, screen.texts)
