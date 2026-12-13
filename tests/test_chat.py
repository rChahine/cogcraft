import json

import keyring
import pytest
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


def scripted(design=DESIGN, reply=("Built the ", "Design.")):
    """First model call: update_design. After the tool result: stream the reply text."""
    seen = []

    async def stream(messages, info):
        seen.append(messages)
        last = messages[-1]
        if isinstance(last, ModelRequest) and any(isinstance(p, ToolReturnPart) for p in last.parts):
            for chunk in reply:
                yield chunk
        else:
            yield {0: DeltaToolCall(name="update_design", json_args=json.dumps({"design": design}), tool_call_id="call-1")}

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
