"""Check the local workspace socket before passing it to the gateway."""

import os
import socket
import stat
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    address = "/run/etherlighting-host.sock"
    if (os.getuid() == 0 or os.environ.get("LISTEN_PID") != str(os.getpid())
            or os.environ.get("LISTEN_FDS") != "1" or os.environ.get("LISTEN_FDNAMES") != "ee-workspace"):
        raise SystemExit("The EE host needs its socket and unprivileged service account.")
    info = os.lstat(address)
    if (not stat.S_ISSOCK(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_uid != int(os.environ["EE_RACK_UID"])):
        raise SystemExit("Check the EE rack socket owner and permissions.")
    with socket.socket(fileno=3) as inherited:
        if (inherited.family != socket.AF_UNIX or inherited.getsockname() != address
                or not inherited.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)):
            raise SystemExit("The EE service requires its local listening socket.")
        inherited.set_inheritable(True)
        inherited.detach()
    node = root / "runtime/node"
    os.execv(node, [str(node), str(root / "preview/server.mjs")])


if __name__ == "__main__":
    main()
