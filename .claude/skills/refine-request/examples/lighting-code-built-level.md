# Example: better lighting in a game whose level is built by code

Written by hand against `catalog/unity/lighting.json` and the facts of `templates/unity-game`
(editor 6000.3.8f1). The conversation is written by hand to show its shape. The commands, their output and the tickets are from a real run of `tools/request.py` on 2026-12-20 against a game scaffolded from the template, with paths shortened to `games/feel-test`.

Setup: a game scaffolded from the template at `games/feel-test`. `docs/direction.md` is
still empty.

## Before the first message

```
python tools/request.py facts --project-dir games/feel-test
```

```json
{
  "engine": "unity",
  "unity_version": "6",
  "editor_version": "6000.3.8f1",
  "render_pipeline": "built-in",
  "has_scene_objects": false,
  "packages": ["com.unity.multiplayer.center", "com.unity.test-framework"]
}
```

`docs/direction.md` holds only its prompts, so it answers nothing.

```
python tools/request.py topics --project-dir games/feel-test
python tools/request.py new --project-dir games/feel-test --ask "can we make the lighting better? it looks kind of flat"
```

`topics` lists `lighting` with "looks flat" among its everyday words. `new` prints `R-0001`.

What the facts already decide (worked out before asking anything):

- `baked-gi` requires `has_scene_objects: true`. Out.
- `light-probes` requires `has_scene_objects: true`. Out.
- The questions `lights-change` and `objects-move` only choose between baked and realtime
  lighting. Baked is out, so both are settled. Skip them.
- "It looks flat" in the ask already answers `what-is-wrong`. Confirm it; do not re-ask it
  from scratch.

## The conversation

**Skill:** I've looked at your project. Two things I found, so I don't have to ask you:

- Nothing in your game is laid out and saved in the Unity editor ahead of time; it builds
  what it shows from code when it starts.
- You said it looks flat. That usually means there are no shadows, or no sense of where the
  light is coming from.

One question at a time from here. First: what is the weakest computer this should run well on?
I ask because lights that are worked out again every frame while the game runs (Unity calls
these *realtime*) are the lighting choice that costs the most speed.

a. An older laptop without a graphics card
b. An ordinary gaming PC
c. A high-end PC only
d. I don't know

**Person:** a, my nephew plays on an old laptop

**Skill:** Good to know; that means keeping the number of lights small. Last question: when
this is done, what should a player see or feel that they don't now?

**Person:** you can tell the ball is above the table. it should feel like a real object, not a sticker

The skill fills in the draft (shown at the end) and runs:

```
python tools/request.py check --project-dir games/feel-test R-0001
```

It prints `R-0001: ready to approve`.

**Skill:** Here is what I recommend.

**Add one or two lights that cast shadows, worked out as the game runs.** In Unity this is
a *Light* component with its Mode set to *Realtime* (GameObject > Light > Point Light in the
editor; in your game it gets added from code in Assets/Game, because your level is built by
code). A shadow under the ball is what will make it look like it sits above the table.

- What it costs: medium. Each light with shadows is drawn again every frame, so more lights
  means a slower game. On an old laptop I would cap it at two lights.
- What it will not do: it will not give you soft light bouncing between surfaces, and it is
  not the way to light a scene with many lights on a weak machine.

What I ruled out, and why:

- **Lighting worked out once ahead of time and saved** (Unity calls this *baked*): it needs
  a level laid out in the editor to work from. Yours is built by code, so there is nothing
  to work from.
- **Saved light samples for moving objects** (*light probes*): these only store that same
  ahead-of-time lighting, so they are out for the same reason.
- **Raising the soft overall light that reaches everything** (*ambient light*): it makes
  things brighter but has no direction, so it cannot add depth.
- **Colour and glow effects on the finished picture** (*post-processing*): these change
  colours; they cannot add light or shadows. It could be its own request later if the
  colours feel dull.

How we will know it worked:

1. The ball and paddles cast shadows and the ball clearly sits above the table. You judge
   this by playing it; no automatic check can tell whether it looks right.
2. There are never more than two of these lights. Checked automatically.
3. Each frame takes under 17 thousandths of a second (about 60 pictures a second) on the
   old laptop. For now this number is written down by hand at the playtest.

You can change either number. **Approve, change or reject?**

**Person:** approve

```
python tools/request.py approve --project-dir games/feel-test R-0001
```

```
R-0001: approved
R-0001: created T-0001, T-0002
```

**Skill:** Recorded as R-0001 and approved. Two work items were created:

- T-0001 (automatic check): a test that fails if there are more than two of these lights is
  written first, then the lights are added so that it passes.
- T-0002 (playtest): yours. Play it, judge the depth, and note the frame time on the laptop.

The tech lead reviews both before any work starts. One suggestion: `docs/direction.md` in
your game is empty. If you write a few lines there about the look you are after, I will
have fewer questions next time. That file is yours; I won't write it.

## The record as written before the recommendation

`requests/R-0001.json` as the skill filled it in. `approve` then sets `status` and
`tickets`. There is no `supersedes` field because this replaces nothing.

```json
{
  "id": "R-0001",
  "status": "draft",
  "ask": "can we make the lighting better? it looks kind of flat",
  "goal": "You can tell the ball is above the table. It should feel like a real object, not a sticker.",
  "topic": "lighting",
  "engine": {"name": "unity", "editor_version": "6000.3.8f1"},
  "facts": {
    "engine": "unity",
    "unity_version": "6",
    "editor_version": "6000.3.8f1",
    "render_pipeline": "built-in",
    "has_scene_objects": false,
    "packages": ["com.unity.multiplayer.center", "com.unity.test-framework"]
  },
  "answers": [
    {"question": "What is the weakest computer this should run well on?", "answer": "An older laptop without a graphics card. \"my nephew plays on an old laptop\""},
    {"question": "When this is done, what should a player see or feel that they don't now?", "answer": "you can tell the ball is above the table. it should feel like a real object, not a sticker"}
  ],
  "choice": {
    "technique": "realtime-lights",
    "engine_name": "Light component with Mode set to Realtime",
    "reason": "The ask says it looks flat, which points to missing shadows. The level is created by code when the game starts (has_scene_objects is false), so lighting must be worked out as the game runs. Two lights at most, because the weakest machine is an older laptop.",
    "cost": "medium"
  },
  "ruled_out": [
    {"technique": "baked-gi", "reason": "Needs a level laid out in the editor; this level is created by code, so there is nothing to bake."},
    {"technique": "light-probes", "reason": "Only stores baked light, and this project cannot have baked lighting."},
    {"technique": "ambient-and-skybox", "reason": "Ambient light has no direction, so it cannot add depth or shadows."},
    {"technique": "post-processing", "reason": "Changes colours on the finished picture; it cannot add light or shadows."}
  ],
  "done_when": [
    {"outcome": "The ball and paddles cast shadows and the ball clearly sits above the table.", "check": "human", "evidence": "Playtest note with before and after screenshots."},
    {"outcome": "At most two realtime lights are enabled.", "check": "unity-test", "evidence": "A Unity test that counts enabled realtime lights and fails above two."},
    {"outcome": "Frame time stays under 17 ms on the older laptop.", "check": "measure", "evidence": "Frame time in milliseconds recorded by hand at playtest."}
  ],
  "tickets": []
}
```

## What the tool wrote

`python tools/request.py list --project-dir games/feel-test`:

```
R-0001  approved   lighting     can we make the lighting better? it looks kind of flat
```

`tickets/T-0001.md` (the playtest ticket T-0002 has the same shape, titled
"Playtest: can we make the lighting better? it looks kind of flat", with the `human` and
`measure` outcomes as its two criteria):

```markdown
---
id: T-0001
title: At most two realtime lights are enabled.
stage: backlog
spec_ref: 
request_ref: R-0001
kind: unity-test
---

# T-0001: At most two realtime lights are enabled.

## Acceptance criteria
<!-- Observable, testable statements, one per line as checkboxes. A ticket cannot move to ready while this is empty (C1). -->
- [ ] At most two realtime lights are enabled. (unity-test: A Unity test that counts enabled realtime lights and fails above two.)

## Out of scope
<!-- What this ticket must not do. A ticket cannot move to ready while this is empty (C1). -->
- Do not use baked-gi: Needs a level laid out in the editor; this level is created by code, so there is nothing to bake.
- Do not use light-probes: Only stores baked light, and this project cannot have baked lighting.
- Do not use ambient-and-skybox: Ambient light has no direction, so it cannot add depth or shadows.
- Do not use post-processing: Changes colours on the finished picture; it cannot add light or shadows.
- Anything R-0001 does not ask for.

## Evidence
<!-- Filled at handoff: checks.py output, test names, replay hashes. -->
```

Running `check R-0001` straight after `new`, before the draft is filled in, prints this and exits
1. It is normal at that point:

```
PROBLEM R-0001: 'goal' must be a non-empty string
PROBLEM R-0001: 'topic' must be a non-empty string
PROBLEM R-0001: 'answers' must list at least one {question, answer}
PROBLEM R-0001: 'choice' must be {technique, engine_name, reason, cost: none|low|medium|high}
PROBLEM R-0001: 'done_when' must be a non-empty list
```

## What to notice

- Two catalog questions were never asked, and the person was told why in plain words.
- Baked lighting was not offered, even though "the lights never change" would normally
  suggest it: the facts rule it out.
- Every engine word arrived after its plain description.
- The cost is medium, so one outcome is checked by a machine (`unity-test`).
- `approve` ran only after the person typed "approve" in reply to the summary.
