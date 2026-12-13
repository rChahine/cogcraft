import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

import anthropic
import keyring
from fastapi import Body, FastAPI, HTTPException, Path as UrlPart
from fastapi.staticfiles import StaticFiles
from pydantic import StringConstraints
from send2trash import send2trash
from keyring.errors import PasswordDeleteError

STATIC = Path(__file__).parent / "static"
KEYRING = ("cogcraft", "anthropic_api_key")


def check_key(key: str) -> None:
    """Raise anthropic.AuthenticationError if Anthropic rejects the key. Listing models costs no tokens."""
    anthropic.Anthropic(api_key=key, max_retries=0).models.list(limit=1)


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

    @app.get("/api/experiments")
    def list_experiments():
        return [json.loads(f.read_text("utf-8")) for f in sorted(experiments.glob("*/experiment.json"))]

    def folder(slug: str) -> Path:
        if not (experiments / slug / "experiment.json").is_file():
            raise HTTPException(404, "No such Experiment.")
        return experiments / slug

    def save(slug: str, experiment: dict) -> dict:
        (experiments / slug / "experiment.json").write_text(json.dumps(experiment, indent=2), "utf-8")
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

    @app.get("/api/experiments/{slug}")
    def open_experiment(slug: str = Slug):
        path = folder(slug)
        return json.loads((path / "experiment.json").read_text("utf-8")) | {"method": (path / "method.md").read_text("utf-8")}

    @app.patch("/api/experiments/{slug}")
    def rename_experiment(title: Title, slug: str = Slug):
        experiment = json.loads((folder(slug) / "experiment.json").read_text("utf-8"))
        return save(slug, experiment | {"title": title, "updated": now()})

    @app.delete("/api/experiments/{slug}", status_code=204)
    def delete_experiment(slug: str = Slug):
        send2trash(folder(slug))  # recoverable from the OS trash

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
