"""Enroll a rack account and a switch, then enable the system service."""

import argparse
import ipaddress
import json
import os
import pwd
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

CONFIG = Path("/etc/etherlighting-host")
UNITS = Path("/etc/systemd/system")


def address(value):
    ip = ipaddress.ip_address(value)
    if ip.is_multicast or ip.is_unspecified or "%" in str(ip):
        raise ValueError("Use an individual numeric address.")
    return str(ip)


def enrollment(data):
    uid = pwd.getpwnam(data["rack_user"]).pw_uid
    if uid < 1000 or uid == 65534:
        raise ValueError("Choose the regular user who signs in to the rack.")
    switch = address(data["switch_address"])
    port = data.get("switch_port", 22)
    pin = data["switch_fingerprint"]
    if type(port) is not int or not 1 <= port <= 65535 or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", pin):
        raise ValueError("Check the switch port and its trusted SSH fingerprint.")
    hosts = [switch]
    values = {"EE_RACK_UID": uid, "EE_SWITCH_ADDRESS": switch, "EE_SWITCH_PORT": port, "EE_SWITCH_FINGERPRINT": pin}
    if data.get("controller_origin"):
        url = urlsplit(data["controller_origin"])
        if (url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None
                or url.path not in ("", "/") or url.query or url.fragment or url.port == 0):
            raise ValueError("Use the numeric HTTPS origin of the local controller.")
        host = address(url.hostname)
        hosts.append(host)
        authority = f"[{host}]" if ":" in host else host
        values["EE_CONTROLLER_ORIGIN"] = f"https://{authority}:{url.port or 443}"
    return uid, values, sorted(set(hosts))


def write_file(path, value, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(value)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("enrollment", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run enrollment with sudo.")
    uid, values, hosts = enrollment(json.loads(args.enrollment.read_text("utf-8")))
    for unit in ("etherlighting-host.socket", "etherlighting-host.service"):
        if subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False).returncode == 0:
            raise SystemExit("Hand off lighting in EE and stop both EE units before changing enrollment.")
    CONFIG.mkdir(mode=0o700, exist_ok=True)
    credential = CONFIG / "login.cred"
    if not credential.exists():
        encrypted = subprocess.run(
            ["systemd-creds", "encrypt", "--name=ee-login.key", "-", "-"],
            input=os.urandom(32), stdout=subprocess.PIPE, check=True,
        ).stdout
        write_file(credential, encrypted, 0o600)
    write_file(UNITS / "etherlighting-host.socket.d/rack.conf", f"[Socket]\nSocketUser={uid}\n".encode())
    write_file(UNITS / "etherlighting-host.service.d/devices.conf",
               ("[Service]\n" + "".join(f"IPAddressAllow={ip}\n" for ip in hosts)).encode())
    write_file(CONFIG / "enrollment.conf", "".join(f"{k}={v}\n" for k, v in values.items()).encode(), 0o600)
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "enable", "--now", "etherlighting-host.socket", "etherlighting-host.service"],
                   check=True)


if __name__ == "__main__":
    main()
