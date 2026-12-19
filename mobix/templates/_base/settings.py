"""Settings for {{app_name}}. Every name here overrides a Mobix default."""

APP_NAME = "{{app_name}}"
APP_ID = "{{app_id}}"          # Android package name, must be unique on Google Play
VERSION = "0.1.0"
BUILD_NUMBER = 1
ORG_NAME = "{{org_name}}"

# Built-in apps: accounts (login, sign up) and the admin website
# (mobix runserver prints its address; it opens in your browser, not in the app).
INSTALLED_APPS = ["mobix.auth", "mobix.admin"]

ROOT_URLCONF = "urls"
INITIAL_ROUTE = "/"

DATABASE = "db.sqlite3"         # lives in the app's private data folder on the phone

# Accounts
LOGIN_ROUTE = "/login"
LOGIN_REDIRECT = "/"
SESSION_DAYS = 30               # how long a login lasts on the device
AUTH_ALLOW_REGISTER = True      # show "Create an account" on the login screen
PASSWORD_MIN_LENGTH = 8

LANGUAGE = "en"                 # default language; translations live in locale/<code>.json
LANGUAGES = ["en", "uz", "ru"]

THEME_COLOR = "indigo"          # any Material color name or hex, e.g. "#0ea5e9"
THEME_MODE = "system"           # "light", "dark" or "system"

# Extra packages from PyPI to bundle into the APK (pure Python works best).
REQUIREMENTS = []

# Android permissions, e.g. ["android.permission.CAMERA"]
ANDROID_PERMISSIONS = []
