import keyring
import pytest
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from cogcraft.app import create_app


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        self.store = {}

    def get_password(self, service, username):
        return self.store.get((service, username))

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def delete_password(self, service, username):
        if self.store.pop((service, username), None) is None:
            raise PasswordDeleteError(username)


@pytest.fixture(autouse=True)
def memory_keyring():
    previous = keyring.get_keyring()
    keyring.set_keyring(ring := MemoryKeyring())  # never touch the real OS keychain in tests
    yield ring
    keyring.set_keyring(previous)


@pytest.fixture
def home(tmp_path):
    return tmp_path / ".cogcraft"


@pytest.fixture
def client(home):
    return TestClient(create_app(home))
