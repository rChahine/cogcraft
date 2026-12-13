# Cogcraft

Open-source desktop app to design cognitive experiments with an AI agent and export them to PsychoPy or jsPsych.

## Install

Cogcraft is not on PyPI yet. Install it from a clone (requires Python 3.11+, Node and [uv](https://docs.astral.sh/uv/)):

```
git clone https://github.com/rChahine/cogcraft && cd cogcraft
cd frontend && npm install && npm run build && cd ..   # the UI must be built before installing
uv tool install .                                      # or: pipx install .
cogcraft
```

To update after pulling: rebuild the UI, then `uv tool install --reinstall .`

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
