from mobix.phone import PhoneError, PhoneFile
from mobix.test import TestCase

from .models import Place


class JournalTests(TestCase):
    def test_every_screen_opens(self):
        p = Place.objects.create(title="Chorsu", latitude=41.32, longitude=69.23)
        for url in ("/", f"/places/{p.pk}", "/reminder", "/web", "/video"):
            screen = self.open(url)
            self.assertFalse(screen.error, screen.texts)

    def test_where_i_am(self):
        self.page.phone_answers["location"] = (41.3111, 69.2797)     # what the phone would say
        self.open("/").tap("I am here")
        self.assertEqual(Place.objects.first().latitude, 41.3111)

    def test_a_photo_without_a_position(self):
        import tempfile

        with tempfile.TemporaryDirectory() as data:
            import os

            taken = os.path.join(data, "taken.jpg")
            open(taken, "wb").close()
            os.environ["MOBIX_DATA_DIR"] = data
            try:
                self.page.phone_answers.update(camera=[PhoneFile(taken, "photo.jpg")], location=PhoneError("denied"))
                self.open("/").tap("Take a photo")
                self.assertTrue(os.path.exists(Place.objects.first().photo))
            finally:
                del os.environ["MOBIX_DATA_DIR"]
        self.assertIn("Position unknown", self.screen.texts)

    def test_a_reminder(self):
        self.open("/").tap("Remind me")
        method, item = self.page.actions[-1]
        self.assertEqual((method, item["route"], item["id"]), ("notify", "/reminder", 1))
