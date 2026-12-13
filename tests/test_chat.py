import json

import keyring
import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

import cogcraft.app
from cogcraft.agent import design_agent
from cogcraft.design import Design, render

STROOP = {"title": "Stroop", "framework": "psychopy", "method": "Name the ink colour of colour words."}
DESIGN = {"blocks": [{
    "name": "Main", "trial_count": 40, "conditions": ["congruent", "incongruent"], "randomization": "shuffled",
    "trials": [{"name": "Stroop trial", "screens": [
        {"kind": "fixation", "content": "+", "duration_ms": 500},
        {"kind": "stimulus", "content": "colour word in coloured ink", "response": "F = red, J = blue"},
    ]}],
}]}


def scripted(calls=(("update_design", {"design": DESIGN}),), reply=("Built the ", "Design.")):
    """First model call: the given tool calls. After the tool results: stream the reply text."""
    seen = []

    async def stream(messages, info):
        seen.append(messages)
        last = messages[-1]
        if isinstance(last, ModelRequest) and any(isinstance(p, ToolReturnPart) for p in last.parts):
            for chunk in reply:
                yield chunk
        else:
            yield {i: DeltaToolCall(name=name, json_args=json.dumps(args), tool_call_id=f"call-{i}") for i, (name, args) in enumerate(calls)}

    return FunctionModel(stream_function=stream), seen


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


@pytest.fixture
def experiment(client, monkeypatch):
    keyring.set_password(*cogcraft.app.KEYRING, "sk-ant-test")
    client.post("/api/experiments", json=STROOP)
    return "/api/experiments/stroop"


def test_chat_needs_api_key(client):
    client.post("/api/experiments", json=STROOP)
    assert client.post("/api/experiments/stroop/chat", json={"message": "go"}).status_code == 400


def test_first_turn_streams_text_and_scene_then_saves(client, home, experiment, monkeypatch):
    model, _ = scripted()
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    got = events(client.post(f"{experiment}/chat", json={"message": "Design it"}))

    assert [e["type"] for e in got] == ["scene", "text", "text", "done"]
    assert "".join(e["delta"] for e in got if e["type"] == "text") == "Built the Design."
    folder = home / "experiments" / "stroop"
    design = Design.model_validate_json((folder / "design.json").read_text("utf-8"))
    assert design.blocks[0].trial_count == 40
    assert json.loads((folder / "workflow.excalidraw").read_text("utf-8")) == got[0]["scene"] == render(design)


def test_reopening_restores_chat_and_diagram(client, experiment, monkeypatch):
    model, _ = scripted()
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "Design it"})
    opened = client.get(experiment).json()
    assert opened["chat"] == [{"role": "user", "text": "Design it"}, {"role": "agent", "text": "Built the Design."}]
    assert opened["scene"]["elements"]


def test_next_turn_sees_history_and_current_design(client, experiment, monkeypatch):
    model, seen = scripted()
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "Design it"})
    client.post(f"{experiment}/chat", json={"message": "Make it 60 trials"})
    second_turn_first_call = seen[2]
    prompts = [p.content for m in second_turn_first_call if isinstance(m, ModelRequest) for p in m.parts if isinstance(p, UserPromptPart)]
    assert prompts == ["Design it", "Make it 60 trials"]
    assert '"trial_count": 40' in second_turn_first_call[-1].instructions  # current Design is in context


def test_diagram_is_deterministic_and_drawn_from_design():
    design = Design.model_validate(DESIGN)
    scene = render(design)
    assert scene == render(Design.model_validate(DESIGN))
    texts = " ".join(e["text"] for e in scene["elements"] if e["type"] == "text")
    for expected in ["Block: Main", "40 trials", "congruent, incongruent", "FIXATION", "500 ms", "F = red, J = blue"]:
        assert expected in texts
    assert sum(e["type"] == "arrow" for e in scene["elements"]) == 1  # fixation → stimulus


def test_agent_uses_opus_low_effort():
    keyring.set_password(*cogcraft.app.KEYRING, "sk-ant-test")
    assert cogcraft.app.make_model().model_name == "claude-opus-5-5"
    assert design_agent.model_settings["anthropic_effort"] == "low"


REVISED = "Name the ink colour of colour words.\n\n40 trials, shuffled."
DESIGN_CHANGE = (("update_design", {"design": DESIGN}), ("update_method", {"method": REVISED, "summary": "40 shuffled trials"}))


def test_design_change_updates_revised_method(client, home, experiment, monkeypatch):
    model, _ = scripted(DESIGN_CHANGE, reply=("Done.",))
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    got = events(client.post(f"{experiment}/chat", json={"message": "40 shuffled trials"}))

    method_event = next(e for e in got if e["type"] == "method")
    assert method_event["note"] == "Revised Method updated: 40 shuffled trials"
    assert method_event["revised_method"] == REVISED
    folder = home / "experiments" / "stroop"
    assert (folder / "method-revised.md").read_text("utf-8") == REVISED
    assert (folder / "method.md").read_text("utf-8") == STROOP["method"]

    opened = client.get(experiment).json()
    assert opened["chat"] == [
        {"role": "user", "text": "40 shuffled trials"},
        {"role": "note", "text": "Revised Method updated: 40 shuffled trials"},
        {"role": "agent", "text": "Done."},
    ]
    assert opened["revised_method"] == REVISED
    assert opened["method_diff"] == [
        {"op": "same", "text": "Name the ink colour of colour words."},
        {"op": "added", "text": ""},
        {"op": "added", "text": "40 trials, shuffled."},
    ]


def test_presentation_change_leaves_revised_method_alone(client, home, experiment, monkeypatch):
    model, _ = scripted(DESIGN_CHANGE)
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "40 shuffled trials"})

    grey = json.loads(json.dumps(DESIGN))
    grey["blocks"][0]["trials"][0]["screens"][1]["presentation"] = "grey background"
    model, _ = scripted((("update_design", {"design": grey}),))
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    got = events(client.post(f"{experiment}/chat", json={"message": "grey background"}))

    assert "method" not in [e["type"] for e in got]
    folder = home / "experiments" / "stroop"
    assert (folder / "method-revised.md").read_text("utf-8") == REVISED
    assert "grey background" in (folder / "design.json").read_text("utf-8")


def test_no_revised_method_before_first_one(client, experiment):
    opened = client.get(experiment).json()
    assert opened["revised_method"] is None and opened["method_diff"] is None


def test_instructions_state_the_design_change_rule(client, experiment, monkeypatch):
    model, seen = scripted()
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "Design it"})
    rule = seen[0][-1].instructions
    assert "Design Change" in rule and "Presentation Change" in rule and "When in doubt, treat it as a Design Change" in rule


def failing_after_tool_call(error):
    """Calls update_design (so the in-memory Design changes), then the model fails."""
    async def stream(messages, info):
        last = messages[-1]
        if isinstance(last, ModelRequest) and any(isinstance(p, ToolReturnPart) for p in last.parts):
            raise error
        grey = json.loads(json.dumps(DESIGN))
        grey["blocks"][0]["trial_count"] = 99
        yield {0: DeltaToolCall(name="update_design", json_args=json.dumps({"design": grey}), tool_call_id="call-0")}

    return FunctionModel(stream_function=stream)


def snapshot(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir()}


@pytest.mark.parametrize("error, settings, wording", [
    (ModelHTTPError(401, "claude-opus-5-5"), True, "rejected your API key"),
    (ModelHTTPError(429, "claude-opus-5-5"), False, "rate-limiting"),
    (ModelHTTPError(500, "claude-opus-5-5"), False, "Nothing was changed"),
])
def test_failed_turn_changes_nothing_and_retry_works(client, home, experiment, monkeypatch, error, settings, wording):
    model, _ = scripted(DESIGN_CHANGE)
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "Design it"})
    folder = home / "experiments" / "stroop"
    before = snapshot(folder)

    monkeypatch.setattr(cogcraft.app, "make_model", lambda: failing_after_tool_call(error))
    got = events(client.post(f"{experiment}/chat", json={"message": "99 trials"}))
    assert got[-1]["type"] == "error" and got[-1]["settings"] is settings and wording in got[-1]["message"]
    assert snapshot(folder) == before

    model, _ = scripted()
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    got = events(client.post(f"{experiment}/chat", json={"message": "99 trials"}))
    assert got[-1]["type"] == "done"
    assert [m["text"] for m in client.get(experiment).json()["chat"] if m["role"] == "user"] == ["Design it", "99 trials"]


ROUND = {"questions": [
    {"title": "Trial count", "body": "How many trials per block?", "recommended": "40"},
    {"title": "Response keys", "body": "Which keys?", "recommended": "F and J"},
]}


def test_interview_round_is_shown_and_restored_without_a_design(client, home, experiment, monkeypatch):
    model, seen = scripted((("ask_questions", ROUND),), reply=("Round 1.",))
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    got = events(client.post(f"{experiment}/chat", json={"message": "Start the Interview."}))

    assert [e["type"] for e in got] == ["questions", "text", "done"]
    assert got[0]["questions"] == ROUND["questions"]
    assert "interview the researcher before designing" in seen[0][-1].instructions
    assert not (home / "experiments" / "stroop" / "design.json").exists()
    opened = client.get(experiment).json()
    assert opened["chat"][-2:] == [{"role": "questions", "questions": ROUND["questions"]}, {"role": "agent", "text": "Round 1."}]
    assert opened["scene"] is None


def test_design_it_now_records_assumptions_and_first_revised_method(client, home, experiment, monkeypatch):
    model, _ = scripted((("ask_questions", ROUND),), reply=("Round 1.",))
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    client.post(f"{experiment}/chat", json={"message": "Start the Interview."})

    model, _ = scripted(DESIGN_CHANGE + (("set_assumptions", {"assumptions": ["40 trials", "F and J keys"]}),))
    monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
    got = events(client.post(f"{experiment}/chat", json={"message": "Design it now."}))

    assert got[-1] == {"type": "done", "assumptions": ["40 trials", "F and J keys"]}
    folder = home / "experiments" / "stroop"
    assert (folder / "design.json").exists() and (folder / "method-revised.md").read_text("utf-8") == REVISED
    assert client.get(experiment).json()["assumptions"] == ["40 trials", "F and J keys"]


def test_assumptions_follow_the_latest_list(client, experiment, monkeypatch):
    for listed in (["40 trials", "F and J keys"], ["F and J keys"]):
        model, _ = scripted((("set_assumptions", {"assumptions": listed}),))
        monkeypatch.setattr(cogcraft.app, "make_model", lambda: model)
        client.post(f"{experiment}/chat", json={"message": "40 is right"})
    assert client.get(experiment).json()["assumptions"] == ["F and J keys"]
