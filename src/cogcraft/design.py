"""The Design (Blocks → Trials → Screens) and its rendering as an Excalidraw Workflow Diagram."""

import textwrap
from typing import Literal

from pydantic import BaseModel, Field


class Screen(BaseModel):
    kind: Literal["fixation", "stimulus", "feedback", "instructions"]
    content: str = Field(description="What is shown, e.g. 'the word RED in blue ink' or the instruction text")
    duration_ms: int | None = Field(None, description="How long it stays up, if timed")
    response: str | None = Field(None, description="Response rule, e.g. 'press F for red, J for blue; 2000 ms max'")
    presentation: str | None = Field(None, description="Font, colours, position, size, if specified")


class Trial(BaseModel):
    name: str
    screens: list[Screen]


class Block(BaseModel):
    name: str
    trial_count: int
    conditions: list[str] = Field(description="Condition values, e.g. ['congruent', 'incongruent']")
    randomization: str = Field(description="e.g. 'shuffled within block'")
    trials: list[Trial]


class Design(BaseModel):
    blocks: list[Block]


# Layout, in Excalidraw pixels
SCREEN_W, SCREEN_H, GAP, PAD, LINE = 200, 110, 60, 30, 20
FONT = 14


def render(design: Design) -> dict:
    """Deterministic Excalidraw scene: same Design, same file. Excalidraw fills in omitted element fields on load."""
    elements: list[dict] = []

    def add(kind: str, x: float, y: float, w: float, h: float, **extra) -> dict:
        n = len(elements) + 1
        element = {"type": kind, "id": f"el-{n}", "seed": n, "x": x, "y": y, "width": w, "height": h} | extra
        elements.append(element)
        return element

    def text(x: float, y: float, value: str, size: int = FONT) -> float:
        lines = value.split("\n")
        add("text", x, y, max(map(len, lines)) * size * 0.6, len(lines) * size * 1.25,
            text=value, originalText=value, fontSize=size, fontFamily=2)
        return len(lines) * size * 1.25

    def arrow(x1: float, y1: float, x2: float, y2: float) -> None:
        add("arrow", x1, y1, x2 - x1, y2 - y1, points=[[0, 0], [x2 - x1, y2 - y1]], endArrowhead="arrow")

    y = 0.0
    previous_block_bottom = None
    for block in design.blocks:
        frame = add("rectangle", 0, y, 0, 0, backgroundColor="#f1f3f5", fillStyle="solid", roundness={"type": 3})
        if previous_block_bottom is not None:
            arrow(PAD * 2, previous_block_bottom, PAD * 2, y)
        top = y
        y += PAD
        y += text(PAD, y, f"Block: {block.name}", 20) + 4
        y += text(PAD, y, f"{block.trial_count} trials · {block.randomization}\nConditions: {', '.join(block.conditions) or '—'}") + PAD
        width = 0.0
        for trial in block.trials:
            y += text(PAD, y, f"Trial: {trial.name}", 16) + 8
            x = PAD
            for i, screen in enumerate(trial.screens):
                if i:
                    arrow(x - GAP, y + SCREEN_H / 2, x, y + SCREEN_H / 2)
                add("rectangle", x, y, SCREEN_W, SCREEN_H, backgroundColor="#ffffff", fillStyle="solid")
                timing = f"{screen.duration_ms} ms" if screen.duration_ms is not None else ""
                rule = "; ".join(filter(None, [timing, screen.response]))
                body = "\n".join(textwrap.wrap(screen.content, 24)[:2] + textwrap.wrap(rule, 24)[:2])
                text(x + 10, y + 8, f"{screen.kind.upper()}\n{body}", 12)
                x += SCREEN_W + GAP
            width = max(width, x - GAP + PAD)
            y += SCREEN_H + PAD
        frame["width"], frame["height"] = max(width, 400), y - top
        previous_block_bottom = y
        y += GAP
    return {"type": "excalidraw", "version": 2, "source": "cogcraft", "elements": elements, "appState": {"viewBackgroundColor": "#ffffff"}}
