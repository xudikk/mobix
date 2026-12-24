"""``send()``: Firebase Cloud Messaging's HTTP v1 API, with the standard library and ``cryptography`` for one signature."""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ... import http

log = logging.getLogger("mobix.push")

FCM = "https://fcm.googleapis.com"
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
TRIES = 3
PAUSE = 1.0                 # seconds before the second try, twice as long before the third
LONGEST_WAIT = 10.0         # a view may be waiting for send(): Firebase asking for more ends the tries
AT_ONCE = 8


class PushError(Exception):
    """The settings are wrong: nothing can be sent until they are put right."""


@dataclass
class Result:
    """``bool(result)``: every phone was reached (Firebase took the message). ``failed``: (device, why) pairs; try them
    again later with ``send(result.unsent, ..., id=result.id)``."""

    id: str
    sent: int = 0
    removed: int = 0                                    # the app is not on those phones any more
    failed: list[tuple[Any, str]] = field(default_factory=list)

    @property
    def unsent(self) -> list[Any]:
        return [device for device, _ in self.failed]

    def __bool__(self) -> bool:
        return not self.failed


def send(to: Any, title: str, text: str = "", *, route: str | None = None, key: str | None = None,
         channel: str | None = None, ttl: int | None = None, id: str | None = None) -> Result:
    """A notification on all phones of ``to``: a user, a queryset or list of users, or Devices.

    ``route``: the screen a tap opens, like "/orders/4". ``key``: a newer message with the same key takes the place of
    the older one ("order-4"). ``channel``: its name in the phone's notification settings. ``ttl``: seconds Firebase
    keeps it for a phone that is off (four weeks). ``id``: a phone shows a message with the same id only once; give it
    when a task may run twice.
    """
    if route is not None and not route.startswith("/"):
        raise ValueError(f"send(route={route!r}): a screen of the app, like '/orders/4'")
    result = Result(id or uuid.uuid4().hex)
    if not result.id or " " in result.id:
        raise ValueError("send(id=...) can't be empty or have spaces")
    devices = _devices(to)
    if not devices:
        return result
    values = {"mobix_id": result.id, "title": title, "text": text, "route": route, "key": key, "channel": channel}
    android: dict[str, Any] = {"priority": "HIGH"}
    if ttl is not None:
        android["ttl"] = f"{int(ttl)}s"
    message = {"data": {k: str(v) for k, v in values.items() if v}, "android": android}
    firebase = _firebase()
    try:
        firebase.access()                               # wrong settings show here, once, and not for each phone
    except _Unreachable as exc:
        result.failed = [(d, str(exc)) for d in devices]
        return result
    with ThreadPoolExecutor(min(AT_ONCE, len(devices))) as pool:
        answers = list(pool.map(lambda d: firebase.send(d.fid, message), devices))
    for device, answer in zip(devices, answers):
        if answer is None:
            result.sent += 1
        elif answer == "UNREGISTERED":
            type(device).objects.filter(pk=device.pk, fid=device.fid).delete()
            result.removed += 1
        else:
            result.failed.append((device, answer))
    if result.failed:
        log.warning("push %s: %s of %s phones not reached: %s", result.id, len(result.failed), len(devices), result.failed[0][1])
    return result


def _devices(to: Any) -> list[Any]:
    from django.db.models import Model, QuerySet

    from .models import Device

    if isinstance(to, Device):
        return [to]
    if isinstance(to, Model):
        return list(Device.objects.filter(user=to))
    if isinstance(to, QuerySet) and to.model is not Device:
        return list(Device.objects.filter(user__in=to))
    to = list(to)
    users = [u.pk for u in to if not isinstance(u, Device)]
    found = [d for d in to if isinstance(d, Device)] + (list(Device.objects.filter(user__in=users)) if users else [])
    return list({d.fid: d for d in found}.values())


# --------------------------------------------------------------------------
# Firebase
# --------------------------------------------------------------------------

class _Unreachable(Exception):
    pass


def _wait(r: http.Response | None, attempt: int) -> float | None:
    """Seconds until the next try, or None: not now."""
    if attempt + 1 >= TRIES:
        return None
    if r is not None:
        after = next((v for k, v in r.headers.items() if k.lower() == "retry-after"), "")
        if after.isdigit():
            return float(after) if int(after) <= LONGEST_WAIT else None
        if r.status == 429:                             # Google: a minute at least
            return None
    return PAUSE * 2 ** attempt


class _Firebase:
    def __init__(self, credentials: dict[str, Any], url: str) -> None:
        self.url, self.credentials = url.rstrip("/"), credentials
        try:
            self.email, self.project = credentials["client_email"], credentials["project_id"]
            self.token_uri, pem = credentials["token_uri"], credentials["private_key"]
        except KeyError as exc:
            raise PushError(f"MOBIX_PUSH: the credentials have no {exc}. Use the service account's key file, not "
                            "google-services.json") from None
        try:
            from cryptography.hazmat.primitives.serialization import load_pem_private_key
        except ImportError:
            raise PushError('Sending needs one more package: pip install "mobix[push]"') from None
        try:
            self.key = load_pem_private_key(pem.encode(), None)
        except ValueError as exc:
            raise PushError("MOBIX_PUSH: the private key in the credentials can't be read") from exc
        # Only a test's own server is asked without https.
        self.api = http.Client(timeout=15, allow_http=self.url.startswith("http://127.0.0.1:"))
        self.token, self.until = "", 0.0
        self.lock = threading.Lock()

    def _try(self, call: Any) -> http.Response:
        attempt = 0
        while True:
            r, why = None, ""
            try:
                r = call()
                if r.status < 500 and r.status not in (408, 429):
                    return r
                why = f"Firebase answered {r.status}"
            except http.NetworkError as exc:
                why = f"Firebase can't be reached: {exc}"
            pause = _wait(r, attempt)
            if pause is None:
                raise _Unreachable(why)
            time.sleep(pause)
            attempt += 1

    def access(self, refused: str = "") -> str:
        """The access token, good for an hour. ``refused``: one that Firebase no longer takes."""
        with self.lock:
            if self.token and self.token != refused and time.time() < self.until:
                return self.token
            r = self._try(lambda: self.api.post(self.token_uri, data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": self._signed()}))
            data = _json(r)
            if not r.ok or not data.get("access_token"):
                raise PushError("Google refused the credentials in MOBIX_PUSH: "
                                f"{data.get('error_description') or data.get('error') or r.status}")
            self.token = str(data["access_token"])
            self.until = time.time() + float(data.get("expires_in") or 3600) - 60
            return self.token

    def _signed(self) -> str:
        from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
        from cryptography.hazmat.primitives.hashes import SHA256

        part = lambda data: base64.urlsafe_b64encode(data).rstrip(b"=")  # noqa: E731
        now = int(time.time())
        claims = {"iss": self.email, "scope": SCOPE, "aud": self.token_uri, "iat": now, "exp": now + 3600}
        text = part(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + b"." + part(json.dumps(claims).encode())
        return (text + b"." + part(self.key.sign(text, PKCS1v15(), SHA256()))).decode()

    def send(self, fid: str, message: dict[str, Any]) -> str | None:
        """None: Firebase took it. Otherwise why not."""
        body = {"message": {"fid": fid, **message}}

        def post(token: str) -> http.Response:
            return self._try(lambda: self.api.post(f"{self.url}/v1/projects/{self.project}/messages:send", json=body,
                                                   headers={"Authorization": f"Bearer {token}"}))
        try:
            token = self.access()
            r = post(token)
            if r.status == 401:
                r = post(self.access(refused=token))
        except (_Unreachable, PushError) as exc:
            return str(exc)
        if r.ok:
            return None
        error = _json(r).get("error")
        error = error if isinstance(error, dict) else {}
        codes = [d["errorCode"] for d in error.get("details") or [] if isinstance(d, dict) and d.get("errorCode")]
        return codes[0] if codes else f"{error.get('status') or r.status}: {error.get('message') or 'no reason given'}"


def _json(r: http.Response) -> dict[str, Any]:
    try:
        data = r.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


_made: tuple[str, _Firebase] | None = None


def _firebase() -> _Firebase:
    global _made
    from django.conf import settings

    options = getattr(settings, "MOBIX_PUSH", None) or {}
    credentials, url = options.get("CREDENTIALS"), options.get("URL") or FCM
    if not credentials:
        raise PushError('Set MOBIX_PUSH = {"CREDENTIALS": "/path/to/service-account.json"} in settings.py')
    if not isinstance(credentials, dict):
        try:
            with open(credentials, encoding="utf-8") as f:
                credentials = json.load(f)
        except (OSError, ValueError) as exc:
            raise PushError(f"MOBIX_PUSH: {credentials} can't be read: {exc}") from exc
    same = json.dumps([credentials, url], sort_keys=True)
    if _made is None or _made[0] != same:               # one access token for all messages of an hour
        _made = same, _Firebase(credentials, url)
    return _made[1]
