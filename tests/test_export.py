import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel

import cogcraft.app
from test_chat import DESIGN_CHANGE, events, experiment, scripted  # noqa: F401  (experiment is a fixture)

GOOD = [
    {"path": "experiment.py", "content": "from psychopy import gui\ninfo = {'participant': ''}\n"},
    {"path": "stimuli/README.md", "content": "No media files needed."},
]
BROKEN = [{"path": "experiment.py", "content": "def oops(:\n"}, GOOD[1]]
ESCAPING = [{"path": "../outside.py", "content": "x = 1\n"}] + GOOD


def coder(*outputs):
    """Returns each list of files in turn as the code agent's structured output; records the prompts."""
    prompts = []

    def respond(messages, info):
        prompts.append([p.content for p in messages[-1].parts if isinstance(p, UserPromptPart)][0])
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"files": outputs[len(prompts) - 1]})])

    return FunctionModel(respond), prompts


@pytest.fixture
def designed(client, experiment, monkeypatch):
    model, _ = scripted(DESIGN_CHANGE)
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "Design it now."})
    return experiment


def use(monkeypatch, model):
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)


def test_validate_writes_code_and_marks_validated(client, home, designed, monkeypatch):
    model, prompts = coder(GOOD)
    use(monkeypatch, model)
    r = client.post(f"{designed}/validate")
    assert r.status_code == 200 and r.json()["status"] == "validated"
    code = home / "experiments" / "stroop" / "code"
    assert (code / "experiment.py").read_text("utf-8") == GOOD[0]["content"]
    assert (code / "stimuli" / "README.md").exists()
    assert "PsychoPy 2025.x" in prompts[0] and "40 trials, shuffled." in prompts[0]  # Revised Method is the input
    assert {f.name for f in (home / "experiments" / "stroop").iterdir()} >= {
        "method.md", "method-revised.md", "workflow.excalidraw", "design.json", "chat.json", "code"}


def test_failed_check_is_retried_with_the_error(client, home, designed, monkeypatch):
    model, prompts = coder(BROKEN, ESCAPING, GOOD)
    use(monkeypatch, model)
    assert client.post(f"{designed}/validate").json()["status"] == "validated"
    assert "SyntaxError" in prompts[1] and "stay inside" in prompts[2]
    assert not (home / "experiments" / "outside.py").exists()


def test_three_failures_leave_a_draft_and_no_code(client, home, designed, monkeypatch):
    model, prompts = coder(BROKEN, BROKEN, BROKEN)
    use(monkeypatch, model)
    r = client.post(f"{designed}/validate")
    assert r.status_code == 502 and "still a Draft" in r.json()["detail"]
    assert len(prompts) == 3
    assert client.get(designed).json()["status"] == "draft"
    assert not (home / "experiments" / "stroop" / "code").exists()


def test_validate_needs_a_design(client, experiment):
    assert client.post(f"{experiment}/validate").status_code == 400


def test_chat_is_locked_during_export(client, designed):
    client.app.state.exporting.add("stroop")
    assert client.post(f"{designed}/chat", json={"message": "hi"}).status_code == 409
    assert client.post(f"{designed}/validate").status_code == 409


HTML = ('<html><head><script src="https://unpkg.com/jspsych@8"></script>'
        '<script src="https://unpkg.com/@jspsych/plugin-html-keyboard-response@2"></script></head>'
        '<body><script src="experiment.js"></script></body></html>')
JSPSYCH = [
    {"path": "index.html", "content": HTML},
    {"path": "experiment.js", "content": "const jsPsych = initJsPsych();\n"},
    GOOD[1],
]
NO_CDN = [JSPSYCH[0] | {"content": HTML.replace("unpkg.com/jspsych@8", "example.com/jspsych.js")}] + JSPSYCH[1:]
NO_EXPERIMENT = [JSPSYCH[0] | {"content": HTML.replace('src="experiment.js"', 'src="main.js"')}] + JSPSYCH[1:]


@pytest.fixture
def designed_jspsych(client, experiment, monkeypatch):
    client.post("/api/experiments", json={"title": "Flanker", "framework": "jspsych", "method": "Arrows."})
    model, _ = scripted(DESIGN_CHANGE)
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post("/api/experiments/flanker/chat", json={"message": "Design it now."})
    return "/api/experiments/flanker"


def test_jspsych_export(client, home, designed_jspsych, monkeypatch):
    model, prompts = coder(JSPSYCH)
    use(monkeypatch, model)
    assert client.post(f"{designed_jspsych}/validate").json()["status"] == "validated"
    assert "jsPsych 8.x" in prompts[0]
    code = home / "experiments" / "flanker" / "code"
    assert (code / "index.html").read_text("utf-8") == HTML and (code / "experiment.js").exists()


def test_jspsych_check_requires_cdn_and_experiment_script(client, designed_jspsych, monkeypatch):
    model, prompts = coder(NO_CDN, NO_EXPERIMENT, JSPSYCH)
    use(monkeypatch, model)
    assert client.post(f"{designed_jspsych}/validate").json()["status"] == "validated"
    assert "jsPsych 8 from the CDN" in prompts[1] and "load the experiment" in prompts[2]


def test_back_to_draft_then_reexport_replaces_only_code(client, home, designed, monkeypatch):
    folder = home / "experiments" / "stroop"
    model, _ = coder(GOOD + [{"path": "old_helper.py", "content": "x = 1\n"}])
    use(monkeypatch, model)
    client.post(f"{designed}/validate")
    assert client.post(f"{designed}/chat", json={"message": "change"}).status_code == 409  # Validated: locked

    assert client.post(f"{designed}/reopen").json()["status"] == "draft"
    opened = client.get(designed).json()
    assert opened["chat"] and opened["scene"]  # history and Diagram intact

    model, _ = scripted(DESIGN_CHANGE)
    use(monkeypatch, model)
    assert events(client.post(f"{designed}/chat", json={"message": "change"}))[-1]["type"] == "done"
    before = {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file() and f.name != "experiment.json"}

    model, _ = coder(GOOD)
    use(monkeypatch, model)
    assert client.post(f"{designed}/validate").json()["status"] == "validated"
    assert sorted(p.name for p in (folder / "code").rglob("*") if p.is_file()) == ["README.md", "experiment.py"]
    assert {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file() and f.name != "experiment.json"} == before
    assert not (folder / "code.old").exists() and not (folder / "code.tmp").exists()


def test_reopen_unknown_experiment(client):
    assert client.post("/api/experiments/nope/reopen").status_code == 404
