# Example: rallies end too fast

The conversation is written by hand to show its shape. The commands and their output are
from a real run of `tools/experiment.py`, `tools/ticket.py` and `tools/checks.py` on
2026-12-25 against a game scaffolded from the template, with the path of the studio's
folder shortened to `/...`. The two playtests were not launched for this example; what
the person says about them is invented.

Setup: `games/feel-test`, the template's Pong with nothing changed. No experiments yet.

## Before the first message

```
python tools/experiment.py list --project-dir games/feel-test
python tools/experiment.py new --project-dir games/feel-test --ask "rallies end too fast"
```

```
no experiments yet
E-0001
```

The draft, `games/feel-test/experiments/E-0001.json`, as the tool wrote it (seeds shortened):

```json
{
  "id": "E-0001",
  "status": "draft",
  "question": "rallies end too fast",
  "request_ref": null,
  "baseline": {
    "ai_dead_zone": 1500,
    "ball_max_speed": 2200,
    "ball_speed_per_hit": 60,
    "ball_start_speed": 1000,
    "paddle_speed": 1200
  },
  "counters": ["points", "score1", "score2", "ticks", "total_hits"],
  "variants": [],
  "fixed": {"seeds": [1, 2, 3, "... to 20"], "ticks": 18000},
  "measures": [],
  "results": null,
  "shortlist": [],
  "decision": null,
  "ticket": null,
  "applied": null
}
```

What the skill works out from the question, before saying anything:

- A rally ends when someone cannot reach the ball. Three different ideas could make that
  happen later: the ball gets fast more slowly (`ball_speed_per_hit`), the ball never gets
  as fast (`ball_max_speed`), or the paddles get there sooner (`paddle_speed`). A fourth
  combines a slower serve with the slower build-up.
- Each change is between a quarter and a half of the value now.
- The measure that speaks to the question is hits per point. It divides by points, so
  points is measured on its own too. The score gap shows whether a change makes the match
  one-sided.

The skill writes these into the draft:

```json
"variants": [
  {"id": "a", "values": {"ball_speed_per_hit": 30}, "tests": "The ball gains speed half as fast after each hit: do rallies last longer?"},
  {"id": "b", "values": {"ball_max_speed": 1600}, "tests": "The ball tops out about a quarter slower: do long rallies stay returnable?"},
  {"id": "c", "values": {"paddle_speed": 1600}, "tests": "Both paddles move a third faster: is the ball reached more often?"},
  {"id": "d", "values": {"ball_speed_per_hit": 30, "ball_start_speed": 750}, "tests": "A serve a quarter slower and a build-up half as fast, together."}
],
"measures": [
  {"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]},
  {"name": "points", "kind": "value", "of": ["points"]},
  {"name": "score_gap", "kind": "gap", "of": ["score1", "score2"]}
]
```

```
python tools/experiment.py check --project-dir games/feel-test E-0001
```

```
E-0001: ready to approve
```

## The conversation

**Skill:** You said: "rallies end too fast". Nobody knows yet which setting fixes that, so I
suggest trying four versions of the game and comparing them with the game as it is now.
This is E-0001, the number of this experiment.

| | What changes | What it tests |
|---|---|---|
| a | The ball gets faster half as quickly each time a paddle hits it (30 instead of 60) | Do rallies last longer if the ball speeds up more gently? |
| b | The fastest the ball can ever get is about a quarter lower (1600 instead of 2200) | Do long rallies stay returnable? |
| c | Both paddles, yours and the computer's, move a third faster (1600 instead of 1200) | Is the ball reached more often? |
| d | The serve is a quarter slower (750 instead of 1000) and the ball gets faster half as quickly (30 instead of 60) | Both together |

What gets measured for each: how many times the ball is hit before someone scores; how many
points are scored; and how far apart the two scores end up.

How it runs: nobody has to play. The game's own computer opponent plays against a very
simple robot player standing in for you, the same for every version, for five minutes of
game time, repeated from 20 slightly different starts. Nothing in your game changes. The
result is a rough guide for choosing what to play, not a verdict.

You can change, add or drop any of these now. Once you approve, the plan is fixed; changing
it later means abandoning this experiment and starting a new one.

**Approve, change or abandon?**

**Person:** drop b, i dont care about top speed. rest is fine

"Rest is fine" came with a change, so it is not approval of the changed plan. The skill
takes b out of the draft and checks again:

```
python tools/experiment.py check --project-dir games/feel-test E-0001
```

```
E-0001: ready to approve
```

**Skill:** Done, b is out. The plan is now three versions:

| | What changes | What it tests |
|---|---|---|
| a | The ball gets faster half as quickly each time a paddle hits it (30 instead of 60) | Do rallies last longer if the ball speeds up more gently? |
| c | Both paddles move a third faster (1600 instead of 1200) | Is the ball reached more often? |
| d | The serve is a quarter slower (750 instead of 1000) and the ball gets faster half as quickly (30 instead of 60) | Both together |

Measured and run as before. **Approve, change or abandon?**

**Person:** approve

```
python tools/experiment.py approve --project-dir games/feel-test E-0001
```

```
E-0001: approved
```

That yes is a decision: it is committed at once, the draft with it.

```
git add games/feel-test/experiments/E-0001.json log/events.jsonl
git commit -m "feel-test: E-0001 approved"
```

```
python tools/experiment.py run --project-dir games/feel-test E-0001
```

```
variant  ball_speed_per_hit  ball_start_speed  paddle_speed  hits_per_point  points  score_gap
current                  60              1000          1200            9.57   16.00       2.80
a                        30              1000          1200           16.68    8.95       2.45
c                        60              1000          1600           17.69   10.00       3.20
d                        30               750          1200           25.78    5.00       1.70
E-0001: ran 3 variants over 20 seeds
```

**Skill:** Here is what the automatic runs gave:

```
variant  ball_speed_per_hit  ball_start_speed  paddle_speed  hits_per_point  points  score_gap
current                  60              1000          1200            9.57   16.00       2.80
a                        30              1000          1200           16.68    8.95       2.45
c                        60              1000          1600           17.69   10.00       3.20
d                        30               750          1200           25.78    5.00       1.70
```

How to read it: the first three number columns are the settings each row used. The last
three are what was measured: hits before someone scores, points scored in the five minutes,
and how far apart the scores ended. "current" is your game as it is now.

- **Now:** about 10 hits before someone scores, and about 16 points in the five minutes.
- **a** (ball speeds up half as quickly): about 17 hits, 1.7 times as many as now, and about 9 points.
- **c** (paddles a third faster): about 18 hits, 1.8 times as many as now, and about 10 points.
- **d** (slower serve and gentler speed-up): about 26 hits, 2.7 times as many as now, and about 5 points.

What these numbers cannot tell you:

- The stand-in is not a person. It is a very simple robot player that only chases the
  ball. The table shows that rallies get longer in all three; it cannot show that any of
  them feels better. Only playing can.
- The 20 runs are close to copies of each other: the start only decides which way and at
  what angle the ball is served. Treat each row as roughly one match of five minutes, not
  twenty. The difference between a and c is too small to mean anything; that all three are
  longer than now, and d the longest, is a large one.
- c also made the robot player's paddle faster, so that row mixes two effects.

Which of a, c and d would you like to play yourself? Up to three, or none.

**Person:** a and d

```
python tools/experiment.py shortlist --project-dir games/feel-test E-0001 a d
```

```
E-0001: shortlist a, d
```

**Skill:** Noted: a and d. I'll start a for you now. Before you play, three things to look
for. A small yellow tag in the top-right corner reads `variant E-0001/a`. It stays when F3
hides the debug line. No tag: the game is playing its usual values. The whole window dark
red with large text: the game is not playing at all. Close it and say so. Tell me
when you have played, and I'll start d. Would you like to play the game as it is now first,
to compare?

**Person:** no, i know how it plays now

The skill follows `.claude/commands/playtest.md` for `games/feel-test experiment E-0001 a`.
That command runs the checks and then:

```
python tools/experiment.py play-file --project-dir games/feel-test E-0001 a
```

```
/.../games/feel-test/.studio/play/E-0001-a.json
Play it: python tools/godot_run.py play "/.../games/feel-test" --tuning "/.../games/feel-test/.studio/play/E-0001-a.json" --variant E-0001/a
```

and starts the game with the command in that second line.

**Person:** played it. much better, you actually get a rally going

The same for d (`play-file ... E-0001 d` prints `/.../games/feel-test/.studio/play/E-0001-d.json`
and the command for `E-0001/d`).

**Person:** played d. bit sleepy at the start

**Skill:** Which one do you pick, a or d, or neither and keep the game as it is? And one
line on why.

**Person:** a. it keeps the serve lively and the rally still gets going; d felt sleepy at the start

```
python tools/experiment.py decide --project-dir games/feel-test E-0001 a --reason "a keeps the serve lively and the rally still gets going; d felt sleepy at the start"
```

```
E-0001: decided a
E-0001: created T-0001
```

```
git add games/feel-test/experiments/E-0001.json games/feel-test/tickets/T-0001.md log/events.jsonl
git commit -m "feel-test: E-0001 decided, a"
```

**Skill:** Recorded and saved: you picked a, which you played. A work item was created (the studio
calls it a ticket), T-0001. It says one setting will change: how much faster the ball gets
on each hit becomes 30 (was 60). Your game has not changed yet. The studio's `qa` agent
puts the picked setting into the game under that work item and runs every automatic check;
ask for "apply T-0001" when you want that done. The pick for E-0001 cannot be changed. Until
it is applied you can still give the whole experiment up; after that, to try something
else, we open a new experiment.

## What the tool wrote

`tickets/T-0001.md`, kind `tuning`, `experiment_ref: E-0001`, titled "Apply E-0001 variant a":

```markdown
## Acceptance criteria
- [ ] ball_speed_per_hit is 30 (was 60)
- [ ] python tools/checks.py ends in RESULT: PASS

## Out of scope
- Any value E-0001 variant a does not change.
```

In the record: `"status": "decided"`, `"shortlist": ["a", "d"]`, `"decision": {"choice":
"a", "reason": "a keeps the serve lively and the rally still gets going; d felt sleepy at
the start"}`, `"ticket": "T-0001"`, `"applied": null`.

## Afterwards: QA applies the pick (not part of the skill)

```
python tools/experiment.py apply --project-dir games/feel-test E-0001
```

```
BLOCKED [C27] C27 experiment contract (P6): E-0001 cannot be applied: its ticket T-0001 is in backlog; move T-0001 to building first (`python tools/ticket.py move --project-dir games/feel-test T-0001 building`)
```

```
python tools/ticket.py move --project-dir games/feel-test T-0001 building
python tools/experiment.py apply --project-dir games/feel-test E-0001
python tools/checks.py games/feel-test
```

```
T-0001: backlog -> building
E-0001: applied a (T-0001)
ID   CHECK               STATUS   DETAIL
C7   static gate         PASS     build clean; lint clean (9 Sim files); game.json valid
C8   boot smoke          PASS     all 34 tests passed; smoke 600 ticks ok (game tuning); not started in Godot
C9   determinism         PASS     1 tape(s) x2 processes identical and match expected.json
C25  request contract    PASS     3 catalog topics valid; no requests; 1 ticket checked
C27  experiment contract PASS     1 experiment valid (1 decided); tuning matches E-0001
C28  map contract        PASS     23 parts (23 to decide); 0 marked done
RESULT: PASS
```

`apply` wrote `Assets/tuning.json`:

```json
{
  "ai_dead_zone": 1500,
  "ball_max_speed": 2200,
  "ball_speed_per_hit": 30,
  "ball_start_speed": 1000,
  "paddle_speed": 1200
}
```

It also recorded `tests/tapes/sample.json` again with these values, put the new hash in
`tests/expected.json`, and set `"applied": {"ticket": "T-0001", "values": {...}, "seq": 1}`
in the record.

## What to notice

- Nothing was asked before the plan. The plan itself was the first message, and it ended
  with the one question.
- "Rest is fine" arrived with a change. The skill changed the draft, checked it, showed the
  whole plan again and asked again.
- Every number shown to the person came with what it is and what it was.
- `points` was measured because `hits_per_point` divides by it: a run in which nobody
  scores is left out of that average, and a row with few points stands on few rallies.
- The skill said which rows moved and by how much, and that a and c cannot be told
  apart by the numbers. It did not say which is best.
- The approval and the pick were committed as soon as they were given, each with the
  studio's log, and nothing else with them.
- The pick and the reason are the person's words. The game changed only when QA ran
  `apply` under the ticket.
