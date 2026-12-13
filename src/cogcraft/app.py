import json
import logging
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

import difflib

import anthropic
import keyring
from fastapi import Body, FastAPI, HTTPException, Path as UrlPart
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic_ai import AgentRunResultEvent
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import (
    FunctionToolResultEvent, ModelMessagesTypeAdapter, ModelRequest, ModelResponse,
    PartDeltaEvent, PartStartEvent, TextPart, TextPartDelta, ToolCallPart, UserPromptPart,
)
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic import StringConstraints
from send2trash import send2trash
from keyring.errors import PasswordDeleteError

from cogcraft.agent import MODEL, Turn, design_agent
from cogcraft.design import Design, render
from cogcraft.export import write_code

STATIC = Path(__file__).parent / "static"
KEYRING = ("cogcraft", "anthropic_api_key")


def check_key(key: str) -> None:
    """Raise anthropic.AuthenticationError if Anthropic rejects the key. Listing models costs no tokens."""
    anthropic.Anthropic(api_key=key, max_retries=0).models.list(limit=1)


def make_model() -> AnthropicModel:
    key = keyring.get_password(*KEYRING)
    if key is None:
        raise HTTPException(400, "Set your Anthropic API key in Settings first.")
    return AnthropicModel(MODEL, provider=AnthropicProvider(api_key=key))


def write(path: Path, data: str | bytes) -> None:
    """Replace a file atomically, so a crash mid-write never leaves it half-written."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    os.replace(tmp, path)


def failure(error: Exception) -> dict:
    if isinstance(error, ModelHTTPError) and error.status_code in (401, 403):
        return {"type": "error", "settings": True, "message": "Anthropic rejected your API key. Update it in Settings, then retry."}
    if isinstance(error, ModelHTTPError) and error.status_code == 429:
        return {"type": "error", "settings": False, "message": "Anthropic is rate-limiting requests. Wait a moment, then retry."}
    return {"type": "error", "settings": False, "message": f"The agent's turn failed ({error}). Nothing was changed; you can retry."}


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def chat_view(messages) -> list[dict]:
    """The chat as the researcher sees it: their prompts, the agent's text and Revised Method notes."""
    view: list[dict] = []
    for message in messages:
        for part in message.parts:
            if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                view.append({"role": "user", "text": part.content})
            elif isinstance(part, TextPart) and view and view[-1]["role"] == "agent":
                view[-1]["text"] += part.content
            elif isinstance(part, TextPart):
                view.append({"role": "agent", "text": part.content})
            elif isinstance(part, ToolCallPart) and part.tool_name == "update_method":
                view.append({"role": "note", "text": f"Revised Method updated: {part.args_as_dict().get('summary', '')}"})
            elif isinstance(part, ToolCallPart) and part.tool_name == "ask_questions":
                view.append({"role": "questions", "questions": part.args_as_dict()["questions"]})
    return view


def assumptions(messages) -> list[str]:
    """The open Assumptions: the latest set_assumptions call."""
    latest: list[str] = []
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolCallPart) and part.tool_name == "set_assumptions":
                latest = part.args_as_dict()["assumptions"]
    return latest


def method_diff(original: str, revised: str) -> list[dict]:
    """Line diff of the Revised Method against the original Method."""
    a, b = original.splitlines(), revised.splitlines()
    lines = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        lines += [{"op": "removed", "text": t} for t in a[i1:i2] if op != "equal"]
        lines += [{"op": "same" if op == "equal" else "added", "text": t} for t in b[j1:j2]]
    return lines


def slugify(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


Slug = UrlPart(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")  # also blocks "../" in URLs
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), Body(embed=True)]


def create_app(home: Path) -> FastAPI:
    experiments = home / "experiments"
    experiments.mkdir(parents=True, exist_ok=True)
    app = FastAPI()
    app.state.exporting = set()  # slugs whose code is being written: their chat is locked

    @app.get("/api/experiments")
    def list_experiments():
        return [json.loads(f.read_text("utf-8")) for f in sorted(experiments.glob("*/experiment.json"))]

    def folder(slug: str) -> Path:
        if not (experiments / slug / "experiment.json").is_file():
            raise HTTPException(404, "No such Experiment.")
        return experiments / slug

    def save(slug: str, experiment: dict) -> dict:
        write(experiments / slug / "experiment.json", json.dumps(experiment, indent=2))
        return experiment

    @app.post("/api/experiments", status_code=201)
    def create_experiment(
        title: Title,
        framework: Literal["psychopy", "jspsych"] = Body(embed=True),
        method: str = Body(embed=True, min_length=1),
    ):
        slug = slugify(title)
        if not slug:
            raise HTTPException(400, "The title needs at least one letter or digit.")
        try:
            (experiments / slug).mkdir()
        except FileExistsError:
            raise HTTPException(409, f"An Experiment folder named '{slug}' already exists. Choose another title.")
        (experiments / slug / "method.md").write_text(method, "utf-8")
        created = now()
        return save(slug, {"slug": slug, "title": title, "framework": framework, "status": "draft", "created": created, "updated": created})

    def read_history(path: Path) -> list:
        chat = path / "chat.json"
        return ModelMessagesTypeAdapter.validate_json(chat.read_bytes()) if chat.exists() else []

    def read_design(path: Path) -> Design | None:
        design = path / "design.json"
        return Design.model_validate_json(design.read_bytes()) if design.exists() else None

    def read_revised(path: Path) -> str | None:
        revised = path / "method-revised.md"
        return revised.read_text("utf-8") if revised.exists() else None

    @app.get("/api/experiments/{slug}")
    def open_experiment(slug: str = Slug):
        path = folder(slug)
        design, method, revised = read_design(path), (path / "method.md").read_text("utf-8"), read_revised(path)
        history = read_history(path)
        return json.loads((path / "experiment.json").read_text("utf-8")) | {
            "method": method,
            "chat": chat_view(history),
            "assumptions": assumptions(history),
            "scene": render(design) if design else None,
            "revised_method": revised,
            "method_diff": method_diff(method, revised) if revised is not None else None,
        }

    @app.post("/api/experiments/{slug}/chat")
    def send_message(message: str = Body(embed=True, min_length=1), slug: str = Slug):
        path = folder(slug)
        if slug in app.state.exporting:
            raise HTTPException(409, "The experiment code is being written; the chat is locked until it finishes.")
        experiment = json.loads((path / "experiment.json").read_text("utf-8"))
        if experiment["status"] == "validated":
            raise HTTPException(409, "This Experiment is Validated. Move it back to Draft to change it.")
        turn = Turn(experiment["framework"], (path / "method.md").read_text("utf-8"), read_design(path), read_revised(path))
        history, model = read_history(path), make_model()

        async def events():
            result = None
            try:
                async with design_agent.run_stream_events(message, message_history=history, deps=turn, model=model) as run:
                    async for event in run:
                        if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart) and event.part.content:
                            yield sse({"type": "text", "delta": event.part.content})
                        elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                            yield sse({"type": "text", "delta": event.delta.content_delta})
                        elif isinstance(event, FunctionToolResultEvent) and event.part.tool_name == "update_design":
                            yield sse({"type": "scene", "scene": render(turn.design)})
                        elif isinstance(event, FunctionToolResultEvent) and event.part.tool_name == "update_method":
                            yield sse({"type": "method", "note": event.part.content, "revised_method": turn.revised_method,
                                       "method_diff": method_diff(turn.method, turn.revised_method)})
                        elif isinstance(event, FunctionToolResultEvent) and event.part.tool_name == "ask_questions":
                            yield sse({"type": "questions", "questions": [q.model_dump() for q in turn.questions]})
                        elif isinstance(event, AgentRunResultEvent):
                            result = event.result
            except Exception as error:  # the turn failed: write nothing, let the researcher retry
                logging.exception("Chat turn failed")
                yield sse(failure(error))
                return
            # files are written only once the whole turn has succeeded
            if turn.design:
                write(path / "design.json", turn.design.model_dump_json(indent=2))
                write(path / "workflow.excalidraw", json.dumps(render(turn.design), indent=1))
            if turn.revised_method is not None:
                write(path / "method-revised.md", turn.revised_method)
            write(path / "chat.json", ModelMessagesTypeAdapter.dump_json(result.all_messages()))
            save(slug, experiment | {"updated": now()})
            yield sse({"type": "done", "assumptions": assumptions(result.all_messages())})

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.patch("/api/experiments/{slug}")
    def rename_experiment(title: Title, slug: str = Slug):
        experiment = json.loads((folder(slug) / "experiment.json").read_text("utf-8"))
        return save(slug, experiment | {"title": title, "updated": now()})

    @app.delete("/api/experiments/{slug}", status_code=204)
    def delete_experiment(slug: str = Slug):
        send2trash(folder(slug))  # recoverable from the OS trash

    @app.post("/api/experiments/{slug}/validate")
    async def validate(slug: str = Slug):
        path = folder(slug)
        design = read_design(path)
        if design is None:
            raise HTTPException(400, "There is no Design to validate yet.")
        if slug in app.state.exporting:
            raise HTTPException(409, "The experiment code is already being written.")
        model = make_model()
        app.state.exporting.add(slug)
        try:
            method = read_revised(path) or (path / "method.md").read_text("utf-8")
            experiment = json.loads((path / "experiment.json").read_text("utf-8"))
            await write_code(model, experiment["framework"], design, method, path)
        except Exception as error:
            logging.exception("Export failed")
            raise HTTPException(502, f"The experiment code could not be written: {error}. The Experiment is still a Draft.")
        finally:
            app.state.exporting.discard(slug)
        return save(slug, experiment | {"status": "validated", "updated": now()})

    @app.post("/api/experiments/{slug}/reopen")
    def back_to_draft(slug: str = Slug):
        experiment = json.loads((folder(slug) / "experiment.json").read_text("utf-8"))
        return save(slug, experiment | {"status": "draft", "updated": now()})

    @app.get("/api/settings")
    def get_settings():
        return {"api_key_set": keyring.get_password(*KEYRING) is not None}

    @app.put("/api/settings/api-key", status_code=204)
    def set_api_key(key: str = Body(embed=True, min_length=1)):
        key = key.strip()
        try:
            check_key(key)
        except anthropic.AuthenticationError:
            raise HTTPException(400, "Anthropic rejected this API key.")
        except anthropic.APIError as e:
            raise HTTPException(502, f"Could not check the key with Anthropic: {e}")
        keyring.set_password(*KEYRING, key)

    @app.delete("/api/settings/api-key", status_code=204)
    def remove_api_key():
        try:
            keyring.delete_password(*KEYRING)
        except PasswordDeleteError:
            pass  # already removed

    if STATIC.is_dir():  # absent in tests and before `npm run build`
        app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
