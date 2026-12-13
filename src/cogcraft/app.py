import json
from pathlib import Path

import anthropic
import keyring
from fastapi import Body, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from keyring.errors import PasswordDeleteError

STATIC = Path(__file__).parent / "static"
KEYRING = ("cogcraft", "anthropic_api_key")


def check_key(key: str) -> None:
    """Raise anthropic.AuthenticationError if Anthropic rejects the key. Listing models costs no tokens."""
    anthropic.Anthropic(api_key=key, max_retries=0).models.list(limit=1)


def create_app(home: Path) -> FastAPI:
    experiments = home / "experiments"
    experiments.mkdir(parents=True, exist_ok=True)
    app = FastAPI()

    @app.get("/api/experiments")
    def list_experiments():
        return [json.loads(f.read_text("utf-8")) for f in sorted(experiments.glob("*/experiment.json"))]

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
