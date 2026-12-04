"""Build the Ubuntu x64 host from the pinned CI environment and published rack client."""

import os
import platform
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
from importlib.metadata import version as installed_version
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    if sys.platform != "linux" or platform.machine() != "x86_64":
        raise SystemExit("Build the host on the Ubuntu x64 runner.")
    node = Path(shutil.which("node") or "node").resolve(strict=True)
    expected_python = (ROOT / ".python-version").read_text().strip()
    expected_node = (ROOT / ".node-version").read_text().strip()
    if (not (platform.python_version() + ".").startswith(expected_python + ".")
            or subprocess.check_output([node, "-p", "process.versions.node"], text=True).strip() != expected_node):
        raise SystemExit("Use the repository's Python and Node versions.")
    for _, dep in runpy.run_path(str(ROOT / "tools/hash-requirements.py"))["read_requirements"]():
        if (dep and (not dep.marker or dep.marker.evaluate())
                and not dep.specifier.contains(installed_version(dep.name))):
            raise SystemExit(f"Install the pinned version of {dep.name}.")
    output = ROOT / "outputs/native"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    revision = subprocess.check_output(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, text=True).strip()
    deb = output / f"EtherlightingEvolved-{version}-linux-host-amd64.deb"
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        package = tmp / "package"
        app = package / "usr/lib/etherlighting-host"
        app.mkdir(parents=True)
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", tmp / "dist",
                        "--workpath", tmp / "build", ROOT / "packaging/native-service.spec"], cwd=ROOT, check=True)
        shutil.copytree(tmp / "dist/EEEngine", app / "engine", symlinks=True)
        shutil.copytree(output / "linux-x64", app / "client")
        for name in ("src", "preview", "assets"):
            target = app / name
            target.mkdir()
            for item in (ROOT / name).iterdir():
                if (item.is_file() and item.suffix in {".mjs", ".css", ".html", ".png", ".svg", ".ico", ".webmanifest"}
                        and not item.name.endswith(".test.mjs") and item.name != "logo.png"):
                    shutil.copyfile(item, target / item.name)
        (app / "runtime").mkdir()
        shutil.copyfile(node, app / "runtime/node")
        (app / "runtime/node").chmod(0o755)
        notices = app / "licenses"
        notices.mkdir()
        shutil.copyfile(node.parents[1] / "LICENSE", notices / "Node-LICENSE.txt")
        shutil.copyfile(ROOT / "LICENSE", notices / "EE-LICENSE.txt")
        index = ["Python components"]
        runpy.run_path(str(ROOT / "tools/collect-package-notices.py"))["collect_python"](app, notices, index)
        (notices / "COMPONENTS.txt").write_text("\n".join(index) + "\n")
        for name in ("start.py", "configure.py"):
            shutil.copyfile(HERE / name, app / name)
        units = package / "usr/lib/systemd/system"
        units.mkdir(parents=True)
        for unit in ("etherlighting-host.service", "etherlighting-host.socket"):
            shutil.copyfile(HERE / unit, units / unit)
        applications = package / "usr/share/applications"
        applications.mkdir(parents=True)
        shutil.copyfile(HERE / "etherlighting-rack.desktop", applications / "etherlighting-rack.desktop")
        control = package / "DEBIAN"
        control.mkdir()
        (control / "control").write_text(
            f"Package: etherlighting-host\nVersion: {version}+git{revision}\nArchitecture: amd64\n"
            "Maintainer: Views2k\nSection: net\nPriority: optional\n"
            "Depends: systemd (>= 255), python3 (>= 3.12), libc6 (>= 2.39), libstdc++6, libicu74, "
            "libx11-6, libice6, libsm6, libfontconfig1\n"
            "Description: Etherlighting Evolved switch host and local rack client\n"
        )
        for name in ("preinst", "prerm"):
            shutil.copyfile(HERE / "check-stopped", control / name)
            os.chmod(control / name, 0o755)
        # CI tool caches can contain group- or world-writable binaries. Set package permissions
        # independently of the build account's umask and of the original tool permissions.
        for item in [package, *package.rglob("*")]:
            if not item.is_symlink():
                item.chmod(0o755 if item.is_dir() or item.stat().st_mode & 0o100 else 0o644)
        subprocess.run(["dpkg-deb", "--root-owner-group", "-Zzstd", "-z3", "--build", package, deb], check=True)
        subprocess.run([sys.executable, "-I", HERE / "verify_files.py", deb], check=True)


if __name__ == "__main__":
    main()
