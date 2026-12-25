# Example: things are cut off at the edges

Written by hand against `catalog/godot/camera.json` and the facts of `templates/godot-game`
(Godot 4.8.0). The conversation is written by hand to show its shape. The commands, their output and the tickets are from a real run of `tools/request.py` on 2026-12-25 against a copy of the template, with paths shortened to `games/feel-test`.

Setup: the same game, `games/feel-test`. Take its view to have been changed since: it draws
the court at one fixed size, and both ends lie outside the window. This time the person has
filled in part of `docs/direction.md`:

```markdown
## Look
Flat, like paper cut-outs on a table. No 3D depth.
```

## Before the first message

```
python tools/request.py facts --project-dir games/feel-test
python tools/request.py topics --project-dir games/feel-test
python tools/request.py new --project-dir games/feel-test --ask "the paddles get cut off at the sides, i cant see the whole court"
```

Facts are as in the lighting example. `topics` lists `camera` with "cut off" and "can't see"
among its everyday words. `new` prints `R-0002`.

What is already answered:

- No camera technique has a `requires`, so the facts rule nothing out. The game's view is a
  `Node2D`, though: `projection-choice` is only there for games made of 3D objects. Out.
- `what-is-wrong`: the ask says it, "cut off at the sides".
- `look`: the direction file says flat, no depth. Skip it and say so.
- `world-size` is still open. Ask it.

## The conversation

**Skill:** I read your project and your direction notes first. You said the paddles are cut
off at the sides, and your notes say the game should look flat, like paper cut-outs, so I
won't ask about either of those.

One question: does the whole play area fit on one screen, or is the world bigger than that?
I ask because if everything fits, the view can simply stay still, which is the simplest fix.

a. Everything fits on one screen
b. The world is bigger than one screen
c. I don't know

**Person:** a

**Skill:** Last question: when this is done, what should a player see?

**Person:** the whole court with a little margin around it, on any window size i try

The skill fills in the draft (shown at the end) and runs:

```
python tools/request.py check --project-dir games/feel-test R-0002
```

It prints `R-0002: ready to approve`.

**Skill:** Here is what I recommend.

**Set the view so it shows the whole court, and keep it still.** So you can look it up: in
Godot this is the Position and the Zoom of a *Camera2D*. Your game draws its whole picture by
itself and has no camera, so the same is done in its own code in Assets/Game: it works out
how large it may draw the court so that all of it fits into the window with a margin, and
does so again when the window gets another size.

- What it costs: nothing while the game runs. It is a settings change.
- What it will not do: if the court ever grows bigger than one screen, a still view cannot
  show all of it at a readable size.

What I ruled out, and why:

- **Making the whole picture grow and shrink with the window** (Godot calls this
  *stretch*): the court does not fit even in the window the game opens in, so this would only
  make the cut-off picture larger or smaller.
- **Choosing between a flat view and a view with depth:** only a game made of 3D objects has
  that choice. Yours is drawn in 2D, and your notes already settle the flat look.
- **A view that follows the player, written as a small script:** the whole court fits on
  one screen, so there is nothing to follow.
- **Godot's own following view for 2D games** (a *Camera2D* that glides along behind
  something): same reason.

How we will know it worked:

1. The whole court is visible with a margin, and neither paddle is cut off, at each window
   size you try. You judge this by playing it.

Because this costs nothing, I am not adding an automatic check. Say so if you want one.
**Approve, change or reject?**

**Person:** approve

```
python tools/request.py approve --project-dir games/feel-test R-0002
```

```
R-0002: approved
R-0002: created T-0003
```

**Skill:** Recorded as R-0002 and approved. One work item was created: T-0003 (playtest),
which is yours: try a few window sizes and note whether anything is cut off. The tech lead
reviews it before work starts.

## The record as written before the recommendation

```json
{
  "id": "R-0002",
  "status": "draft",
  "ask": "the paddles get cut off at the sides, i cant see the whole court",
  "goal": "The whole court with a little margin around it, on any window size.",
  "topic": "camera",
  "engine": {"name": "godot", "editor_version": "4.8.0"},
  "facts": {
    "engine": "godot",
    "editor_version": "4.8.0",
    "renderer": "forward_plus",
    "has_scene_objects": false
  },
  "answers": [
    {"question": "Does the whole play area fit on one screen, or is the world bigger than that?", "answer": "Everything fits on one screen"},
    {"question": "When this is done, what should a player see?", "answer": "the whole court with a little margin around it, on any window size i try"}
  ],
  "choice": {
    "technique": "fixed-framing",
    "engine_name": "Camera2D: Position and Zoom; or Camera3D: Position, and Size (orthogonal) or Fov (perspective)",
    "reason": "The ask says things are cut off at the edges and the whole play area fits on one screen. docs/direction.md asks for a flat look with no depth, and the game is drawn in 2D. Its view draws everything itself, so it needs no camera: the code in Assets/Game fits the court into the window.",
    "cost": "none"
  },
  "ruled_out": [
    {"technique": "window-stretch", "reason": "The court does not fit even in the window the game opens in; this would only make the cut-off picture larger or smaller."},
    {"technique": "projection-choice", "reason": "Only a game made of 3D objects has this choice. This one is drawn in 2D, and the direction notes already settle the flat look."},
    {"technique": "follow-script", "reason": "The whole play area fits on one screen, so there is nothing to follow."},
    {"technique": "camera2d-follow", "reason": "The whole play area fits on one screen; a still view does the job."}
  ],
  "done_when": [
    {"outcome": "The whole court is visible with a margin and neither paddle is cut off, at each window size tried.", "check": "human", "evidence": "Playtest note with a screenshot at each window size."}
  ],
  "tickets": []
}
```

## What the tool wrote

One ticket, `tickets/T-0003.md`, kind `playtest`, titled "Playtest: the paddles get cut off
at the sides, i cant see the whole court":

```markdown
## Acceptance criteria
- [ ] The whole court is visible with a margin and neither paddle is cut off, at each window size tried. (human: Playtest note with a screenshot at each window size.)

## Out of scope
- Do not use window-stretch: The court does not fit even in the window the game opens in; this would only make the cut-off picture larger or smaller.
- Do not use projection-choice: Only a game made of 3D objects has this choice. This one is drawn in 2D, and the direction notes already settle the flat look.
- Do not use follow-script: The whole play area fits on one screen, so there is nothing to follow.
- Do not use camera2d-follow: The whole play area fits on one screen; a still view does the job.
- Anything R-0002 does not ask for.
```

## What to notice

- The direction file answered the `look` question. The skill said so and moved on.
- The direction file's answer is recorded in `choice.reason`, not as an `answers` entry,
  because the question was not asked.
- Cost is `none`, so a single `human` outcome is allowed. Approval creates one playtest
  ticket and nothing else.
- "Stretch" was explained the first time it appeared.
