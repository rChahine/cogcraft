"""Validate: the code agent turns the Design into experiment code, checked before it reaches `code/`."""

import re
import shutil
from pathlib import Path, PurePosixPath

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModelSettings

from cogcraft.agent import FRAMEWORKS
from cogcraft.design import Design

RETRIES = 2


class File(BaseModel):
    path: str
    content: str


class Code(BaseModel):
    files: list[File]


INSTRUCTIONS = {
    "psychopy": (
        "Write the Experiment as a PsychoPy 2025.x Coder script named experiment.py (plain Python using "
        "psychopy.visual, core, event, data and gui; no Builder .psyexp)."
    ),
    "jspsych": (
        "Write the Experiment as index.html plus experiment.js for jsPsych 8.x. index.html loads jsPsych and its "
        "plugins from the unpkg CDN (https://unpkg.com/jspsych@8 with https://unpkg.com/jspsych@8/css/jspsych.css, "
        "and plugins as https://unpkg.com/@jspsych/plugin-<name>@2), then <script src=\"experiment.js\"></script>."
    ),
}
JSPSYCH_SCRIPT = re.compile(r'<script[^>]+src="https://unpkg\.com/jspsych@8[^"]*"')
EXPERIMENT_SCRIPT = re.compile(r'<script[^>]+src="(\./)?experiment\.js"')

code_agent = Agent(
    output_type=Code,
    model_settings=AnthropicModelSettings(anthropic_effort="low"),
    instructions=(
        "You write runnable experiment code from a validated Design and its Revised Method. Implement every Block, "
        "Trial and Screen exactly as specified: counts, conditions, randomization, timings, response rules and "
        "presentation details. The experiment must start by asking for a participant ID, plus a session number if "
        "the Method describes more than one session, and use the participant ID for any counterbalancing. Draw "
        "text and simple shapes directly in code. Reference every image, sound or video at a path under stimuli/, "
        "and always include stimuli/README.md listing each media file the researcher must add (or saying none is "
        "needed). Return every file with a relative path."
    ),
)


def check(framework: str, files: list[File]) -> str | None:
    """The reason the generated code is rejected, or None if it passes."""
    for f in files:
        path = PurePosixPath(f.path)
        if path.is_absolute() or ".." in path.parts or "\\" in f.path or ":" in f.path:
            return f"{f.path}: paths must be relative and stay inside the experiment folder."
    paths = {f.path for f in files}
    if "stimuli/README.md" not in paths:
        return "stimuli/README.md is missing."
    if framework == "psychopy":
        if "experiment.py" not in paths:
            return "experiment.py is missing."
        for f in files:
            if f.path.endswith(".py"):
                try:
                    compile(f.content, f.path, "exec")
                except SyntaxError as e:
                    return f"{f.path} line {e.lineno}: SyntaxError: {e.msg}"
    if framework == "jspsych":
        if not {"index.html", "experiment.js"} <= paths:
            return "index.html and experiment.js are both required."
        html = next(f.content for f in files if f.path == "index.html")
        if not JSPSYCH_SCRIPT.search(html):
            return 'index.html must load jsPsych 8 from the CDN: <script src="https://unpkg.com/jspsych@8"></script>.'
        if not EXPERIMENT_SCRIPT.search(html):
            return 'index.html must load the experiment: <script src="experiment.js"></script>.'
    return None


async def write_code(model: Model, framework: str, design: Design, revised_method: str, folder: Path) -> None:
    """Generate, check (retrying with the error) and swap into folder/code. Raises ValueError if it never passes."""
    prompt = (
        f"Framework: {FRAMEWORKS[framework]}\n{INSTRUCTIONS[framework]}\n\nRevised Method:\n{revised_method}\n\n"
        f"Design:\n{design.model_dump_json(indent=1)}"
    )
    history = None
    for _ in range(RETRIES + 1):
        result = await code_agent.run(prompt, message_history=history, model=model)
        error = check(framework, result.output.files)
        if error is None:
            break
        history = result.all_messages()
        prompt = f"The code failed this check: {error}\nFix it and return all the files again."
    else:
        raise ValueError(f"The generated code failed its check {RETRIES + 1} times. Last error: {error}")

    tmp, code, old = folder / "code.tmp", folder / "code", folder / "code.old"
    shutil.rmtree(tmp, ignore_errors=True)
    for f in result.output.files:
        (tmp / f.path).parent.mkdir(parents=True, exist_ok=True)
        (tmp / f.path).write_text(f.content, "utf-8")
    if code.exists():
        code.rename(old)
    tmp.rename(code)
    shutil.rmtree(old, ignore_errors=True)
