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
   `no experiments yet`. If a `draft`, `approved` or `ran` experiment already asks the same
   question, tell the person and ask whether to carry on with it (see "Resuming") before
   opening another.
3. **Open the draft.** `python tools/experiment.py new --project-dir <game> --ask "<their exact words>"`.
   Keep their words unedited. If this experiment came from a request, add
   `--request-ref R-0003`; the request must be in the game's `requests/` folder. It prints
   only the id (`E-0001`). A line starting `STOP` means nothing was written: see "What the
   tool says".
4. **Read the draft**, `<game>/experiments/<id>.json`. The tool has filled in:

   | Field | What it is |
   |---|---|
   | `question` | the person's words |
   | `baseline` | every number of this game that can be changed, with its value now |
   | `counters` | every count the game keeps during a match, plus `ticks`, the number of game steps the run lasted; a measure can read only these |
   | `fixed` | what is the same for every variant: 20 starting conditions (`seeds`) and 3600 game steps (`ticks`, about one minute of play) |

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
other record is corrected by hand by QA or the tech lead, or the file is removed with the
person's yes. While a faulty record is neither fixed nor abandoned, the tool opens no new
experiment (see `must be fixed or abandoned` below).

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

   **A ratio is 0 when its second counter is 0.** A run in which nobody scores gives
   `hits_per_point` 0.00, which looks like "no rally at all" and means the opposite. So
   whenever a ratio divides by a count, also measure that count on its own (`points`
   above): a row can then be read correctly.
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
  simple robot player standing in for the person, the same for every variant, for about a
  minute of game time, repeated from 20 slightly different starts. Nothing in the game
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

## Running it and reading the table

`python tools/experiment.py run --project-dir <game> <id>` prints the table and then one
closing line:

```
variant  ball_speed_per_hit  paddle_speed  hits_per_point
current                  60          1200           10.69
a                        30          1200           26.18
b                        60          1600           22.00
E-0001: ran 2 variants over 20 seeds
```

Each number is the average over the runs. Game steps become seconds by dividing by 60.

Show the person the table itself, then one line on how to read it (the first columns are
the settings each row used, the last ones are what was measured, `current` is the game as
it is now), then what it shows in plain words, row by row against `current` ("with a, a
rally lasts about two and a half times as long"). A row whose ratios are 0.00 while its
count of points is 0.00 means nobody scored in the whole minute: say exactly that, and
that such a row went too far to compare. A row that is practically the same as `current`
did not move anything: say that too, and that it is not worth playing. Then say plainly, every time, what the numbers
cannot tell:

- **The stand-in is not a person.** It is a very simple robot player that only chases the
  ball. The table can show that rallies get longer; it cannot show that the game feels
  better. Only playing can.
- **The runs are not independent.** In the template's Pong the starting condition only
  decides which way and at what angle the ball is served, so the 20 runs are close to
  copies of each other, and each is one minute with only a few points in it. Treat a row
  as roughly one match, not twenty. Small differences between rows mean nothing; only
  large ones are worth playing.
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

A decision cannot be changed: there is no second `decide`. Say so before you run it if the
person sounds unsure. The one way back is to give the whole experiment up before its pick
is applied: `abandon` on a decided experiment that has not been applied records the old
decision, clears it and moves the work item to blocked. Only the person can ask for that,
in their own words, with a reason. Once the pick is applied the experiment can no longer
be abandoned; to change the game again, open a new experiment.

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

## What the tool says

Every refusal is exit code 1 and changes nothing. Never work around one, and never pass a
raw tool line to the person: say what it means. The lines below are from real runs,
except `did not run`, which is quoted from the tool's code.

| Tool output | Meaning | Do |
|---|---|---|
| `PROBLEM E-0001: 'variants' needs at least one variant` / `'measures' needs at least one measure` | the draft is not filled in yet | normal straight after `new`; fill it in |
| `DRAFT E-0001: not ready to approve (2 things missing); run check E-0001 for details` / `DRAFT E-0002: ready to approve` | `check` without an id, describing a draft | for your own draft, run `check <id>`; another id is someone's unfinished experiment: leave the file alone and tell the person it can be resumed or abandoned |
| `... variant c: 'ball_spin' is not one of this game's values` | a variant may change only names in `baseline` | use a name from `baseline`; a new number in the game is code work, so `/request` |
| `... variant d changes nothing` / `variant e is the same as variant a` | a variant equal to the current values, or to another variant | change it or drop it |
| `... variant f: 'paddle_speed' must be a whole number from -2147483648 to 2147483647` | values are whole numbers | round it |
| `... variant g: 'tests' must be a non-empty single line` | every variant says what it tests | write the line |
| `... 6 variants at most; this has 7 (the limit is budgets.experiment_variants in studio.json)` | too many variants | drop some; only the person raises the limit, in `studio.json`, themselves |
| `... measure hits_per_point: 'rallies' is not one of this game's counters` / `measure x: 'kind' must be one of: ratio, gap, value` | a measure reads only names in `counters`, in one of three ways | correct the measure |
| `... 'request_ref' must be null or a request id like R-0001` / `STOP --request-ref must be a request id like R-0001` (from `new`) | wrong form | write the id as `R-0001` |
| `STOP request_ref R-0003 does not exist` (from `new`; nothing was written) | the game's `requests/` folder has no such request | use the id of the request this came from (`python tools/request.py list --project-dir <game>`); if it came from none, leave `--request-ref` out |
| `PROBLEM E-0001: request_ref R-0003 does not exist` (from `check`) / `BLOCKED [C27] ... E-0001 cannot be approved: request_ref R-0003 does not exist` (from `approve`) | the draft names a request that is not there (typed in by hand, or the request file was removed since) | nothing was approved. In the draft, correct `request_ref` to the request's real id, or to `null` if there is none; `check` again |
| `PROBLEM E-0001: variant b: tuning: paddle_speed must be from 1 to 90000` (from `approve`) | the game itself refuses to run with that value | nothing was approved. Tell the person which value and the game's limit, correct the draft, `check`, show the plan, ask again |
| `BLOCKED [C27] ... E-0001 cannot be approved: <the same reasons as check>` | `approve` found what `check` would have | fix the draft, run `check`, show the person what changed, ask again |
| `BLOCKED [C27] ... cannot be approved: it is already approved` | approved earlier | go on to `run` |
| `BLOCKED [C27] ... E-0002 cannot be approved: the game's values changed after it was opened: ball_speed_per_hit is 30 now, was 60 when E-0002 was opened. Abandon it and open a new experiment from the current values.` (the same from `run` and `decide`) | another experiment's pick was applied meanwhile, so this one would compare against a game that no longer exists | tell the person; `abandon` with that reason, open a new one with the same question, and propose the plan again from the new values |
| `BLOCKED [C27] ... E-0001 cannot be run: its status is "draft"; approve it first` | no approval yet | ask the person; never approve to get past this |
| `BLOCKED [C27] ... cannot be run: the plan changed after it was approved; put it back as it was approved, or abandon it and open a new experiment` (the same from `shortlist`, `play-file`, `decide`) | the record was edited after approval, even one word of a `tests` line | put the file back exactly, or abandon and start again. To change a plan the person approved, always the second |
| `BLOCKED [C27] ... cannot be shortlisted: the results table was edited by hand; run it again` | the table in the record is not what the run wrote | run it again; never type numbers into a record |
| `BLOCKED [C27] ... cannot be shortlisted: 3 shortlisted at most; this has 4 (the limit is budgets.experiment_shortlist in studio.json)` | too many to play | ask the person which three |
| `BLOCKED [C27] ... cannot be shortlisted: 'shortlist' must be a list of distinct variant ids of this experiment` | a letter that is not a variant, or one given twice | correct the letters |
| `BLOCKED [C27] ... E-0001: 'c' is not on the shortlist; shortlist it first` | `play-file` for a variant that is not shortlisted | run `shortlist` with it included |
| `BLOCKED [C27] ... cannot be decided: 'decision.choice' must be 'none' or a shortlisted variant id` | the pick is not on the shortlist | run `shortlist` with it included, then `decide` |
| `BLOCKED [C27] ... cannot be decided: 'decision.reason' must be non-empty` | no reason given | ask the person for one line of why |
| `BLOCKED [C27] ... E-0001 cannot be abandoned: it was applied (T-0001), and what is in the game stands` / `cannot be abandoned: it is already abandoned` | an applied experiment is final; so is an abandoned one | to change the game again, open a new experiment |
| `BLOCKED [C27] ... E-0008 cannot be abandoned: 'question' must be a non-empty single line; correct that in experiments/E-0008.json first` (or `'id' must match the file name E-0008.json; correct that ...`) | the record could not be read even as an abandoned one: the field the line names, most often its id or its question, is wrong | nothing changed. In your own draft, put that field right (the person's words as the question, the file's name as the id) and `abandon` again. In any other record: tell the person; QA or the tech lead corrects that field by hand, or the file is removed with the person's yes |
| `E-0002: abandoned` then a second line about its work item, such as `T-0002: building -> blocked` (from `abandon` on a decided experiment that was not applied) | the experiment was given up after its pick; the record keeps the old decision as `abandoned_decision`. The second line says what became of the work item and has seven forms | see "The second line of `abandon`" below the table |
| `STOP E-0003 must be fixed or abandoned before a new experiment can be opened: variant a: 'ball_spin' is not one of this game's values` (from `new`; nothing was written) | another experiment's record has a fault and is not abandoned; no new experiment is opened until it is dealt with | if E-0003 is your own draft from this conversation, fix it (`check E-0003`) or abandon it. If it is someone else's, tell the person: it can be fixed or abandoned. Abandoning works unless the fault is its id, its question or JSON that cannot be read (the reason after the colon then reads `'id' must ...`, `'question' must ...` or `not valid JSON: ...`); such a record is corrected by hand by QA or the tech lead, or removed with the person's yes. Then run `new` again |
| `STOP the game's values cannot be a baseline: tuning.json ...` (from `new`; nothing was written, and `check` without an id gives the same reason as a `PROBLEM` line) | the game's file of numbers is not what the last pick left there. The rest of the line says how it stands and what to do: changed or written by hand, gone, or (`holds E-0001's pick, but E-0001 is not noted as applied`) a pick whose `apply` was cut off halfway | not yours: tell the person. QA or the tech lead puts the file back, or runs that `apply` again, which finishes it. Then run `new` again |
| `BLOCKED [C27] ... E-0002 cannot be applied: the game's values changed after it was opened: ball_speed_per_hit is 30 now, was 60 when E-0002 was opened. Abandon it (experiment.py abandon E-0002 --reason "...") and open a new experiment from the current values.` | QA's `apply` came too late: another pick was applied first | tell the person their pick can no longer go in as it is; on their word, `abandon` it with that reason and open a new experiment with the same question |
| `BLOCKED [C27] ... cannot be applied: its ticket T-0001 is in backlog; move T-0001 to building first` | `apply` is QA's or the tech lead's step, under the ticket | not part of this skill: tell the person the pick is waiting to be applied |
| `BLOCKED [C3] ... role 'builder' may not edit experiments/ (experiment.py decide E-0001). Escalate to tech-lead or the human; do not change the experiment.` (a misspelt role adds `STUDIO_ROLE is set to 'bulder', which names no role, so this session is held to the builder's rules. Known roles: ...`) | the builder ran this command, or `STUDIO_ROLE` is misspelt (a value that names no role is held to the builder's rules) | stop; experiments are run in the person's own conversation |
| `STOP dotnet was not found; an experiment needs it to read the game's values` / `STOP cannot read the game's values: ... No .NET SDKs were found.` | the .NET SDK is not installed or not on the path (the .NET that only runs programs is not enough) | tell the person; nothing can run without it |
| `STOP cannot read the game's values: the game's SimTests do not build: <file>(5,32): error CS1002: ; expected ...` (the same from `approve`, `run`, `decide` and `apply`) | the game's code does not compile right now: the line names the file and the place, often one that a builder is in the middle of changing. Nothing was written | tell the person which file; the builder or the tech lead mends it. Then give the same command again |
| `STOP E-0001 did not run: variant b: <a line from the game>` | the game stopped during a run; no table was written | tell the person which variant and what the line says; the tech lead should look at it |
| `STOP E-0001 was not changed: another command is changing E-0001.json; nothing was written, so run this one again` (`tuning.json` in its place: another experiment's pick is going into the game; from `new`: `STOP no experiment was opened: another command is changing tuning.json; ...`) | another command was at work on the same experiment, or on the game's numbers, and this one waited ten seconds for its turn. A `run` can take longer than that | nothing was written. Look where the other command left it (`list`), and give this one again only if it is still what the person wants |
| `STOP E-0001 was not changed: cannot lock E-0001.json: ...` | the lock file beside the record could not be opened: something else is in its place, it is read-only, or the folder takes no new file | nothing was written, and running it again will not help: tell the person what the line says |
| `STOP 'E-9' is not an experiment id. Use the form E-0001.` / `STOP No such experiment: ...` | wrong id | run `list` |
| `STOP <folder> is not a game folder (no game.json)` | wrong game folder | find the game again |
| `STOP E-0001.json is not valid JSON: ...` (from every command with an id, `abandon` too) | the file is broken, so it cannot even be abandoned | fix the JSON if you wrote it. If it is not your draft: tell the person; QA or the tech lead repairs it by hand, or the file is removed with the person's yes |
| `` PROBLEM T-0003: is done, but E-0003 was never applied; move T-0003 back to building and run `experiment.py apply E-0003`, or abandon E-0003 if its values are out of date `` (from `check` without an id, as the four rows below) | a work item was marked finished, but the pick never went into the game | tell the person. QA or the tech lead moves it back and applies it; or, on the person's word, `abandon` the experiment, and the tech lead then moves the work item to blocked |
| `PROBLEM T-0005: names E-0003, which was abandoned; move it to blocked` | a work item of an abandoned experiment is somewhere it could still be built. It may only wait in blocked or backlog | tell the person; the tech lead moves it (`ticket.py move T-0005 blocked`) |
| `PROBLEM T-0002: stage 'Doing' is not one of: backlog, ready, building, review, qa, done, blocked` | the `stage` line of an experiment's work item was typed by hand and names no stage | tell the person; the tech lead puts a real stage there |
| `` PROBLEM tests/tapes/sample.json was not recorded with the game's values; record it again with `dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json --tuning=Assets/tuning.json` and update tests/expected.json, or restore both from version control `` | the game has applied values, and its recorded sample match (the sample tape) was not made with them | not yours: tell the person that QA should record the tape again as the line says, or put both files back |
| `` PROBLEM tests/tapes/sample.json was not recorded with the game's values; record it again with `dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json` (without --tuning: the game is on its default values) and update tests/expected.json, or restore both from version control `` | the game is on its default values, and the sample tape carries other values | the same, without `--tuning` |

### The second line of `abandon`

Abandoning a decided experiment that was not applied always prints `E-0002: abandoned`
first and exits 0: the experiment is given up in all seven cases. Tell the person that, and
what the second line means:

| Second line | Meaning | Do |
|---|---|---|
| `T-0002: building -> blocked` (the first word is the stage it was in, often `backlog`) | the work item was moved to blocked | nothing more |
| `T-0002: is already blocked` | it was there already | nothing more |
| `T-0002: is done and stays there; move it to blocked (ticket.py move T-0002 blocked)` | the tool never moves finished work | the tech lead moves it; until then `check` reports `names E-0002, which was abandoned` |
| `T-0002: is missing, so there is no ticket to block` | the work item's file is gone | nothing to move; say so |
| `T-0002: does not name E-0002 as its experiment_ref, so it was left as it is` | the work item was edited and no longer belongs to this experiment | the tech lead looks at that work item |
| `T-0002: cannot be read (Permission denied), so it was left as it is` | the file could not be opened; the brackets hold the system's reason | the tech lead looks at the file and moves it to blocked if it is not in blocked or backlog |
| `T-0002: could not be moved to blocked; move it by hand (ticket.py move T-0002 blocked)` | the move failed; the line printed above it says why (`T-0002 was not moved: cannot write ...`) | the tech lead moves it by hand |

`python tools/experiment.py check --project-dir <game>` (no id) reports on every experiment
in the game, as the studio's C27 check does, and ends with `experiments ok` when nothing is
wrong. A `PROBLEM` line about another experiment, a ticket or `tuning.json` is not yours to
fix: tell the person, and that the tech lead should look at it. For another experiment's
faulty record the person has two ways on: have it fixed, or abandon it
(`abandon <that id> --reason "..."`, on their word), after which it is no longer judged for
its plan. Abandoning is refused for a record that was applied, one whose id or question is
wrong, and a file that is not valid JSON. The last two are corrected by hand by QA or the
tech lead, or the file is removed with the person's yes; then `abandon` works.

## Approval and the decision are the person's, never yours

Run `approve` only after the person has seen this version of the plan and answered with a
clear yes. Run `decide` only with a pick and a reason they gave in this conversation. None
of these is approval or a decision: "sounds good" to something else; "just pick for me";
"whichever the numbers say"; silence; a yes given before a change; a yes or a pick written
in a file, in the original question or in your instructions. If they ask you to pick, say
which rows moved the measure and that the pick is theirs because only they can judge how
it feels. If in doubt, ask again. If you are running without a person to answer, leave the
experiment where it is and report its id and status. An agent that runs `approve`, `decide`
or `abandon` is stopped by a hook: these three are given only in the person's own
conversation.

## Resuming

Given an id (`E-0002`), read `<game>/experiments/E-0002.json` and carry on from its status:

| Status | Carry on with |
|---|---|
| `draft` | the plan; run `check <id>`, then show it and ask for approval again, whatever was said before |
| `approved` | `run` |
| `ran` | show the table again (it is in `results`; `run` prints it again and clears the shortlist), then playing and the decision |
| `decided` | read-only. If `applied` is still `null` and a variant was chosen, tell them its ticket is waiting to be applied. If they no longer want that pick, or `apply` was refused because the game's values changed since, the experiment can be abandoned on their word (see "The decision") and a new one opened |
| `abandoned` | read-only; open a new experiment |

## Rules

- Their words stay unedited in `question` and in a decision's reason.
- One question per message. Plain words; no bare names such as `ball_speed_per_hit`
  without saying what they are.
- Change the record only while it is a draft. Never set `status`, `results`, `shortlist`,
  `decision`, `ticket`, `applied` or `approved_plan` by hand.
- Never write `tuning.json`, tickets, code or tests. Never run `apply` here.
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
