"""Screens. A view takes a request (plus URL params) and returns a Screen.

Change anything here while `mobix runserver` is running and save: the
preview window redraws in place.
"""

from mobix import Screen, Tab, ui
from mobix.i18n import _

TABS = [
    Tab("Home", "/", ui.Icons.HOME_OUTLINED, ui.Icons.HOME),
    Tab("Settings", "/settings", ui.Icons.SETTINGS_OUTLINED, ui.Icons.SETTINGS),
]


def home(request):
    return Screen(
        title=_("{{app_name}}"),
        tabs=TABS,
        body=[
            ui.Title(_("Hello, Mobix!")),
            ui.Text(_("Edit views.py and save: this screen updates by itself.")),
            ui.Muted(_("Screens go in urls.py and views.py, data in models.py.")),
        ],
    )


def app_settings(request):
    user = request.user
    account = ui.ListTile(
        leading=ui.Icon(ui.Icons.ACCOUNT_CIRCLE),
        title=ui.Text(user.username if user.is_authenticated else _("Log in")),
        on_click=lambda e: request.navigate("account"),
    )
    return Screen(title=_("Settings"), tabs=TABS, body=[account, ui.LanguagePicker(request)])
