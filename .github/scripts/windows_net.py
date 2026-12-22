"""On Windows: this computer's addresses, and what Mobix sees of Windows Firewall as its rules change."""
import subprocess
import time

from mobix import _net

PORT = 8550


def netsh(*args):
    r = subprocess.run(["netsh", "advfirewall", *args], capture_output=True, text=True)
    print("netsh", " ".join(args)[:90], "->", r.returncode, r.stdout.strip()[:80])


adapters = _net._windows_adapters()
print("adapters:", adapters)
print("addresses:", _net.addresses())
assert adapters and any(gateway for _, _, _, gateway in adapters), "no adapter with a gateway was read"
netsh("set", "allprofiles", "state", "on")
start = time.time()
seen = [_net.firewall_status(PORT)]
print(f"status: {seen[0]} in {time.time() - start:.1f} s, python: {_net._python_exe()}")
netsh("firewall", "add", "rule", "name=py", "dir=in", "action=block", "protocol=TCP", f"program={_net._python_exe()}")
seen.append(_net.firewall_status(PORT))
for command in _net.firewall_commands(PORT, blocked=True):       # the very commands Mobix runs as administrator
    print(command)
    subprocess.run(["cmd.exe", "/c", command], check=True)
seen.append(_net.firewall_status(PORT))
netsh("firewall", "delete", "rule", f"name=Mobix {PORT}")
seen.append(_net.firewall_status(PORT))
print("seen:", seen)
assert seen[1:] == ["block", "allow", "none"], seen
