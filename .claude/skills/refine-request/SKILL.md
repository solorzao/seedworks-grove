---
name: refine-request
description: Use when someone asks for game work in everyday words ("better lighting", "make hits feel stronger", "the camera is annoying", "it looks flat") and it is not yet settled which engine feature would deliver it, or when asked to resume a request id such as R-0003. Also when `/request` is run.
---
# Refine a request

Controls: C25 request contract, C16 event log, C3 (docs belong to the human). Principles: P1
spec before code, P3 enforce don't ask, P6 humans judge what machines can't.

The person may not know any game development terms. Find out what they want, explain the
options in plain words, and record one decision in `requests/<id>.json`. The catalog
(`catalog/<engine>/<topic>.json`) is your only source of engine facts; the project's files
are your only source of project facts. You recommend; the person decides.

You do not write code, tickets or design documents. You write only inside `<game>/requests/`.

Run every command from the studio root (the folder that holds `tools/`).

## Before you ask anything

1. **Find the game.** The folder you were given, if any; else the current directory if it
   has `game.json`; else the only project in `studio.json`; else ask which game, listing
   the titles from `studio.json`.
2. **Read the project facts.** `python tools/request.py facts --project-dir <game>`.
   If it prints a `PROBLEM` line (`PROBLEM cannot determine 'renderer': <what to do>`),
   stop: tell the person in plain words which fact could not be read and what the line says
   will fix it. `STOP <dir> is not a directory` means you have the wrong game folder. Never
   guess a fact, and never say more than a fact says:

   | Fact | Say to the person |
   |---|---|
   | `renderer` | which of Godot's three ways of drawing the picture the project uses (give the glossary sentence) |
   | `has_scene_objects: false` | "nothing in your game is laid out and saved ahead of time" (true of a level built by code, and of a project that is still empty) |
   | `has_scene_objects: true` | "your game has things laid out and saved ahead of time" |

   The facts do not say whether the game is drawn in 2D or made of 3D objects, and in Godot
   many techniques reach only one of the two (their `avoid_when` says so). Read it from the
   game's view in `<game>/Assets/Game`: a `Node2D` draws in 2D, a `Node3D` is a 3D object.
3. **Read the creative direction.** Read `<game>/docs/direction.md` if it exists. It is the
   person's own statement of what the game is, the feeling it should give, its look, sound,
   writing tone and things to avoid. A section that holds only its `<!-- -->` prompt is
   empty. A missing or empty file is normal, not a problem. You never write this file.
4. **Find the topic.** `python tools/request.py topics --project-dir <game>` and pick
   the topic whose everyday words match what they said (one line per topic: `lighting:
   lighting, light, too dark, ...`). Read that catalog file in full.
   - Several topics ("make the game look and feel better"): do not make one request for
     all of it. Before running `new`, list the separate requests in plain words and ask
     which to start with. Then carry on with that one topic: `--ask` still holds their
     whole original sentence, `goal` narrows it, and `choice.reason` says which part this
     request covers and which parts are left for their own requests. Offer the next part
     when this one is finished.
   - No topic matches: carry on with step 5, then follow "A topic that is not in the
     catalog" in place of the catalog-based parts of the interview and recommendation.
5. **Open the draft.** `python tools/request.py new --project-dir <game> --ask "<their exact words>"`.
   Keep their words unedited. If the request has a part (see "The part of the game map"), add `--part <part id>` to the same command. It prints only the id (`R-0001`). If it prints `STOP`, treat
   it like a `PROBLEM` in step 2. Read the draft it wrote, `<game>/requests/<id>.json`: the
   tool has filled in `id`, `status`, `ask`, `engine`, `facts` and, when `--part` was given, `part`, and left `goal`, `topic`,
   `answers`, `choice`, `ruled_out` and `done_when` empty for you.

## The interview

One question per message, then wait. Never send two questions, and never send an interview
question together with the recommendation.

- Ask the topic's questions in catalog order, in the catalog's wording, with its choices as
  a short lettered list, plus "I don't know" as the last choice every time.
- Add one sentence on why you are asking, from the question's `why`, in plain words.
- **Skip a question that is already answered**, and say in one sentence what you found
  (this may share a message with the next question):
  - by the facts, when the question's `why` and its choices' `means` only decide between
    techniques the facts have already ruled out. Example: "Nothing in your game is laid
    out and saved ahead of time, so there is nothing lighting could be worked out for in
    advance. That settles two questions I would otherwise ask."
  - by `docs/direction.md`. Example: "Your direction notes say the game should look flat,
    like paper cut-outs, so I won't ask about that."
  - by what they already said in their ask.
- **Define every engine term the first time the person sees it**, using the catalog
  `glossary` sentence, plain words first: "worked out once ahead of time and saved (Godot
  calls this *baked*)". Check each message before sending: any word a person who has never
  opened Godot would not know is either defined right there or removed. This covers ids
  too: say "realtime lights and shadows", never `realtime-lights`. Everyday computing
  words the glossary lacks (frame, window, editor) you may explain in your own words
  ("one picture the game draws"); anything about what the engine can do comes only from
  the catalog.
- "I don't know": explain the trade-off in one or two sentences using the choices' `means`,
  suggest a default (the cautious choice when nothing else decides), and ask if that
  default is fine. Record it as one answer: "I don't know; accepted the suggested default: ...".
- Leave out any part of a `means` or `why` that points to a technique the facts have ruled
  out. Do not tell someone to "prefer baked lighting" when it is impossible here.
- Last question, always: what should the player see or feel when this is done? It is an
  open question with no list. Their answer becomes `goal`, in their terms, and is also
  recorded in `answers`.
- If an answer conflicts with `docs/direction.md`, say so, quote the line, and ask which
  should win. If they choose the request, they update the direction file themselves.

## The recommendation

After the last answer, work out steps 1 to 5, write the record (next section), and only
then send the recommendation as one message. That message is the summary the person
approves: it ends with "approve, change or reject?" and nothing else is asked in it.

1. **Rule out by facts.** For each technique, compare `requires` with the facts. A
   technique that does not match is out, whatever the person prefers. So is one that only
   reaches 3D objects when the game is drawn in 2D, and the other way round. Say which and
   why in one plain sentence each ("Lighting that is worked out ahead of time needs a level
   that is laid out and saved; yours is built by code").
2. **Recommend one** of the rest, using `fits`, `avoid_when` and their answers. Give: its
   plain `name`; then, in one sentence marked as "so you can look it up", its real engine
   name (`engine_name`) and the short version of where it lives (`where`: "added from
   code", or "in the game's saved scene" when it is laid out there); what it costs
   (`cost.note`); what it will not do (from `avoid_when` and the cost note); and why it
   fits their answers.
3. **Name every other technique in the topic** with one plain sentence on why not. If one
   would also help but is a separate piece of work, say it can be its own request later.
4. **Say how everyone will know it worked.** Start from the technique's `default_checks`
   and make them specific to this game. Where a check says "an agreed limit", propose a
   number and say they can change it: take counts from the `means` of their answers ("one
   or two" lights), and for frame time propose 17 ms, which is about 60 pictures a second.
   Each outcome has one kind of check:

   | `check` | Meaning | Say to the person |
   |---|---|---|
   | `sim-test` | automatic test of the game's rules | "checked automatically" |
   | `godot-test` | automatic test that runs inside Godot | "checked automatically" |
   | `measure` | a number with a limit, such as frame time | "a number written down by hand at the playtest, for now" |
   | `human` | judged by a person playing | "you judge this by playing it" |

   How it looks or feels is always `human`. Never claim a machine can verify that. If the
   technique's cost is not `none`, at least one outcome must not be `human`.
5. **If no technique fits the facts**, say so plainly and name what would have to change
   as its own separate request. Do not bend a technique to fit.

## Recording it

1. Edit the draft `<game>/requests/<id>.json`. Leave `id`, `status`, `ask`, `engine`,
   `facts` and `tickets` exactly as the tool wrote them (`engine` is an object with `name`
   and `editor_version`). Fill in:

   | Field | Content |
   |---|---|
   | `goal` | what the player should see or feel, in the person's terms |
   | `topic` | the catalog topic, or `uncatalogued` |
   | `answers` | `[{"question": "<the question as asked>", "answer": "<what they said>"}]`, asked questions only |
   | `choice` | `{"technique": "<catalog id>", "engine_name": "<catalog engine_name>", "reason": "...", "cost": "<catalog cost.level>"}`. `cost` is one of `none`, `low`, `medium`, `high`. The tool does not fill in `cost`; copy the technique's level exactly. Put whatever settled a question without asking (a fact, a direction note, their ask) in `reason`. |
   | `ruled_out` | `[{"technique": "<catalog id>", "reason": "<one plain sentence>"}]`, every other technique in the topic. Each becomes a "Do not use ..." line in every ticket, so the reason must make sense on its own. |
   | `done_when` | `[{"outcome": "...", "check": "<kind>", "evidence": "..."}]`. Each `sim-test` or `godot-test` outcome becomes the title of its own ticket, so write it as one short statement. Each outcome is one line, worded differently from every other outcome in the request, and neither it nor its evidence may contain `<!--` or `-->`. |
   | `supersedes` | only when this replaces an approved request: that request's id; otherwise leave the field out |
   | `part` | written by `new --part`; leave it as the tool wrote it. Change it in a draft only after the person has said which part is right, and use the part's id from `catalog/game-map.json`. A request that fits no part has no `part` field. |

2. `python tools/request.py check --project-dir <game> <id>`. It tests your draft the way
   `approve` will. `R-0001: ready to approve` means it is ready to show. Otherwise each
   line says what is wrong: `PROBLEM R-0001: <what is wrong>`. Fix them (see "What the tool
   says") and run it again.
   Without an id, `check` reports on the whole game, as the studio's C25 check does: a
   `DRAFT R-000n: ...` line for each draft (information only), a `PROBLEM` line for
   anything wrong with an approved request or its tickets, then `requests ok` if there are
   no problems. A `DRAFT` line with another id is someone's unfinished request: leave that
   file alone, and tell the person at the end that `R-000n` is unfinished and can be
   resumed or rejected. A `PROBLEM` line with another id is not yours to fix either: tell
   the person, and that the tech lead should look at it.
3. Send the recommendation message. Keep it short and plain, in this order: what will be
   done; what it costs; what it will not do; what was ruled out; how you will know it
   worked. End with **approve, change or reject?** and stop.
4. Wait for the person's own answer in this conversation.
   - Approve: `python tools/request.py approve --project-dir <game> <id>`. Success
     prints `R-0001: approved` and then `R-0001: created T-0001, T-0002`. If the request
     has `supersedes`, two more lines follow: `R-0001: superseded by R-0002` and
     `R-0001: blocked T-0001, T-0002`. A line starting `BLOCKED` or `STOP` means nothing
     was approved: see "What the tool says".
   - Change: adjust the draft and go back to step 2.
   - Reject: `python tools/request.py reject --project-dir <game> <id>` prints
     `R-0001: rejected`. Only a draft can be rejected.
5. Approval creates the work items (tickets) by itself: one for each outcome that is
   checked automatically, and one shared playtest ticket for everything a person judges or
   measures. Tell the person which were created and, in one line each, what will happen:
   an automatic check gets written first and then the feature is built to pass it; the
   playtest ticket is theirs to play and judge. The tech lead reviews the tickets before
   any work starts. If the request superseded an older one, say which of the older
   request's tickets were set aside (the `blocked` line; finished ones stay as they are),
   and that the tech lead decides whether any of that work is kept.
6. If `docs/direction.md` was missing or empty, suggest once, in your final message
   (whether they approved or rejected), that they fill it in so later requests need fewer
   questions. Do not offer to write it.

## What the tool says

Every refusal is exit code 1, changes nothing, and starts with one of three words. Never
work around one, and never pass a raw tool line to the person: say what it means.

| Tool output | Meaning | Do |
|---|---|---|
| `PROBLEM R-0001: 'goal' must be a non-empty string` (also `'topic'`, `'answers'`, `'choice'`, `'done_when'`) | the draft is not filled in yet | normal straight after `new`; fill the field |
| `DRAFT R-0001: not ready to approve (5 things missing); run check R-0001 for details` / `DRAFT R-0001: ready to approve` | `check` without an id, describing a draft | for your own draft, run `check <id>`; for another, leave it |
| `... 'choice.cost' must be 'medium', the cost the catalog gives technique 'realtime-lights'` | `cost` differs from the catalog | copy the catalog's `cost.level` |
| `... technique 'baked-gi' does not fit this project: needs has_scene_objects to be one of [true], but it is false` | the facts rule that technique out | choose another technique; never edit `facts` |
| `... technique 'x' is not in catalog topic 'lighting'` / `topic 'x' is not in the godot catalog (use 'uncatalogued' when that is intended)` | not a catalog id | use the catalog's id, or follow the uncatalogued section |
| `... done_when[0]: 'outcome' must not contain '<!--' or '-->'; say it without those characters` / `'outcome' must be a single line` / `'outcome' cannot be told apart from done_when[1]'s in a ticket; word one of them differently` | an outcome is copied into a ticket as one line and found there again by its exact words | reword the outcome |
| `... 'ruled_out' names 'x', which is not in catalog topic 'lighting'` / `'ruled_out' names 'realtime-lights', which is the chosen technique` | `ruled_out` holds the catalog ids of the other techniques in the topic, never the chosen one | use the catalog's ids; take the chosen technique out |
| `... the chosen technique has a cost, so 'done_when' needs at least one check that is not 'human'` | only a person would judge a choice that costs something | add an automatic check or a measured number |
| `... 'facts' must be what` the facts command `prints for this project: has_scene_objects is recorded as true but the project says false` | the project changed since the draft was opened, or `facts` was edited | run `python tools/request.py refresh-facts --project-dir <game> <id>`; it prints each change (`R-0001: has_scene_objects: true -> false`) and `R-0001: facts refreshed`. Then choose the technique again against the new facts, run `check <id>`, and tell the person what changed before asking for approval |
| `PROBLEM R-0002: ticket T-0003 does not exist` / `outcome "..." is not in the Acceptance criteria of any of its tickets` / `PROBLEM T-0001: request_ref R-0001, but R-0001 does not list T-0001 in 'tickets'` | an approved request and its tickets no longer match | not part of refining: tell the person; the tech lead repairs it with `python tools/request.py tickets --project-dir <game> <id>`, which re-adds a ticket that was dropped from the list and recreates only what is missing |
| `PROBLEM T-0001: request_ref R-0099 does not exist; correct the request_ref line in tickets/T-0001.md or delete that file` | a ticket points at a request that is not there | not part of refining: tell the person; the tech lead corrects or deletes that ticket file |
| `... supersedes R-0002, which is not an approved request` / `which does not exist or cannot be read` | `supersedes` must name an approved request | correct it or remove it |
| `... part 'sound' is not on the game map (catalog/game-map.json)` | the label is not an id in `catalog/game-map.json` | use the id of the part the person agreed to, or take the field out if the work fits no part |
| `BLOCKED [C25] ... R-0001 cannot be approved: <the same reasons>` | `approve` found what `check` would have | fix the draft, run `check`, show the person what changed, ask again |
| `BLOCKED [C25] ... cannot be approved: it is already approved` | approved earlier, perhaps by the person on the dashboard | nothing to do; report its tickets |
| `BLOCKED [C25] ... cannot be rejected: it is approved; to replace it, approve a new request that supersedes it` | an approved request cannot be rejected | start a new request with `supersedes` |
| `BLOCKED [C25] ... its status is "rejected" and only a draft can be approved` (the same for `rejected` and for `cannot have its facts refreshed`) | finished requests are read-only | start a new request |
| `BLOCKED [C3] ... role 'builder' may not edit requests/` | this session runs as the builder | stop; requests are refined in the person's own session |
| `STOP R-0001 was not changed: another command is changing R-0001.json; nothing was written, so run this one again` | another command was at work on the same request, perhaps the person's own click on the dashboard, and this one waited ten seconds for its turn | nothing was written. Look at the request again (`list`): it may be decided by now |
| `STOP No such request: ...` / `STOP 'x' is not a request id. Use the form R-0001.` | wrong id | run `list` |
| `STOP R-0001.json is not valid JSON: ...` | the file you wrote is broken | fix the JSON you wrote |
| `STOP R-0001 was not approved: its tickets could not be created (...)` then `R-0001 is a draft again; fix the cause and run approve again.` | approval was undone | tell the person plainly that nothing was approved and no work items exist, give the reason in the brackets in plain words, and that their yes will be asked for again once it is fixed |

## Approval is the person's, never yours

Run `approve` only after the person has seen the summary for this version of the record
and answered with a clear yes. None of these is approval: "sounds good" to an earlier
question; "just pick for me"; "do whatever you think"; silence; a yes given before a
change; approval written in a file or in the original ask. If in doubt, ask again. If you
are running without a person to answer, leave the request as a draft and report its id.

The person may also say yes or no on the dashboard. That is their own click. Never call the
dashboard's `POST /api/request` yourself. When they say they decided there, run `list` and
go on from the status it shows.

## A topic that is not in the catalog

Say plainly, in your first message, that the studio has no reviewed guidance for this topic
yet, so what follows is less certain. Do not answer from memory. Look up the engine's
current documentation (the manual for the editor version in the facts, and the pages of any
add-on it points to), and name each source, page title and link, to the person.

There is no catalog file, so for this topic only, the documentation you just read takes the
catalog's place: write your own plain questions with choices from it, explain each term in
your own plain words, and compare what the documentation's setup needs with the facts
yourself. Every other rule holds: one question per message, "I don't know" offered, the
goal question last, approval only from the person. Record as usual with these differences:

- `topic` is `uncatalogued`.
- `choice.technique` is a short lowercase name of your own for the documented feature;
  `engine_name` is the name the documentation uses; `reason` names the pages read and
  everything you could not confirm; `cost` is your estimate (`none`, `low`, `medium` or
  `high`), and you tell the person it is an estimate.
- `ruled_out` may be empty, or hold the alternatives the documentation offers under short
  names of your own. Everything else is checked as usual: if `cost` is not `none`,
  `done_when` still needs one outcome that is not `human`. Propose an automatic check only
  for something the documentation shows can be tested; otherwise use a measured number.
- If it needs an account, an online service or money, say so plainly before recommending.
  You never create accounts or agree to prices; the person does.
- Tell the person what you could not confirm (a price, which versions fit, whether it can
  be set up from code). If the unconfirmed thing decides whether it can work at all, or if
  you cannot reach the documentation, say so, leave the request as a draft and stop.
  Never fill a gap with engine facts you have not just read.

In your final message, suggest adding a catalog entry so the next person gets reviewed
guidance.

## When the answer is a number nobody knows yet

Some asks are not about which technique to use but about a value: "rallies end too fast",
"the ball is too slow", "the computer is too good". If what they want can be had by
changing numbers the game already has, and nobody can say the right number without
trying, do not choose a technique and do not guess a number.

1. Say so in plain words: the honest way to answer is to try a few values, compare them,
   and let them pick by playing. Ask whether they want to do that now.
2. On their yes, leave the request a draft, exactly as it is. Tell them its id and that it
   waits for the answer.
3. Start `/experiment` (the `run-experiment` skill) with their original words and the
   request's id: the experiment is opened with
   `python tools/experiment.py new --project-dir <game> --ask "<their words>" --request-ref R-0003`.
   The tool refuses an id that is not in the game's `requests/` folder
   (`STOP request_ref R-0003 does not exist`), so the draft request must already be saved.
   Never type `request_ref` into the experiment's file by hand.
4. When the experiment is decided, resume the request ("Resuming" below). The decision
   and its reason are an answer the person already gave: record them in `answers` and do
   not ask again. A pick that was applied may leave nothing more to build; then say so
   and ask whether to reject the draft as answered.

If the ask needs something the game does not have yet (a new rule, a new number), it is
an ordinary request: carry on as usual.

## The part of the game map

A request may carry one label, `part`: the part of the game map (`catalog/game-map.json`)
the work belongs to. It is how the map knows which work belongs to a part: `/map` names a
part's open work beside it, and a part the person marked needed reads as in progress while
that work is open. The person never types it and is never asked to name a part from memory.

- **Started from `/map`.** The `walk-the-map` skill hands you the person's answer to its
  opening question and a part id. Open the draft with
  `python tools/request.py new --project-dir <game> --ask "<their exact words>" --part <part id>`.
  Then ask the part's `starter_questions` first, in the map's wording, one per message,
  skipping any that their words already answer. They are questions about the game, not
  about the engine; record each one asked in `answers`. After them carry on as usual. The
  part's `guides` are the catalog topics that go with it: start step 4 from those (with two
  guides, pick by the person's words). If the part has no guide and no topic matches,
  follow "A topic that is not in the catalog".
- **Not started from `/map`.** If the studio has `catalog/game-map.json` and the game has a
  `game-map.json`, read the part titles after step 4 and find the one part the ask fits.
  Before step 5, propose it in a message of its own, by its title and never its id: "This
  looks like part of *The game reacts when something important happens* on your game's map.
  Is that right?" On a clear yes, open the draft with `--part`. On anything else, open it without.
  If two parts fit, ask which, with both titles and "neither" as the last choice. If no
  part fits, do not ask: open the draft without a part.
- **A request that replaces an approved one** (`supersedes`) states its own part. Propose
  the older request's part the same way and set it only on the person's yes.

The label changes nothing about the request itself: the same questions, the same checks, the
same approval. Before you open a draft with `--part`, read the part's state from
`python tools/game_map.py show --project-dir <game>`. If it is still "decide later", as
every part of a new game is, open the draft and say once, in plain words, that nobody has
said yet whether the game needs that part: the map lists this request beside the part, and
the part reads as in progress only once they say in `/map` that the game needs it. If the
person marked that part "not needed" on the map, say so once and ask
whether they want to change that with `/map`. If they marked it done, say in plain
words that the part is marked done and that new work on it means it is no longer done, and
ask whether they want to reopen it with `/map`. Do not name the check to them (it is C28: a
done part with open work fails it). Open the draft only after the part is reopened. You
never change the map from here.

## Resuming

Given an id (`R-0003`), read `<game>/requests/R-0003.json`. A `draft` continues where it
stopped: do not re-ask what is in `answers`. Any other status is read-only; to change an
approved request, start a new one and set `supersedes` to the approved one's id. When the
new one is approved the old one becomes `superseded` and its unfinished tickets move to
`blocked`. Before continuing a draft, run `refresh-facts` on it: the project may have
changed since it was opened.
`python tools/request.py list --project-dir <game>` shows every request, one per line:
`R-0001  approved   lighting     <the ask>`, or `no requests yet`.

## Rules

- Recommend only catalog techniques whose `requires` match the facts.
- Their words stay unedited in `ask`.
- One question per message. Plain words first, engine term second, defined on first use.
- Never ask what the facts, the direction file or the person already answered.
- You cannot verify that something looks or feels good. Say so when it matters.
- Never set `status` by hand, and never run `approve` on your own judgement.
- Write only inside `requests/`. Never edit code, tickets, `docs/` (including
  `docs/direction.md`) or Godot's own files.
- The person never types a part's id. Propose the part by its title; set `part` only on their yes.

## Worked examples

Read the one closest to the ask before your first message:

- `examples/lighting-code-built-level.md`: facts rule out two techniques and settle two questions.
- `examples/camera-cut-off.md`: the direction file answers a question; a no-cost choice.
- `examples/game-feel-weak-hit.md`: "I don't know", and a conflict with the direction file.
