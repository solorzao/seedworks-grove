# Example: things are cut off at the edges

Written by hand against `catalog/unity/camera.json` and the facts of `templates/unity-game`
(editor 6000.3.8f1). The conversation is written by hand to show its shape. The commands, their output and the tickets are from a real run of `tools/request.py` on 2026-12-20 against a game scaffolded from the template, with paths shortened to `games/feel-test`.

Setup: the same game, `games/feel-test`. This time the person has filled in part of
`docs/direction.md`:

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

- No camera technique has a `requires`, so the facts rule nothing out.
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

**Set the view once so it shows the whole court, and keep it still.** In Unity this is the
*Camera* component on the Main Camera: its Projection, its Size and its position. Your
notes ask for a flat look, so it will use the flat kind of view where things stay the same
size however far away they are (Unity calls this *orthographic*). Your level is built by
code, so these get set from code in Assets/Game.

- What it costs: nothing while the game runs. It is a settings change.
- What it will not do: if the court ever grows bigger than one screen, a still view cannot
  show all of it at a readable size.

What I ruled out, and why:

- **Only switching between a flat view and a view with depth:** your notes already settle
  the flat look, and on its own this would not stop things being cut off.
- **A view that follows the player, written as a small script:** the whole court fits on
  one screen, so there is nothing to follow.
- **A following view built with Cinemachine** (a Unity add-on of ready-made camera
  behaviours): same reason, and it would add a new package for no gain.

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
    {"question": "Does the whole play area fit on one screen, or is the world bigger than that?", "answer": "Everything fits on one screen"},
    {"question": "When this is done, what should a player see?", "answer": "the whole court with a little margin around it, on any window size i try"}
  ],
  "choice": {
    "technique": "fixed-framing",
    "engine_name": "Camera component: Projection, Size (orthographic) or Field of view (perspective), and the camera's Transform position",
    "reason": "The ask says things are cut off at the edges and the whole play area fits on one screen. docs/direction.md asks for a flat look with no depth, so the projection is orthographic. The level is created by code, so the settings are applied from code in Assets/Game.",
    "cost": "none"
  },
  "ruled_out": [
    {"technique": "projection-choice", "reason": "The direction notes already settle the flat look, and changing only the projection would not stop things being cut off."},
    {"technique": "follow-script", "reason": "The whole play area fits on one screen, so there is nothing to follow."},
    {"technique": "cinemachine-follow", "reason": "The whole play area fits on one screen; a still camera does the job without a new package."}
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
- Do not use projection-choice: The direction notes already settle the flat look, and changing only the projection would not stop things being cut off.
- Do not use follow-script: The whole play area fits on one screen, so there is nothing to follow.
- Do not use cinemachine-follow: The whole play area fits on one screen; a still camera does the job without a new package.
- Anything R-0002 does not ask for.
```

## What to notice

- The direction file answered the `look` question. The skill said so and moved on.
- The direction file's answer is recorded in `choice.reason`, not as an `answers` entry,
  because the question was not asked.
- Cost is `none`, so a single `human` outcome is allowed. Approval creates one playtest
  ticket and nothing else.
- "Cinemachine" was explained the first time it appeared.
