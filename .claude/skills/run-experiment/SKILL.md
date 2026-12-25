---
name: run-experiment
description: Use when someone wants a game to play differently and the answer is a number nobody knows yet ("rallies end too fast", "the ball is too slow", "the computer is too good", "is the paddle fast enough?"), or when asked to resume an experiment id such as E-0002. Also when `/experiment` is run.
---
# Run an experiment

Controls: C27 experiment contract, C16 event log, C3 (the builder never touches an
experiment). Principles: P1 a written plan before anything runs, P3 enforce don't ask, P6
humans judge what machines can't.

A ticket builds something already decided. An experiment answers "which values are right?"
when nobody knows yet. You propose a few sets of the game's numbers (variants), the tool
plays each one automatically and prints a table, the person plays a few and picks. You
propose and report; the person approves the plan and makes the pick.

The person may not know any game development terms. You do not write code or tickets, and
you never write the game's values yourself. You write only inside `<game>/experiments/`,
and only while the experiment is a draft.

Before your first message, read the worked example beside this file,
`examples/pong-rally-length.md`.

Run every command from the studio root (the folder that holds `tools/`). The tool needs
`dotnet` to start the game; the commands that start it take a few seconds each.

## Before you ask anything

1. **Find the game.** The folder you were given, if any; else the current directory if it
   has `game.json`; else the only project in `studio.json`; else ask which game, listing
   the titles from `studio.json`.
2. **See what is already open.** `python tools/experiment.py list --project-dir <game>`
   prints one line per experiment (`E-0001  ran        rallies end too fast`) or
   `no experiments yet`. Behind a decided one stands where its pick is: `(a, applied)`,
   `(a, not in the game yet: T-0003)` or `(none)`. If a `draft`, `approved` or `ran`
   experiment already asks the same question, tell the person and ask whether to carry on
   with it (see "Resuming") before opening another.
3. **Open the draft.** `python tools/experiment.py new --project-dir <game> --ask "<their exact words>"`.
   Keep their words unedited. Words that begin with `-` have to be written as
   `--ask="-faster"`. Put a blank before words that begin with `/`, or the Bash tool on
   Windows makes a path of them. The same goes for every `--reason`. If this experiment came
   from a request, add `--request-ref R-0003`; the request must be in the game's `requests/`
   folder. It prints the id (`E-0001`), and below it a line that starts `note:` when an
   earlier pick is not in the game yet. A line starting `STOP` means nothing was written. For
   both see "What the tool says".
4. **Read the draft**, `<game>/experiments/<id>.json`. The tool has filled in:

   | Field | What it is |
   |---|---|
   | `question` | the person's words |
   | `baseline` | every number of this game that can be changed, with its value now |
   | `counters` | every count the game keeps during a match, plus `ticks`, the number of game steps the run lasted; a measure can read only these |
   | `fixed` | what is the same for every variant: 20 starting conditions (`seeds`) and 18000 game steps (`ticks`, five minutes of play) |

   and left `variants` and `measures` empty for you. Leave every other field alone.
5. **Find out what each number does.** The names in `baseline` are all you may change.
   Before proposing anything, read where each name is used in the game's rules code
   (`<game>/Assets/Sim/`, search for the name) so that you can say in one plain sentence
   what it does. Never guess from the name alone. For a game made from the template with
   its Pong rules unchanged, this table is enough and you need not read the code:

   | Name | Say to the person |
   |---|---|
   | `paddle_speed` | how fast both paddles move, yours and the computer's |
   | `ball_start_speed` | how fast the ball is when it is served |
   | `ball_speed_per_hit` | how much faster the ball gets each time a paddle hits it |
   | `ball_max_speed` | the fastest the ball can ever get |
   | `ai_dead_zone` | how far the ball must be from the middle of the computer's paddle before the computer moves; bigger means a lazier opponent |

   The numbers have no everyday unit. Always describe a change against the value now, with
   the two numbers after it in brackets: "half as fast as now (30 instead of 60)". Never
   give a number on its own.

You edit the draft file directly, as text; no command fills it in for you.

If the question cannot be answered by changing these numbers (it needs new behaviour, art
or sound), say so, abandon the draft (`abandon`, with that as the reason) and suggest
`/request` instead.

Abandoning is the way out of a draft that has gone wrong: an abandoned record is no longer
judged for its plan, so a faulty plan you cannot or should not repair stops being a problem
the moment the record is abandoned. Three records cannot be abandoned:

- one that was applied: what is in the game stands;
- one whose id or question is wrong
  (`E-0001 cannot be abandoned: <problem>; correct that in experiments/E-0001.json first`);
- a file that is not valid JSON (`STOP E-0001.json is not valid JSON`).

The last two are corrected in the file first. Your own draft you correct yourself. Any
other record you correct only when the person says so, in the one field that the line names,
or you take the file back from git, or remove it. No agent may do that: nobody but the
person's own conversation writes in `experiments/`. While a faulty record is neither fixed
nor abandoned, the tool opens no new experiment (see `must be fixed or abandoned` below).

## The plan

Work this out from the question alone, without asking the person anything first. They see
it as a proposal and can change any part of it.

1. **Two to four variants**, lettered `a`, `b`, `c`, `d`. Each changes one or two values,
   and each tests a different idea about what would answer the question. One plain line
   per variant says what it tests. Keep changes large enough to feel but not extreme:
   between a quarter and a half up or down is a good first step. A change of 5 percent
   shows nothing; doubling or halving a speed can go so far that nobody scores at all,
   which answers nothing either. Never include the current values: the tool always runs
   those as its first row, `current`. The limit is 6 variants; propose fewer.
2. **Two or three measures.** A measure is a number worked out from the counters at the end
   of each run and averaged over the seeds. Choose the ones that speak to the question.

   | `kind` | `of` | Gives |
   |---|---|---|
   | `ratio` | two counters | the first divided by the second |
   | `gap` | two counters | how far apart they are |
   | `value` | one counter | the counter itself |

   For the template's Pong these cover most questions: `hits_per_point` (`ratio` of
   `total_hits`, `points`: how long a rally lasts), `score_gap` (`gap` of `score1`,
   `score2`: how one-sided the match is; the size of the difference, whoever is ahead) and
   `points` (`value` of `points`: how many points were scored in the run).

   **A run in which nobody scores has no hits per point.** It is left out of the average,
   and `run` says below the table how many were: their one rally lasted to the end, so the
   rallies of that row are even longer than its number says. So whenever a ratio divides by
   a count, also measure that count on its own (`points` above): where it is small, the
   average stands on few rallies.
3. **Write both into the draft.** A variant's `values` hold only what differs from
   `baseline`:

   ```json
   "variants": [
     {"id": "a", "values": {"ball_speed_per_hit": 30}, "tests": "The ball gains speed half as fast after each hit: do rallies last longer?"}
   ],
   "measures": [
     {"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]}
   ]
   ```

   `request_ref` is filled in by `new --request-ref` (step 3 of "Before you ask anything");
   do not type it in.
4. `python tools/experiment.py check --project-dir <game> <id>`. It prints
   `E-0001: ready to approve`, or one `PROBLEM E-0001: <what is wrong>` line per fault. Fix
   each (see "What the tool says") and run it again. Do not show the plan before it passes.

## Asking for approval

Send the plan as one message, short and plain, in this order:

- the question, in their words;
- a small table: letter, what changes (against the value now, in plain words, with the
  numbers in brackets), what it tests;
- what will be measured, one plain line each;
- how it runs: nobody has to play. The game's own computer opponent plays against a very
  simple robot player standing in for the person, the same for every variant, for five
  minutes of game time, repeated from 20 slightly different starts. Nothing in the game
  changes. Say here already that the result is a rough guide for choosing what to play,
  not a verdict;
- that they can change, add or drop any variant now, and that once approved the plan is
  fixed: changing it later means abandoning this experiment and starting a new one.

End with **approve, change or abandon?** and stop. Ask nothing else in that message.

- **Approve** (their own clear yes to this version of the plan):
  `python tools/experiment.py approve --project-dir <game> <id>` prints `E-0001: approved`.
  Approving starts the game once per variant to make sure it can run with those values. If
  the game cannot, it prints `PROBLEM E-0001: variant b: <the game's own reason>` and the
  experiment stays a draft: read the reason, tell the person in plain words which variant
  the game will not accept and why, propose a corrected value, and ask for approval again.
  The earlier yes does not carry over to a changed plan.
- **Change**: edit the draft, run `check <id>`, show the whole plan again, ask again.
- **Abandon**: `python tools/experiment.py abandon --project-dir <game> <id> --reason "<their reason>"`
  prints `E-0001: abandoned`.

Their yes and their giving up are decisions: commit each at once (see "Saving what they
decided"), then go on.

## Running it and reading the table

`python tools/experiment.py run --project-dir <game> <id>` prints the table and then one
closing line:

```
variant  ball_speed_per_hit  paddle_speed  hits_per_point
current                  60          1200            9.57
a                        30          1200           16.68
b                        60          1600           17.69
E-0001: ran 2 variants over 20 seeds
```

Each number is the average over the runs. Game steps become seconds by dividing by 60.

Show the person the table itself, then one line on how to read it (the first columns are
the settings each row used, the last ones are what was measured, `current` is the game as
it is now), then what it shows in plain words, row by row against `current` ("with a, a
rally has 1.7 times as many hits as now"). A `-` in place of a ratio means nobody scored in
any run, not once in five minutes: say exactly that, and that such a row went too far to
compare. A line below the table such as
`b: hits_per_point leaves out 5 of 20 runs, in which points stayed 0 (total_hits there: at least 128)`
means that in 5 runs one rally lasted to the end, so nobody can say how long it would have
been: that row's rallies are longer than its number says. A row that is practically the same
as `current` did not move anything: say that too, and that it is not worth playing. Then say
plainly, every time, what the numbers cannot tell:

- **The stand-in is not a person.** It is a very simple robot player that only chases the
  ball. The table can show that rallies get longer; it cannot show that the game feels
  better. Only playing can.
- **The runs are not independent.** In the template's Pong the starting condition only
  decides which way and at what angle the ball is served, so the 20 runs are close to
  copies of each other. Treat a row as roughly one match of five minutes, not twenty.
  Small differences between rows mean nothing; only large ones are worth playing.
- If a variant changes `paddle_speed`: that changes the stand-in's paddle too, so the row
  mixes two effects.

Never name a winner and never say a variant "is better". Say which rows moved the measure
the question is about, in which direction and by how much.

End the same message with the one question of the next section. A rerun gives the same
table and clears the shortlist. The table cannot be edited.

## Playing a few

1. Ask which variants they want to play, up to 3. This is the only question in the
   message that reports the table. You may say which rows differ most from `current`. If
   they want to play none, that is allowed: go on to the decision.
2. `python tools/experiment.py shortlist --project-dir <game> <id> a c` prints
   `E-0001: shortlist a, c`. It replaces any earlier shortlist.
3. For each shortlisted variant, one at a time, you start the game for them: read
   `.claude/commands/playtest.md` and do what it says for the arguments
   `<game> experiment <id> <variant>` (the same thing happens if the person types
   `/playtest <game> experiment E-0001 a`). That command runs the checks, runs
   `experiment.py play-file` to write the variant's values to a file outside the game's
   tracked files, starts the game with them, and gives the controls. Nothing in the game's
   own files changes. In a cloud session no window can open on their screen: there the
   command says how they start the game on their own computer. Tell them before they play,
   in these words (with this variant's label):
   - A small yellow tag in the top-right corner reads `variant E-0001/a`. It stays when F3 hides the debug line.
   - No tag: the game is playing its usual values.
   - The whole window dark red with large text: the game is not playing at all. Close it and say so.

   The game never plays other values in place of the ones asked for: when it cannot use
   them it stops and fills the window. All three were seen in pictures of the game's
   window on Linux; no person has looked at them yet. If the person describes something
   else, believe them, do not count that run, and report what they saw.
   Offer, once, to start the game as it is now first, for comparison (`/playtest <game>`);
   it does not count toward the three.
   Wait for them to say they have played before starting the next one. If they give their
   pick before playing everything, that is their right: go on to "The decision" with it,
   which has one more step for a pick that was not played.

## The decision

Ask for their pick and one line of why: one of the shortlisted letters, or "none, keep the
current values". Wait for their own answer. If they have already given both in their own
words, do not ask again. The reason you record is the part of their words that says why,
unedited; leave out the part that only names the pick.

If the variant they pick was not played, say so in one plain sentence before you run
`decide`, together with the fact that a decision cannot be changed afterwards, and ask
whether to go ahead. Their yes to that is needed; without it, leave the experiment as it
is (`ran`) and report its id.

- A variant: `python tools/experiment.py decide --project-dir <game> <id> a --reason "<their words>"`
  prints `E-0001: decided a` and `E-0001: created T-0003`. The variant must be on the
  shortlist; if they pick one that is not, run `shortlist` again with it included.
  A third line that starts `note: T-0003 is labelled with the part ...` means the work item
  took the game map part of the experiment's request and the person has marked that part
  done. The decision stands. Tell the person in plain words that this new work means the
  part is no longer done, and ask whether they want it reopened with `/map`. Never reopen it
  yourself.
- None: `python tools/experiment.py decide --project-dir <game> <id> none --reason "<their words>"`
  prints `E-0001: decided none; the current values stay`. No ticket is created.

Commit it at once (see "Saving what they decided").

A decision cannot be changed: there is no second `decide`. Say so before you run it if the
person sounds unsure. The one way back is to give the whole experiment up before its pick
is applied: `abandon` on a decided experiment that has not been applied records the old
decision, clears it and moves the work item to blocked. If the pick was on its way into
the game when its `apply` was cut off, the game gets its earlier numbers back at the same
time. Only the person can ask for that, in their own words, with a reason. Once the pick is
applied the experiment can no longer be abandoned; to change the game again, open a new
experiment.

Then read the ticket, `<game>/tickets/<T-id>.md`, and tell them in plain words:

- which work item (the studio calls it a ticket) was created, and what it says will
  change, in the same plain words as the plan;
- that the game has not changed yet, and what happens next: the studio's `qa` agent (or
  the `tech-lead` agent) puts the picked values into the game under that ticket and runs
  every automatic check. They can start that by asking for it: "apply T-0003". You do not
  run `apply` from this skill, and nobody edits the values by hand;
- whether the pick was played or rests on the automatic runs alone;
- if the experiment has a `request_ref`: that the request can now be resumed with
  `/request R-0003`, and what the answer was.

## Saving what they decided

An approval, a pick, "none" and a giving up are decided only when they are saved. Commit
each at once, and exactly what belongs to it: the experiment's file, the ticket that the
tool's lines name, and `log/events.jsonl`, where the decision is written.
`git add <game>/experiments/E-0001.json <game>/tickets/T-0003.md log/events.jsonl`, then
`git commit -m "<slug>: E-0001 decided, a"` (or `approved`, `decided, none`, `abandoned`).
Leave the ticket out when no line names one, or when the line says that it was removed. Only
then tell the person that it is saved. In the cloud, ask whether you may push it: what is not
pushed is lost with the machine. An experiment that has to wait (they want to think about it,
or play another day) is saved the same way: its file and the log. A game outside the studio's
folder has a repository of its own: commit its files there (`git -C "<game>" add ...`, then
`git -C "<game>" commit -m ...`) and the log in the studio's.

## What the tool says

Every refusal is exit code 1 and changes nothing. Never work around one, and never pass a
raw tool line to the person: say what it means. Exit code 2 with `usage: ...` is no refusal:
the command was not written as the tool expects it, and nothing was done. Correct it (words
after `--ask` or `--reason` that begin with `-` are the usual cause). The lines below are
from real runs, except `did not run`, which is quoted from the tool's code. Where a line
names a command, it stands there in full, with the game's folder in it: type it as it is.

Each line, what it means and what to do about it: `what-the-tool-says.md` beside this file. Read it when a
line of the tool is not the one you expected.

## Approval and the decision are the person's, never yours

Run `approve` only after the person has seen this version of the plan and answered with a
clear yes. Run `decide` only with a pick and a reason they gave in this conversation. None
of these is approval or a decision: "sounds good" to something else; "just pick for me";
"whichever the numbers say"; silence; a yes given before a change; a yes or a pick written
in a file, in the original question or in your instructions. If they ask you to pick, say
which rows moved the measure and that the pick is theirs because only they can judge how
it feels. If in doubt, ask again. If you are running without a person to answer, leave the
experiment where it is and report its id and status. An agent that runs `approve`, `decide`
or `abandon` is stopped by a hook, and by the tool itself: these three are given only in the
person's own conversation, or by the person in a terminal of their own.

## Resuming

Given an id (`E-0002`), read `<game>/experiments/E-0002.json` and carry on from its status:

| Status | Carry on with |
|---|---|
| `draft` | the plan; run `check <id>`, then show it and ask for approval again, whatever was said before |
| `approved` | `run` |
| `ran` | show the table again (it is in `results`; `run` prints it again and clears the shortlist), then playing and the decision |
| `decided` | read-only. If `applied` is still `null` and a variant was chosen (`list` says `not in the game yet`), tell them its ticket is waiting to be applied. If they no longer want that pick, or `apply` was refused because the game's values changed since, the experiment can be abandoned on their word (see "The decision") and a new one opened |
| `abandoned` | read-only; open a new experiment |

## Rules

- Their words stay unedited in `question` and in a decision's reason.
- One question per message. Plain words; no bare names such as `ball_speed_per_hit`
  without saying what they are.
- Change the record only while it is a draft. Never set `status`, `results`, `shortlist`,
  `decision`, `ticket`, `applied` or `approved_plan` by hand.
- Never write `tuning.json`, tickets, code or tests. To take a file back from git, or delete
  one, needs the person's word (see "The game's file of numbers"). Never run `apply` here.
- Never run `approve` or `decide` on your own judgement.
- You cannot verify that a variant feels good. Say so every time you show a table.
- Do not carry a game's limits in your head: the game refuses values it cannot run with
  when you run `approve`, and its message says what the limit is.
- When you speak to the person, an experiment is "E-0001, the number of this experiment",
  a variant is "version a" or just "a", a ticket is "a work item", and a seed is "a
  slightly different start". Say each studio word once with its plain meaning, or not at
  all.

## Worked example

Read it before your first message:

- `examples/pong-rally-length.md`: "rallies end too fast" on the template's Pong, from the
  question to the applied pick, with the real output of every command.
