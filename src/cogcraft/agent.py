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
    revised_method: str | None


design_agent = Agent(
    deps_type=Turn,
    model_settings=AnthropicModelSettings(anthropic_effort="low"),  # Opus 5.5 defaults to medium
    instructions=(
        "You help a cognitive-psychology researcher design an Experiment that will later be written as "
        "code for the Framework given below. Describe it as a Design: Blocks (trial count, condition values, randomization) "
        "made of Trials, each an ordered sequence of Screens (fixation, stimulus, feedback, instructions) "
        "with a duration or a response rule. Whenever the researcher's request changes the Experiment, call "
        "update_design with the complete new Design, then briefly say what changed. If there is no Design yet, "
        "build one from the Method, state every assumption you had to make, and ask about the most important ones.\n\n"
        "The Revised Method is the scientific description of the Experiment as currently designed. Call "
        "update_method with the complete new text after every Design Change: a change to what the Experiment "
        "manipulates, measures or controls (conditions, trial or block counts, randomization, counterbalancing, "
        "timings, responses and their meaning, stimulus content, what is recorded). Do not call it for a "
        "Presentation Change (fonts, colours, layout, instruction wording, button style) that leaves all of that "
        "intact. Whether a change qualifies depends on this Experiment: background luminance is a Design Change "
        "in a visual-perception study but a Presentation Change in a memory study. When in doubt, treat it as a "
        "Design Change. If there is no Revised Method yet, write the first one together with the first Design."
    ),
)


@design_agent.instructions
def experiment_context(ctx: RunContext[Turn]) -> str:
    current = ctx.deps.design.model_dump_json(indent=1) if ctx.deps.design else "none yet"
    revised = ctx.deps.revised_method or "none yet"
    return (
        f"Framework: {FRAMEWORKS[ctx.deps.framework]}\n\nMethod (the researcher's original):\n{ctx.deps.method}\n\n"
        f"Current Design:\n{current}\n\nCurrent Revised Method:\n{revised}"
    )


@design_agent.tool
def update_design(ctx: RunContext[Turn], design: Design) -> str:
    """Replace the whole Design. The Workflow Diagram is redrawn from it."""
    ctx.deps.design = design
    return "Design saved; the Workflow Diagram is redrawn."


@design_agent.tool
def update_method(ctx: RunContext[Turn], method: str, summary: str) -> str:
    """Replace the whole Revised Method (markdown). Only after a Design Change.

    Args:
        method: The complete new Revised Method.
        summary: A few words on what changed, e.g. "blocks 2 → 3".
    """
    ctx.deps.revised_method = method
    return f"Revised Method updated: {summary}"
