"""Check the files and access modes dpkg will actually install."""

import posixpath
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath

APP = PurePosixPath("usr/lib/etherlighting-host")
SYSTEM_FILES = {
    PurePosixPath("usr/lib/systemd/system/etherlighting-host.service"),
    PurePosixPath("usr/lib/systemd/system/etherlighting-host.socket"),
    PurePosixPath("usr/share/applications/etherlighting-rack.desktop"),
}
PARENT_DIRS = {parent for path in SYSTEM_FILES | {APP} for parent in path.parents}
EXECUTABLES = {APP / name for name in ("runtime/node", "engine/EEEngine", "client/EtherlightingEvolved")}


def check(entry):
    path = PurePosixPath(entry.name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Invalid package path: {path}")
    if not (path.is_relative_to(APP) or (entry.isdir() and path in PARENT_DIRS) or path in SYSTEM_FILES):
        raise ValueError(f"Unexpected installation path: {path}")
    if entry.uid or entry.gid:
        raise ValueError(f"Expected root ownership: {path}")
    if path in SYSTEM_FILES | EXECUTABLES and not entry.isfile():
        raise ValueError(f"Expected a regular file: {path}")
    if entry.issym() or entry.islnk():
        base = path.parent if entry.issym() else PurePosixPath(".")
        target = PurePosixPath(posixpath.normpath(str(base / entry.linkname)))
        if not path.is_relative_to(APP) or not target.is_relative_to(APP):
            raise ValueError(f"Invalid package link: {path}")
    elif entry.isfile() or entry.isdir():
        if entry.mode & 0o7022 or (entry.isdir() or path in EXECUTABLES) and entry.mode != 0o755:
            raise ValueError(f"Unsafe package mode {entry.mode:o}: {path}")
    else:
        raise ValueError(f"Unexpected package file type: {path}")
    return path


def verify(package):
    seen = set()
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", package], stdout=subprocess.PIPE) as reader:
        try:
            with tarfile.open(fileobj=reader.stdout, mode="r|") as archive:
                for member in archive:
                    seen.add(check(member))
        finally:
            reader.stdout.close()
        if reader.wait() or not (SYSTEM_FILES | EXECUTABLES).issubset(seen):
            raise ValueError("Incomplete rack host package.")
    print("Verified installed paths, ownership, executable modes and package links.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
