# Cogcraft

Open-source desktop app to design cognitive experiments with an AI agent and export them to PsychoPy or jsPsych.

## Install

```
uv tool install cogcraft    # or: pipx install cogcraft
cogcraft
```

Experiments are stored in `~/.cogcraft/experiments/`.

## Develop

Requires Python 3.11+ and Node.

```
cd frontend && npm install && npm run build && cd ..   # builds the UI into src/cogcraft/static
python -m venv .venv
.venv/Scripts/pip install -e . pytest httpx2           # .venv/bin/pip on macOS/Linux
.venv/Scripts/cogcraft                                 # opens the app window
.venv/Scripts/pytest                                   # runs the API tests
```

After changing the UI, re-run `npm run build` and restart `cogcraft`.
