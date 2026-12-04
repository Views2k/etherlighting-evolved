import os
import sys
import uuid

import pytest

from etherlighting_evolved import credentials
from etherlighting_evolved.app_lock import AlreadyRunningError, AppInstanceLock
from etherlighting_evolved.controller import ControllerError, controller_origin
from etherlighting_evolved.credentials import CredentialStoreError, SavedLogin


def test_host_credentials_are_scoped_to_host_and_login_type(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("EE_SYSTEMD_HOST", "1")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    key = tmp_path / "ee-login.key"
    key.write_bytes(os.urandom(32))
    store = SavedLogin(tmp_path / "switch.json")
    login = dict(host="192.0.2.1", port=22, username="test", password="fixture-password")
    store.save(**login)
    assert login["password"] not in store.path.read_text()
    assert store.load() == login
    wrapped = credentials.protect_record(b"fixture", b"ee-controller-login", None)
    with pytest.raises(CredentialStoreError):
        credentials.protect_record(wrapped, b"ee-switch-login", None, decrypt=True)
    for replacement in (os.urandom(32), b""):
        key.write_bytes(replacement)
        with pytest.raises(CredentialStoreError):
            store.load()
    key.unlink()
    with pytest.raises(CredentialStoreError):
        store.save(**login)


def test_linux_host_controller_uses_only_enrolled_https_endpoint(monkeypatch):
    monkeypatch.setenv("EE_SYSTEMD_HOST", "1")
    monkeypatch.delenv("EE_CONTROLLER_ORIGIN", raising=False)
    with pytest.raises(ControllerError, match="enrolled"):
        controller_origin("https://192.0.2.3")
    monkeypatch.setenv("EE_CONTROLLER_ORIGIN", "https://192.0.2.3:443")
    assert controller_origin("https://192.0.2.3") == "https://192.0.2.3"
    for other in ("https://localhost", "https://192.0.2.4", "https://192.0.2.3:8443"):
        with pytest.raises(ControllerError, match="enrolled"):
            controller_origin(other)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux abstract Unix sockets")
def test_linux_lock_releases_and_rejects_a_second_writer(monkeypatch):
    monkeypatch.setenv("EE_SYSTEMD_HOST", "1")
    name = "ee-test-" + uuid.uuid4().hex
    with AppInstanceLock(name), pytest.raises(AlreadyRunningError), AppInstanceLock(name):
        pytest.fail("Two writers acquired the lock")
    with AppInstanceLock(name):
        pass
