# Cogcraft

Cogcraft is an open-source desktop app in which a researcher describes a cognitive experiment in prose and an AI agent designs it with them, then writes it as a runnable PsychoPy or jsPsych experiment.

## Language

**Experiment**:
The unit of work in Cogcraft: one study the user designs, iterates on through chat, and finally exports.
_Avoid_: Experimentation, study, project

**Framework**:
The experiment software an Experiment targets: PsychoPy or jsPsych. Chosen when the Experiment is created and fixed for its lifetime.
_Avoid_: Engine, platform, target

**Method**:
The user's original markdown description of the experimental procedure, from which the agent starts designing. It is never modified.
_Avoid_: Prompt, spec, protocol

**Revised Method**:
The agent-maintained version of the Method, rewritten after each Design Change so it always describes the experiment as currently designed.
_Avoid_: Updated method, current method, method v2

**Design Change**:
A change that alters what an Experiment manipulates, measures or controls (conditions, trial counts, randomization, timings, responses, stimuli, recorded data). Whether a change qualifies depends on the Experiment's context; when in doubt, it is a Design Change.

**Presentation Change**:
A change to how an Experiment looks or reads (fonts, colours, layout, instruction wording, button style) that does not alter what it manipulates, measures or controls.
_Avoid_: UI change, cosmetic change

**Design**:
The structured description of an Experiment's flow, made of Blocks, Trials and Screens. The agent edits the Design; the Workflow Diagram is drawn from it.
_Avoid_: Timeline, flow, structure

**Block**:
A repeated group of Trials with its list of condition values.
_Avoid_: Loop, run, session

**Trial**:
One ordered sequence of Screens.
_Avoid_: Routine

**Screen**:
A single display within a Trial (fixation, stimulus, feedback, instructions) with its duration or response rule.
_Avoid_: Slide, frame, stimulus, component

**Interview**:
The phase before an Experiment's first Design in which the agent asks rounds of questions about whatever the Method leaves unresolved, each with a recommended answer.
_Avoid_: Grilling, questionnaire, onboarding

**Assumption**:
A recommended answer the agent adopted without the user confirming it, listed visibly so the user can correct it.

**Workflow Diagram**:
The Excalidraw drawing of an Experiment's flow that the user iterates on through chat. It is the prototype: no experiment code exists until the Experiment is Validated.
_Avoid_: Prototype, design, Excalidraw

**Draft**:
The status of an Experiment whose Workflow Diagram is still being iterated on.

**Validated**:
The status of an Experiment the user has approved, at which point its experiment code is written to disk.
_Avoid_: Approved, final, done
