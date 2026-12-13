import json

STROOP = {"title": "  Stroop Task ", "framework": "psychopy", "method": "# Stroop\n\nName the ink colour."}


def test_new_home_has_no_experiments(client, home):
    assert client.get("/api/experiments").json() == []
    assert (home / "experiments").is_dir()


def test_create_writes_folder_and_lists_it(client, home):
    r = client.post("/api/experiments", json=STROOP)
    assert r.status_code == 201
    created = r.json()
    assert created | {"created": None, "updated": None} == {
        "slug": "stroop-task", "title": "Stroop Task", "framework": "psychopy",
        "status": "draft", "created": None, "updated": None,
    }
    folder = home / "experiments" / "stroop-task"
    assert json.loads((folder / "experiment.json").read_text("utf-8")) == created
    assert (folder / "method.md").read_text("utf-8") == STROOP["method"]
    assert client.get("/api/experiments").json() == [created]


def test_slug_collision_is_refused_and_overwrites_nothing(client, home):
    client.post("/api/experiments", json=STROOP)
    r = client.post("/api/experiments", json=STROOP | {"title": "stroop task!", "method": "other"})
    assert r.status_code == 409
    assert (home / "experiments" / "stroop-task" / "method.md").read_text("utf-8") == STROOP["method"]


def test_slug_is_ascii(client):
    assert client.post("/api/experiments", json=STROOP | {"title": "Étude n°2"}).json()["slug"] == "etude-n2"


def test_invalid_input_is_refused(client):
    assert client.post("/api/experiments", json=STROOP | {"title": "!!!"}).status_code == 400
    assert client.post("/api/experiments", json=STROOP | {"title": "   "}).status_code == 422
    assert client.post("/api/experiments", json=STROOP | {"framework": "eprime"}).status_code == 422
    assert client.post("/api/experiments", json=STROOP | {"method": ""}).status_code == 422


def test_open_returns_method(client):
    client.post("/api/experiments", json=STROOP)
    opened = client.get("/api/experiments/stroop-task").json()
    assert opened["method"] == STROOP["method"]
    assert opened["title"] == "Stroop Task"


def test_open_unknown_or_unsafe_slug(client):
    assert client.get("/api/experiments/nope").status_code == 404
    assert client.get("/api/experiments/..%2F..%2Fsecrets").status_code in (404, 422)


def test_rename_keeps_folder_and_method(client, home):
    created = client.post("/api/experiments", json=STROOP).json()
    renamed = client.patch("/api/experiments/stroop-task", json={"title": "Colour Stroop"}).json()
    assert renamed["title"] == "Colour Stroop"
    assert renamed["slug"] == "stroop-task"
    assert renamed["updated"] >= created["updated"]
    assert (home / "experiments" / "stroop-task" / "method.md").read_text("utf-8") == STROOP["method"]
    assert client.patch("/api/experiments/stroop-task", json={"title": " "}).status_code == 422


def test_delete_moves_folder_to_trash(client, home, tmp_path, monkeypatch):
    trashed = []
    monkeypatch.setattr("cogcraft.app.send2trash", lambda path: trashed.append(path.rename(tmp_path / "trash")))
    client.post("/api/experiments", json=STROOP)
    assert client.delete("/api/experiments/stroop-task").status_code == 204
    assert not (home / "experiments" / "stroop-task").exists()
    assert (tmp_path / "trash" / "method.md").read_text("utf-8") == STROOP["method"]
    assert client.get("/api/experiments").json() == []
    assert client.delete("/api/experiments/stroop-task").status_code == 404
