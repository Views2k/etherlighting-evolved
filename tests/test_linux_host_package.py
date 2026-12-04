import runpy
import tarfile
from pathlib import Path

import pytest

check = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "packaging/linux-host/verify_files.py")
)["check"]


@pytest.mark.parametrize("mode", [0o777, 0o775, 0o6755, 0o644])
def test_rejects_unsafe_runtime_executable(mode):
    node = tarfile.TarInfo("./usr/lib/etherlighting-host/runtime/node")
    node.mode = mode
    with pytest.raises(ValueError, match="mode"):
        check(node)
    node.mode = 0o755
    assert check(node).name == "node"


def test_package_cannot_install_ssh_configuration_or_links_to_it():
    entry = tarfile.TarInfo("./etc/ssh/sshd_config")
    with pytest.raises(ValueError, match="installation path"):
        check(entry)
    entry.name = "usr/lib/etherlighting-host/engine/ssh-config"
    entry.type = tarfile.SYMTYPE
    entry.linkname = "/etc/ssh/sshd_config"
    with pytest.raises(ValueError, match="package link"):
        check(entry)
