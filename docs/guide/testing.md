# Testing

Tests look like Django's: a `tests.py` in each app, run with `python manage.py test`.

```python title="notes/tests.py"
from mobix.test import TestCase

from .models import Note


class NoteTests(TestCase):
    def test_list(self):
        Note.objects.create(title="Milk")
        screen = self.open("notes:index")          # a route name or a URL
        self.assertIn("Milk", screen.texts)         # every text on the screen
        screen.tap("Milk")                          # press the button, card or row that shows it
        self.assertEqual(self.app.stack[-1][0].url, "/notes/1/")

    def test_needs_login(self):
        from mobix import auth
        self.login(auth.create_user("ali", "tea-garden-42"))
        self.assertFalse(self.open("notes:secret").error)
```

Every test starts with an empty in-memory database with all tables made. `screen.find(ui.TextField)` returns controls of a type, `screen.error` is `True` when the view raised, and `self.screen` is whatever is shown now.

Say what the phone answers with `phone_answers` (or give a `PhoneError("denied")`); without an answer the call waits, as when the person goes back:

```python
self.page.phone_answers["location"] = (41.31, 69.28)     # also "camera" and "pick", with a list of PhoneFile
```

```bash
python manage.py test               # every app
python manage.py test notes         # one app
```

Each template's `tests.py` is a working example.
