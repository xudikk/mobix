"""Screens. A view takes a request (plus URL params) and returns a Screen.

Change anything here while `mobix runserver` is running and save: the
preview window redraws in place. The look comes from THEME in settings.py.
"""

from mobix import Screen, Tab, auth, settings, ui
from mobix.i18n import _

TABS = [
    Tab("Home", "/", "home"),
    Tab("Profile", "/profile", "person"),
    Tab("Settings", "/settings", "settings"),
]


def home(request):
    steps = [
        ("edit_note", _("Edit views.py"), _("Save the file: this screen updates by itself.")),
        ("alt_route", _("Add a screen"), _("A function in views.py and a path() in urls.py.")),
        ("palette", _("Pick a look"), _("THEME in settings.py: clean, material, soft or glass.")),
        ("android", _("Build the APK"), _("mobix build apk, then install it on your phone.")),
    ]
    return Screen(appbar=False, tabs=TABS, body=ui.Stagger([
        ui.Header(_("{{app_name}}"), _("Hello, Mobix!"), trailing=[ui.IconAction("notifications")]),
        ui.Promo(_("Your app is running"), _("Everything you see is Python, drawn by Flutter."),
                 _("Try the themes"), icon=ui.icon("rocket_launch"),
                 on_action=lambda e: request.navigate("settings", replace=True)),
        ui.Row([ui.StatCard(_("Screens"), "3", icon="layers"),
                ui.StatCard(_("Themes"), "4", icon="palette")], spacing=12),
        ui.Section(_("Get started")),
        *[ui.ListItem(title, text, icon=icon) for icon, title, text in steps],
    ], step=0.05))


def profile(request):
    user = request.user
    name = user.username if user.is_authenticated else _("Guest")

    def logout(e):
        auth.logout(request)
        request.refresh()

    account = (ui.SettingsItem(_("Log out"), "logout", on_click=logout, danger=True) if user.is_authenticated else
               ui.SettingsItem(_("Log in"), "login", on_click=lambda e: request.navigate("login", next="/profile")))
    return Screen(title=_("Profile"), tabs=TABS, body=ui.Stagger([
        ui.ProfileHeader(name, user.email if user.is_authenticated and user.email else _("Not logged in"),
                         stats=[(_("Projects"), 3), (_("Followers"), "1.2k"), (_("Following"), 180)]),
        ui.SettingsGroup([
            ui.SettingsItem(_("Edit profile"), "edit", on_click=lambda e: request.navigate("account")),
            ui.SettingsItem(_("Notifications"), "notifications", switch=True),
            ui.SettingsItem(_("Privacy"), "lock", on_click=lambda e: request.toast(_("Coming soon"))),
        ], _("Account")),
        ui.SettingsGroup([account]),
    ]))


def app_settings(request):
    return Screen(title=_("Settings"), tabs=TABS, body=ui.Stagger([
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                          ui.Container(ui.LanguageSwitch(request), padding=ui.Padding.only(left=10, right=10,
                                                                                           bottom=10))],
                         _("Appearance")),
        ui.SettingsGroup([ui.Container(ui.ThemePicker(request), padding=12)], _("Theme (try them live)")),
        ui.SettingsGroup([ui.SettingsItem(_("Version"), "info", value=settings.VERSION)], _("About")),
    ]))
