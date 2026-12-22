"""Starts `python manage.py runserver` of a project without a window and connects like the window.

Checks, on any system (Windows too): runserver starts, refuses a client without the pairing code,
sends the first screen to one with it, and the screen is not Mobix's error screen.

    python runserver_probe.py PROJECT_DIR
"""
import os
import socket
import struct
import subprocess
import sys
import time

from mobix.render.wire import decode, frame

project = sys.argv[1]
port = 8765
env = dict(os.environ, MOBIX_NO_LAUNCH="1", MOBIX_TOKEN="probe-code", MOBIX_PORT=str(port),
           PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
proc = subprocess.Popen([sys.executable, "manage.py", "runserver", "--no-admin"], cwd=project, env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")


def talk(token):
    for _ in range(200):
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=10)
            break
        except OSError:
            time.sleep(0.1)
    else:
        raise SystemExit("runserver never listened")
    hello = {"platform": "windows", "brightness": "light"}
    if token:
        hello["token"] = token
    s.sendall(frame(["hello", hello]))
    data = b""
    try:
        while len(data) < 4 or len(data) < 4 + struct.unpack(">I", data[:4])[0]:
            chunk = s.recv(65536)
            if not chunk:
                return None
            data += chunk
    finally:
        s.close()
    return decode(data[4:4 + struct.unpack(">I", data[:4])[0]])


try:
    assert talk(None) in (None, ["x", "code"]), "a client without the pairing code got the app"
    first = talk("probe-code")
    assert first and first[0] == "p", f"no first screen: {first!r}"
    texts = [d[2].get("value") for d in first[1] if d[1] == "text"]
    print(f"first screen: {len(first[1])} controls, texts: {texts[:8]}")
    assert not any("Traceback" in str(t) or "Error" in str(t) for t in texts), "the error screen was shown"
finally:
    proc.terminate()
    out = proc.communicate(timeout=20)[0]
    print(out[-4000:])
assert "Traceback" not in out, "runserver printed a traceback"
print("runserver probe ok")
