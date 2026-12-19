"""AnonymousUser without importing the auth models (used when mobix.auth is off)."""


class AnonymousUser:
    pk = id = None
    username = ""
    email = ""
    is_active = False
    is_staff = False
    is_authenticated = False
    is_anonymous = True

    def __str__(self) -> str:
        return "AnonymousUser"

    def __bool__(self) -> bool:
        return False
