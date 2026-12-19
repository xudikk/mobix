"""Settings for {{app_name}}. Every name here overrides a Mobix default."""

APP_NAME = "{{app_name}}"
APP_ID = "{{app_id}}"          # Android package name, must be unique on Google Play
VERSION = "0.1.0"
BUILD_NUMBER = 1
ORG_NAME = "{{org_name}}"

ROOT_URLCONF = "urls"
INITIAL_ROUTE = "/"

DATABASE = "db.sqlite3"         # lives in the app's private data folder on the phone

THEME_COLOR = "indigo"          # any Material color name or hex, e.g. "#0ea5e9"
THEME_MODE = "system"           # "light", "dark" or "system"

# Extra packages from PyPI to bundle into the APK (pure Python works best).
REQUIREMENTS = []

# Android permissions, e.g. ["android.permission.CAMERA"]
ANDROID_PERMISSIONS = []
