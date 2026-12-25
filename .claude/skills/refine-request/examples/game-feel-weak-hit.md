# Example: the hit feels weak, and the direction file says no shaking

Written by hand against `catalog/godot/game-feel.json` and the facts of
`templates/godot-game` (Godot 4.8.0). The conversation is written by hand to show its shape. The commands, their output and the tickets are from a real run of `tools/request.py` on 2026-12-25 against a copy of the template at `games/feel-test`.

Setup: the same game, `games/feel-test`. `docs/direction.md` now also has:

```markdown
## Things to avoid
Nothing that shakes or flashes the whole screen. My dad gets motion sick.
```

## Before the first message

```
python tools/request.py facts --project-dir games/feel-test
python tools/request.py topics --project-dir games/feel-test
python tools/request.py new --project-dir games/feel-test --ask ' when the ball hits the paddle it feels like nothing happened. can you add some screen shake or something'
```

`topics` lists `game-feel` with "feels weak", "screen shake" and "hits". `new` prints `R-0003`.

What is already answered:

- No game-feel technique has a `requires`, so the facts rule nothing out.
- `which-moment`: the ask names it, the ball hitting the paddle.
- `comfort` (should players be able to turn screen shake off?): the direction file goes
  further and says no shaking at all. Skip it.
- The ask suggests screen shake. The direction file says to avoid it. That is a conflict,
  and the person decides it, so it is the first thing to raise.

## The conversation

**Skill:** I read your project and your direction notes first. You named the moment (the
ball hitting the paddle), so I won't ask which one.

You suggested screen shake, which means jolting the whole view for a fraction of a second so
a hit feels heavy. Your own notes say: "Nothing that shakes or flashes the whole screen. My
dad gets motion sick." Those two disagree, so which should win?

a. Keep my notes: no screen shake, find another way
b. Use screen shake anyway (you would then update your notes yourself)
c. I don't know

**Person:** oh right. a

**Skill:** Then screen shake is out. Next: how strong should the feedback be? Agreeing this
first avoids tuning it twice.

a. Subtle
b. Clear
c. Strong and dramatic
d. I don't know

**Person:** d

**Skill:** Here is the trade-off. Subtle means small, short effects that some players will
not consciously notice. Strong means several effects at once that take over the screen for
a moment, which gets tiring for something that happens every couple of seconds like a paddle
hit. I'd suggest "Clear": anyone would notice it, and it does not get in the way. Is "Clear"
fine?

**Person:** yes

**Skill:** Last question: when this is done, what should a player see or feel at the moment
of the hit?

**Person:** like you actually smacked it. a little pop

The skill fills in the draft (shown at the end) and runs:

```
python tools/request.py check --project-dir games/feel-test R-0003 --fingerprint
```

```
R-0003: ready to approve
R-0003: fingerprint 3b10575cde8f9df92e9d5de027f958b8e772418f7d9cdd01bf7444c1101d2da5
```

**Skill:** Here is what I recommend.

**A small burst of sparks where the ball meets the paddle.** The sparks are many small,
short-lived images that together make one effect (Godot calls each one a *particle*, and
the feature is *CpuParticles2D*). It gets added from code in Assets/Game and goes off
whenever the game's rules record a paddle hit.

- What it costs: low. A few sparks are cheap; the cost grows with how many are alive at
  once, and a cap keeps that small.
- What it will not do: it adds no sound and does not change how the ball moves. If the
  screen gets busy later, a burst can hide what the player needs to see.

What I ruled out, and why:

- **Shaking the view:** your direction notes say to avoid it.
- **Freezing the action for a few frames at the moment of the hit** (called a *hit pause*):
  paddle hits happen every couple of seconds, and that many pauses would make the game feel
  like it is stuttering. It also belongs with "Strong", not "Clear".
- **A sound for the hit:** it would help too, but finding or making the sound is a separate
  piece of work. It can be its own request.
- **Briefly flattening the ball as it bounces, the way a rubber ball does** (*squash and
  stretch*): also a good later request; one change at a time lets you judge each on its own.

How we will know it worked:

1. A paddle hit feels like you actually smacked the ball. You judge this by playing it; no
   automatic check can tell whether it feels good.
2. The sparks clean up after themselves: after 100 hits there are no more spark objects
   than before the first. Checked automatically.

**Approve, change or reject?**

**Person:** can the sound be part of this one

**Skill:** I'd keep it separate: one request records one feature, so each can be judged and
undone on its own. I can start a sound request right after this one. For this one:
**approve, change or reject?**

**Person:** ok approve

```
python tools/request.py approve --project-dir games/feel-test R-0003 --expect 3b10575cde8f9df92e9d5de027f958b8e772418f7d9cdd01bf7444c1101d2da5
```

```
R-0003: approved
R-0003: created T-0005, T-0006
```

Then the skill saves exactly that:

```
git add games/feel-test/requests/R-0003.json games/feel-test/tickets/T-0005.md games/feel-test/tickets/T-0006.md log/events.jsonl
git commit -m "feel-test: R-0003 approved"
```

**Skill:** Approved and saved as R-0003. Two work items were created:

- T-0005 (automatic check): the clean-up test is written first, then the sparks are built
  so that it passes.
- T-0006 (playtest): yours. Play it and say whether the hit has its pop.

The tech lead reviews both before work starts. Shall I start the request for the hit sound?

## The record as written before the recommendation

```json
{
  "id": "R-0003",
  "status": "draft",
  "ask": "when the ball hits the paddle it feels like nothing happened. can you add some screen shake or something",
  "goal": "A paddle hit feels like you actually smacked the ball: a little pop.",
  "topic": "game-feel",
  "engine": {"name": "godot", "editor_version": "4.8.0"},
  "facts": {
    "engine": "godot",
    "editor_version": "4.8.0",
    "renderer": "forward_plus",
    "has_scene_objects": false
  },
  "answers": [
    {"question": "Your notes say to avoid anything that shakes the whole screen, and you suggested screen shake. Which should win?", "answer": "Keep my notes: no screen shake, find another way"},
    {"question": "How strong should the feedback be?", "answer": "I don't know. Accepted the suggested default: Clear"},
    {"question": "When this is done, what should a player see or feel at the moment of the hit?", "answer": "like you actually smacked it. a little pop"}
  ],
  "choice": {
    "technique": "particles",
    "engine_name": "CpuParticles2D or CpuParticles3D with OneShot; GpuParticles2D or GpuParticles3D for thousands at once",
    "reason": "The moment is a hit (from the ask) and the strength is Clear. docs/direction.md rules out anything that shakes the whole screen, and the person confirmed that. A particle burst makes the impact visible without moving the view.",
    "cost": "low"
  },
  "ruled_out": [
    {"technique": "screen-shake", "reason": "docs/direction.md says to avoid anything that shakes the whole screen, and the person chose to keep that."},
    {"technique": "hit-pause", "reason": "Paddle hits happen every couple of seconds; frequent pauses would make the game feel like it is stuttering."},
    {"technique": "sound-cue", "reason": "Would also help, but is a separate piece of work; left for its own request."},
    {"technique": "squash-and-stretch", "reason": "Left for its own request so each change can be judged on its own."}
  ],
  "done_when": [
    {"outcome": "A paddle hit feels like you actually smacked the ball.", "check": "human", "evidence": "Playtest note."},
    {"outcome": "After 100 paddle hits there are no more particle nodes than before the first.", "check": "godot-test", "evidence": "A test in Godot that triggers the effect 100 times and checks that the number of particle nodes returns to its starting value."}
  ],
  "tickets": []
}
```

## What the tool wrote

`python tools/request.py list --project-dir games/feel-test`:

```
R-0001  approved   lighting     can we make the lighting better? it looks kind of flat
R-0002  approved   camera       the paddles get cut off at the sides, i cant see the whole court
R-0003  approved   game-feel    when the ball hits the paddle it feels like nothing happened. can you add some screen shake or something
```

- `tickets/T-0005.md`, kind `godot-test`, titled "After 100 paddle hits there are no more
  particle nodes than before the first."
- `tickets/T-0006.md`, kind `playtest`, titled "Playtest: when the ball hits the paddle it
  feels like nothing happened. can you add some screen shake or something", with one
  criterion: "A paddle hit feels like you actually smacked the ball. (human: Playtest note.)"

Both list the four ruled-out techniques under Out of scope, for example
"Do not use screen-shake: docs/direction.md says to avoid anything that shakes the whole
screen, and the person chose to keep that."

## What to notice

- The conflict with the direction file was raised first, quoted, and decided by the person.
  It was asked, so it is in `answers`.
- "I don't know" got a short trade-off and a suggested default, then a confirmation.
- "Can the sound be part of this one" was a question, not approval. The skill answered it
  and asked again.
- The skill never offered to edit `docs/direction.md`.
