def test_new_home_has_no_experiments(client, home):
    assert client.get("/api/experiments").json() == []
    assert (home / "experiments").is_dir()
