from dataclasses import dataclass

from pydantic_ai import Agent, RunContext
from pydantic_ai.models.anthropic import AnthropicModelSettings

from cogcraft.design import Design

MODEL = "claude-opus-5-5"
FRAMEWORKS = {"psychopy": "PsychoPy", "jspsych": "jsPsych"}


@dataclass
class Turn:
    framework: str
    method: str
    design: Design | None


design_agent = Agent(
    deps_type=Turn,
    model_settings=AnthropicModelSettings(anthropic_effort="low"),  # Opus 5.5 defaults to medium
    instructions=(
        "You help a cognitive-psychology researcher design an Experiment that will later be written as "
        "code for the Framework given below. Describe it as a Design: Blocks (trial count, condition values, randomization) "
        "made of Trials, each an ordered sequence of Screens (fixation, stimulus, feedback, instructions) "
        "with a duration or a response rule. Whenever the researcher's request changes the Experiment, call "
        "update_design with the complete new Design, then briefly say what changed. If there is no Design yet, "
        "build one from the Method, state every assumption you had to make, and ask about the most important ones."
    ),
)


@design_agent.instructions
def experiment_context(ctx: RunContext[Turn]) -> str:
    current = ctx.deps.design.model_dump_json(indent=1) if ctx.deps.design else "none yet"
    return f"Framework: {FRAMEWORKS[ctx.deps.framework]}\n\nMethod:\n{ctx.deps.method}\n\nCurrent Design:\n{current}"


@design_agent.tool
def update_design(ctx: RunContext[Turn], design: Design) -> str:
    """Replace the whole Design. The Workflow Diagram is redrawn from it."""
    ctx.deps.design = design
    return "Design saved; the Workflow Diagram is redrawn."
