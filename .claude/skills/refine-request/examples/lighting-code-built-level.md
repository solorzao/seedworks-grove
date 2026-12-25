# Example: better lighting in a game whose level is built by code

Written by hand against `catalog/godot/lighting.json` and the facts of `templates/godot-game`
(Godot 4.8.0). The conversation is written by hand to show its shape. The commands, their output and the tickets are from a real run of `tools/request.py` on 2026-12-25 against a copy of the template at `games/feel-test`.

Setup: a game made from the template at `games/feel-test`. `docs/direction.md` is
still empty.

## Before the first message

```
python tools/request.py facts --project-dir games/feel-test
```

```json
{
  "engine": "godot",
  "editor_version": "4.8.0",
  "renderer": "forward_plus",
  "has_scene_objects": false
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
- The game's view, `Assets/Game/PongView.cs`, is a `Node2D`: the game is drawn in 2D.
  `realtime-lights`, `realtime-gi` and `ambient-occlusion` only reach 3D objects. Out.
- The questions `lights-change` and `objects-move` only choose between baked and realtime
  lighting. Baked is out, so both are settled. Skip them.
- "It looks flat" in the ask already answers `what-is-wrong`. Confirm it; do not re-ask it
  from scratch.

## The conversation

**Skill:** I've looked at your project. Three things I found, so I don't have to ask you:

- Nothing in your game is laid out and saved ahead of time; it builds what it shows from
  code when it starts.
- Your game is drawn in 2D, like a picture on paper, and not made of 3D objects. Godot has
  separate lights for the two.
- You said it looks flat. That usually means there are no shadows, or no sense of where the
  light is coming from.

One question at a time from here. First: what is the weakest computer this should run well on?
I ask because lights that are worked out again every frame while the game runs (these are
called *realtime*) are the lighting choice that costs the most speed.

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

**Hang one or two lamps over the table that cast shadows, worked out as the game runs.** So
you can look it up: in Godot such a lamp is a *PointLight2D*, and the ball and each paddle
get a *LightOccluder2D*, which is what makes them cast a shadow. Both get added from code in
Assets/Game, because your level is built by code. A shadow beside the ball is what will make
it look like it sits above the table.

- What it costs: medium. Each lamp is worked out again every frame for everything it touches,
  so more lamps means a slower game. On an old laptop I would cap it at two lamps.
- What it will not do: it will not light everything evenly; the table gets darker away from
  the lamps. Your table is almost black now, and a shadow hardly shows on that, so it gets a
  lighter colour as part of this.

What I ruled out, and why:

- **Lighting worked out once ahead of time and saved** (Godot calls this *baked*): it needs
  a level that is laid out and saved to work from. Yours is built by code, so there is
  nothing to work from.
- **Saved light samples for moving objects** (*light probes*): these only store that same
  ahead-of-time lighting, so they are out for the same reason.
- **Lamps for 3D objects**, **light that bounces off one surface onto another** (*global
  illumination*) and **darker corners where things touch** (*ambient occlusion*): these three
  only reach 3D objects, and your game is drawn in 2D.
- **Raising the soft overall light that reaches everything** (*ambient light*): it makes
  things brighter but has no direction, so it cannot add depth.
- **Colour and glow effects on the finished picture** (*post-processing*): these change
  colours; they cannot add light or shadows. It could be its own request later if the
  colours feel dull.

How we will know it worked:

1. The ball and paddles cast shadows and the ball clearly sits above the table. You judge
   this by playing it; no automatic check can tell whether it looks right.
2. There are never more than two of these lamps. Checked automatically.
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

- T-0001 (automatic check): a test that fails if there are more than two of these lamps is
  written first, then the lamps are added so that it passes.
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
  "engine": {"name": "godot", "editor_version": "4.8.0"},
  "facts": {
    "engine": "godot",
    "editor_version": "4.8.0",
    "renderer": "forward_plus",
    "has_scene_objects": false
  },
  "answers": [
    {"question": "What is the weakest computer this should run well on?", "answer": "An older laptop without a graphics card. \"my nephew plays on an old laptop\""},
    {"question": "When this is done, what should a player see or feel that they don't now?", "answer": "you can tell the ball is above the table. it should feel like a real object, not a sticker"}
  ],
  "choice": {
    "technique": "lights-2d",
    "engine_name": "PointLight2D or DirectionalLight2D, with LightOccluder2D for what casts a shadow",
    "reason": "The ask says it looks flat, which points to missing shadows. The level is created by code when the game starts (has_scene_objects is false), so lighting must be worked out as the game runs. The game's view is a Node2D, so only lights for 2D reach it. The table is almost black, where a shadow hardly shows, so it gets a lighter colour with this. Two lights at most, because the weakest machine is an older laptop.",
    "cost": "medium"
  },
  "ruled_out": [
    {"technique": "baked-gi", "reason": "Needs a level that is laid out and saved; this level is created by code, so there is nothing to bake."},
    {"technique": "light-probes", "reason": "Only stores baked light, and this project cannot have baked lighting."},
    {"technique": "realtime-lights", "reason": "These lights only reach 3D objects, and this game is drawn in 2D."},
    {"technique": "realtime-gi", "reason": "Only reaches 3D objects, and this game is drawn in 2D."},
    {"technique": "ambient-occlusion", "reason": "Only reaches 3D objects, and this game is drawn in 2D."},
    {"technique": "ambient-and-skybox", "reason": "Ambient light has no direction, so on its own it cannot add depth or shadows. Darkening the picture so that the lamps stand out is part of lights-2d."},
    {"technique": "post-processing", "reason": "Changes colours on the finished picture; it cannot add light or shadows."}
  ],
  "done_when": [
    {"outcome": "The ball and paddles cast shadows and the ball clearly sits above the table.", "check": "human", "evidence": "Playtest note with before and after screenshots."},
    {"outcome": "At most two lights are switched on.", "check": "godot-test", "evidence": "A test in Godot that counts the visible Light2D nodes and fails above two."},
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
title: At most two lights are switched on.
stage: backlog
spec_ref: 
request_ref: R-0001
kind: godot-test
---

# T-0001: At most two lights are switched on.

## Acceptance criteria
<!-- Observable, testable statements, one per line as checkboxes. A ticket cannot move to ready while this is empty (C1). -->
- [ ] At most two lights are switched on. (godot-test: A test in Godot that counts the visible Light2D nodes and fails above two.)

## Out of scope
<!-- What this ticket must not do. A ticket cannot move to ready while this is empty (C1). -->
- Do not use baked-gi: Needs a level that is laid out and saved; this level is created by code, so there is nothing to bake.
- Do not use light-probes: Only stores baked light, and this project cannot have baked lighting.
- Do not use realtime-lights: These lights only reach 3D objects, and this game is drawn in 2D.
- Do not use realtime-gi: Only reaches 3D objects, and this game is drawn in 2D.
- Do not use ambient-occlusion: Only reaches 3D objects, and this game is drawn in 2D.
- Do not use ambient-and-skybox: Ambient light has no direction, so on its own it cannot add depth or shadows. Darkening the picture so that the lamps stand out is part of lights-2d.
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
- No fact says that the game is drawn in 2D. The skill read it from the game's view, and three
  more techniques were out.
- Every engine word arrived after its plain description.
- The cost is medium, so one outcome is checked by a machine (`godot-test`).
- `approve` ran only after the person typed "approve" in reply to the summary.
