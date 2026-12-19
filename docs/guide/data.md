# Data, forms, accounts, admin


## Accounts, forms and admin

New projects come with them turned on:

```python
# mysite/settings.py
INSTALLED_APPS = ["mobix.admin", "mobix.auth", "notes"]
LOGIN_URL = "login"                 # where @login_required sends people (a route name or a URL)

# mysite/urls.py
urlpatterns = [..., path("accounts/", include("mobix.auth.urls"))]   # /accounts/login, /register, /account

# notes/admin.py
@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ["title", "done"]

admin.site.register(Tag)            # default options
```

**The admin is a website, not part of the app.** `python manage.py runserver` starts it next to the preview and prints its address, http://127.0.0.1:8000/admin/ (or run only `mobix admin`). Open it in your browser and sign in with an account from `python manage.py createsuperuser`. Models are grouped by app; every registered model gets a list with search, filters and pages, and add, edit and delete forms; users get a "new password" field and passwords are never shown. It works on the project's development database. Nothing of it goes into the APK and the phone app has no admin screens; if your app needs its own management screens, build them as normal Mobix screens.

`ModelAdmin` options: `list_display`, `search_fields`, `list_filter` (boolean and foreign key fields), `fields`, `exclude`, `readonly_fields`, `ordering`, `list_per_page`, `icon` (sidebar icon: `users`, `box`, `cart`, `receipt`, `note`, `tag`, `folder`, `chat`, `check`, `contacts`, `star`, `table`; guessed from the model name when left out). `admin.site.register()`, `admin.site.unregister()`, `admin.site.is_registered()` work as in Django.

```python
from mobix import Screen, auth, forms, ui

@auth.login_required                       # not logged in -> login screen -> back here
def profile(request):
    return Screen(title=request.user.username)

class FeedbackForm(forms.Form):
    email = forms.EmailField()
    rating = forms.IntegerField(min_value=1, max_value=5)
    message = forms.TextField(required=False)

def feedback(request):
    form = FeedbackForm()
    def send(e):
        if form.is_valid():                # errors appear under the fields
            save(form.cleaned_data)
    return Screen(title="Feedback", body=[*form.controls, ui.FilledButton("Send", on_click=send)])
```

`forms.model_form(Note, fields=[...])` or `class NoteForm(forms.ModelForm)` builds a form from a model, with `form.save()`.

## Security

- **Passwords**: salted scrypt hashes (OWASP parameters), checked in constant time. Weak, all-number and common passwords are refused.
- **Logins**: 5 wrong passwords for a username pause logins for 5 minutes. Unknown usernames take as long as known ones, so they can't be guessed by timing. A session lasts `SESSION_DAYS` and only a SHA-256 hash of its token is stored.
- **Database**: every value goes through SQLite parameters; field and table names come only from your models, so queries can't be injected.
- **Errors**: tracebacks show only in `runserver`; a built app shows a short message.
- **Redirects** after login only go to screens inside the app.
- **Admin website**: listens on 127.0.0.1 only and refuses other Host headers (no DNS rebinding); active staff accounts only, with the same password checks and login limit; HttpOnly, SameSite=Strict session cookie of which only a hash is kept; a CSRF token and an Origin check on every form; a strict Content-Security-Policy with no scripts at all, X-Frame-Options DENY and no-store; tracebacks never reach the browser.
- **Signing keys** stay outside the project; passwords are never written or printed.
- **`mobix check`** flags placeholder app ids, a missing upload key, secrets in code (anything in an APK can be read) and permissions Google Play asks you to justify.
