from fastapi.testclient import TestClient

from cogcraft.app import create_app


def test_new_home_has_no_experiments(tmp_path):
    client = TestClient(create_app(tmp_path / ".cogcraft"))
    assert client.get("/api/experiments").json() == []
    assert (tmp_path / ".cogcraft" / "experiments").is_dir()
