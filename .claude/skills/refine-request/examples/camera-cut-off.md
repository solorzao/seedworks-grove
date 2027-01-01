# Example: things are cut off at the edges

Written by hand against `catalog/godot/camera.json` and the facts of `templates/godot-game`
(Godot 4.8.0). The conversation is written by hand to show its shape. The commands, their output and the tickets are from a real run of `tools/request.py` on 2026-12-25 against a copy of the template at `games/feel-test`.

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
python tools/request.py new --project-dir games/feel-test --ask ' the paddles get cut off at the sides, i cant see the whole court'
```

Facts are as in the lighting example. `topics` lists `camera` with "cut off" and "can't see"
among its everyday words. `new` prints `R-0002`.

What is already answered:

- No camera technique has a `requires`, so the facts rule nothing out. The game's view is a
  `Node2D`, though: `projection-choice` is only there for games made of 3D objects. Out.
- The same file draws the court at one fixed size and never asks how large the window is. So
  the `avoid_when` of `window-stretch`, a view that fits itself into the window already, does
  not hold here.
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
python tools/request.py check --project-dir games/feel-test R-0002 --fingerprint
```

```
R-0002: ready to approve
R-0002: fingerprint 26016ff30e709b7fcbe9028a47cf31a2d24ec2474544d0deb962d7964b10cc41
```

**Skill:** Here is what I recommend.

**Let the whole picture grow and shrink with the window.** So you can look it up: Godot calls
this *stretch*, and it is three settings of the window, *ContentScaleMode*,
*ContentScaleAspect* and *ContentScaleSize*. They are set from code in Assets/Game when the
game starts. The size it works with is the court plus a margin, so that much fits into every
window.

- What it costs: nothing while the game runs. It is a settings change.
- What it will not do: it keeps the shape of the court. In a window that is wider or taller
  than the court, there is empty room at two of its sides. And everything on the court is
  smaller than now, because now you see only the middle of it.

What I ruled out, and why:

- **A still camera that is set far enough back** (in Godot a *Camera2D* with its Position and
  its Zoom): it would show the whole court too, but its zoom fits one window size and has to
  be worked out again for every other one. The settings above do that by themselves.
- **Choosing between a flat view and a view with depth:** only a game made of 3D objects has
  that choice. Yours is drawn in 2D, and your notes already settle the flat look.
- **A view that follows the player, written as a small script:** the whole court fits on
  one screen, so there is nothing to follow.
- **Godot's own following view for 2D games** (a *Camera2D* that glides along behind
  something): same reason.

How we will know it worked:

1. The whole court is visible with a margin, and neither paddle is cut off, in a small, a
   large and a very wide window. You judge this by playing it.
2. The court and its margin grow and shrink with the window. Checked automatically, in a wide
   and in a narrow window.

**Approve, change or reject?**

**Person:** approve

```
python tools/request.py approve --project-dir games/feel-test R-0002 --expect 26016ff30e709b7fcbe9028a47cf31a2d24ec2474544d0deb962d7964b10cc41
```

```
R-0002: approved
R-0002: created T-0003, T-0004
```

Then the skill saves exactly that:

```
git add games/feel-test/requests/R-0002.json games/feel-test/tickets/T-0003.md games/feel-test/tickets/T-0004.md log/events.jsonl
git commit -m "feel-test: R-0002 approved"
```

**Skill:** Approved and saved as R-0002. Two work items were created:

- T-0003 (automatic check): a test that makes the window smaller, once wide and once narrow,
  is written first, then the settings are made so that it passes.
- T-0004 (playtest): yours. Try a small, a large and a very wide window and note whether
  anything is cut off.

The tech lead reviews both before work starts.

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
    "technique": "window-stretch",
    "engine_name": "Window: ContentScaleMode, ContentScaleAspect and ContentScaleSize (project settings display/window/stretch)",
    "reason": "The ask says things are cut off at the edges, and the whole court should be seen in any window. It fits on one screen. The game is drawn in 2D, and its view draws the court at one fixed size, so nothing fits it into the window yet. ContentScaleSize has to be the size of the court plus the margin; with a smaller one the ends stay cut off. docs/direction.md asks for a flat look with no depth.",
    "cost": "none"
  },
  "needs_yes": "nothing",
  "ruled_out": [
    {"technique": "fixed-framing", "reason": "It would show the whole court too, but its zoom has to be worked out again for every window size; the settings of the window do that by themselves."},
    {"technique": "projection-choice", "reason": "Only a game made of 3D objects has this choice. This one is drawn in 2D, and the direction notes already settle the flat look."},
    {"technique": "follow-script", "reason": "The whole play area fits on one screen, so there is nothing to follow."},
    {"technique": "camera2d-follow", "reason": "The whole play area fits on one screen; a still view does the job."}
  ],
  "done_when": [
    {"outcome": "The whole court is visible with a margin and neither paddle is cut off, in a small, a large and a very wide window.", "check": "human", "evidence": "Playtest note with a screenshot of each."},
    {"outcome": "The court and its margin grow and shrink with the window.", "check": "godot-test", "evidence": "A test in Godot that makes the window smaller than ContentScaleSize, once wide and once narrow, and checks each time that GetVisibleRect() still holds all of ContentScaleSize."}
  ],
  "tickets": []
}
```

## What the tool wrote

`tickets/T-0004.md`, kind `playtest`, titled "Playtest: The whole court with a little
margin around it, on any window size.", with the `human` outcome as its one criterion. And the one that is
built, `tickets/T-0003.md`, kind `godot-test`, titled "The court and its margin grow and shrink
with the window.":

```markdown
## Acceptance criteria
- [ ] The court and its margin grow and shrink with the window. (godot-test: A test in Godot that makes the window smaller than ContentScaleSize, once wide and once narrow, and checks each time that GetVisibleRect() still holds all of ContentScaleSize.)

## Out of scope
- Do not use fixed-framing: It would show the whole court too, but its zoom has to be worked out again for every window size; the settings of the window do that by themselves.
- Do not use projection-choice: Only a game made of 3D objects has this choice. This one is drawn in 2D, and the direction notes already settle the flat look.
- Do not use follow-script: The whole play area fits on one screen, so there is nothing to follow.
- Do not use camera2d-follow: The whole play area fits on one screen; a still view does the job.
- Anything R-0002 does not ask for.
```

## What to notice

- The direction file answered the `look` question. The skill said so and moved on.
- The direction file's answer is recorded in `choice.reason`, not as an `answers` entry,
  because the question was not asked.
- The person judges whether the court looks right, and a test sees that the change is there.
  With the first outcome alone they would have got something to play, and nobody would have
  made the change.
- Two techniques would have shown the whole court. The person's own words, "on any window
  size i try", decided between them.
- "Stretch" was explained the first time it appeared.
