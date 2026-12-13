import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

STATIC = Path(__file__).parent / "static"


def create_app(home: Path) -> FastAPI:
    experiments = home / "experiments"
    experiments.mkdir(parents=True, exist_ok=True)
    app = FastAPI()

    @app.get("/api/experiments")
    def list_experiments():
        return [json.loads(f.read_text("utf-8")) for f in sorted(experiments.glob("*/experiment.json"))]

    if STATIC.is_dir():  # absent in tests and before `npm run build`
        app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
