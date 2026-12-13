import anthropic
import httpx2
import pytest

import cogcraft.app

GOOD, OTHER, BAD = "sk-ant-good", "sk-ant-other", "sk-ant-bad"
REQUEST = httpx2.Request("GET", "https://api.anthropic.com/v1/models")


def fake_check(key):
    if key == BAD:
        raise anthropic.AuthenticationError("invalid x-api-key", response=httpx2.Response(401, request=REQUEST), body=None)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(cogcraft.app, "check_key", fake_check)


def key_set(client):
    return client.get("/api/settings").json()["api_key_set"]


def test_no_key_by_default(client):
    assert key_set(client) is False


def test_valid_key_goes_to_keychain_only(client, home, memory_keyring):
    assert client.put("/api/settings/api-key", json={"key": f" {GOOD}\n"}).status_code == 204
    assert key_set(client) is True
    assert memory_keyring.store == {("cogcraft", "anthropic_api_key"): GOOD}
    assert not any(GOOD in f.read_text("utf-8", errors="ignore") for f in home.rglob("*") if f.is_file())


def test_invalid_key_is_rejected_and_not_stored(client):
    r = client.put("/api/settings/api-key", json={"key": BAD})
    assert r.status_code == 400
    assert "rejected" in r.json()["detail"]
    assert key_set(client) is False


def test_empty_key_is_rejected(client):
    assert client.put("/api/settings/api-key", json={"key": ""}).status_code == 422


def test_unreachable_anthropic_stores_nothing(client, monkeypatch):
    def offline(key):
        raise anthropic.APIConnectionError(request=REQUEST)

    monkeypatch.setattr(cogcraft.app, "check_key", offline)
    assert client.put("/api/settings/api-key", json={"key": GOOD}).status_code == 502
    assert key_set(client) is False


def test_replace_and_remove(client, memory_keyring):
    client.put("/api/settings/api-key", json={"key": GOOD})
    client.put("/api/settings/api-key", json={"key": OTHER})
    assert memory_keyring.store[("cogcraft", "anthropic_api_key")] == OTHER
    assert client.delete("/api/settings/api-key").status_code == 204
    assert key_set(client) is False
    assert client.delete("/api/settings/api-key").status_code == 204  # removing twice is fine
