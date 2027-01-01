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
   If it prints a line `PROBLEM cannot determine 'renderer': <what to do>`, stop: tell the
   person in plain words which fact could not be read and what the line says will fix it. Any
   other `PROBLEM` line (`PROBLEM game.json says title ...`) stops no request: tell them in one
   sentence what will fix it, and carry on. `STOP` means the wrong game folder, and the line
   names the right ones. Never guess a fact, and never say more than a fact says:

   | Fact | Say to the person |
   |---|---|
   | `renderer` | which of Godot's three ways of drawing the picture the project uses (give the glossary sentence) |
   | `has_scene_objects: false` | "nothing in your game is laid out and saved ahead of time" (true of a level built by code, and of a project that is still empty) |
   | `has_scene_objects: true` | "your game has things laid out and saved ahead of time" |

   The facts do not say whether the game is drawn in 2D or made of 3D objects, and in Godot
   many techniques reach only one of the two. Their `avoid_when` says so; `baked-gi` and
   `light-probes` reach only 3D objects as well. Read it from the game's view in
   `<game>/Assets/Game`: a `Node2D` draws in 2D, a `Node3D` is a 3D object.
3. **Read the creative direction.** Read `<game>/docs/direction.md` if it exists. It is the
   person's own statement of what the game is, the feeling it should give, its look, sound,
   writing tone and things to avoid. A section that holds only its `<!-- -->` prompt is
   empty. A missing or empty file is normal, not a problem.
4. **Find the topic.** `python tools/request.py topics --project-dir <game>` and pick
   the topic whose everyday words match what they said (one line per topic: `lighting:
   lighting, light, too dark, ...`). Read that catalog file in full.
   - Something that every new game has, such as a pause or a gamepad, and `python tools/older.py
     lacks --project-dir <game>` names it: `python tools/older.py ask --project-dir <game> --again`
     writes the whole request. Say that the page asks them, and you are done.
   - Several topics ("make the game look and feel better"): before running `new`, list the
     separate requests in plain words and ask which to start with. Carry on with that one:
     `--ask` still holds their whole original sentence, `goal` narrows it, and
     `choice.reason` says what is left for requests of its own. Offer the next one when this
     one is finished.
   - No topic matches: carry on with step 5, then follow "A topic that is not in the catalog".
5. **Open the draft.** `python tools/request.py new --project-dir <game> --ask ' <their exact words>'`.
   Keep their words unedited; `CLAUDE.md` says why they stand in single quotes. If the request
   has a part (see "The part of the game map"), add `--part <part id>` to the same command.
   It prints only the id (`R-0001`); a `STOP` is treated like a `PROBLEM` in step 2.

## The interview

In a run (`/run-studio`) what is open goes onto one card on the page, the three questions that
change the most: see "Instead of asking" there. For the others take what you would suggest, and
say so in the recommendation. A yes that they have clicked already (`decides`) is not asked for
again: only what its card did not say goes into `needs_yes`. The item `request` ends where the
draft is ready, for the page shows the recommendation out of the record and takes the yes.

One question per message, then wait. Never send two questions, and never send an interview
question together with the recommendation.

- Ask the topic's questions in catalog order, in the catalog's wording, with its choices as
  a short lettered list, plus "I don't know" as the last choice every time.
- Add one sentence on why you are asking, from the question's `why`, in plain words.
- **Skip a question that is already answered** by their ask, by `docs/direction.md`, or by
  the facts (when its choices only decide between techniques the facts have already ruled
  out). Say in one sentence what you found, which may share a message with the next question:
  "Your direction notes say the game should look flat, like paper cut-outs, so I won't ask
  about that."
- **Define every engine term the first time the person sees it**, using the catalog
  `glossary` sentence, plain words first: "worked out once ahead of time and saved (Godot
  calls this *baked*)". Check each message before sending: any word a person who has never
  opened Godot would not know is either defined right there or removed. This covers ids
  too: say "realtime lights and shadows", never `realtime-lights`. Everyday words the
  glossary lacks (frame, window) you may explain yourself; what the engine can do comes only
  from the catalog.
- "I don't know": explain the trade-off in one or two sentences using the choices' `means`,
  suggest a default (the cautious choice when nothing else decides), and ask if that
  default is fine. Record it as one answer: "I don't know; accepted the suggested default: ...".
- Leave out any part of a `means` or `why` that points to a technique the facts have ruled
  out.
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
   why in one plain sentence each.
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

   How it looks or feels is always `human`. Never claim a machine can verify that. But at
   least one outcome must be a `sim-test` or a `godot-test`, whatever the technique costs: a
   test sees that the change is there, the person says whether it is right. Only what a test
   can see becomes work for a builder. The rest is the person's own to play.
5. **If no technique fits the facts**, say so plainly and name what would have to change
   as its own separate request.

## Recording it

1. Edit the draft `<game>/requests/<id>.json`. Leave `id`, `status`, `ask`, `engine`,
   `facts`, `tickets` and `waits_for` exactly as the tool wrote them. Fill in:

   | Field | Content |
   |---|---|
   | `goal` | what the player should see or feel, in the person's terms |
   | `topic` | the catalog topic, or `uncatalogued` |
   | `answers` | `[{"question": "<the question as asked>", "answer": "<what they said>"}]`, asked questions only |
   | `choice` | `{"technique": "<catalog id>", "engine_name": "<catalog engine_name>", "reason": "...", "cost": "<catalog cost.level>"}`. Copy the technique's level exactly. Put whatever settled a question without asking (a fact, a direction note, their ask) in `reason`. It begins with what the person will see and what it brings with it, in plain words. Then it names each rule of `docs/spec.md` that it changes or adds, by what the rule says: the yes to the request is then the yes to that as well, and nobody asks them twice. Sources and what you could not confirm come last. |
   | `ruled_out` | `[{"technique": "<catalog id>", "reason": "<one plain sentence>"}]`, every other technique in the topic. Each becomes a "Do not use ..." line in every ticket, so the reason must make sense on its own. |
   | `done_when` | `[{"outcome": "...", "check": "<kind>", "evidence": "..."}]`. The `sim-test` and `godot-test` outcomes are built together as one ticket, up to three of them; more are shared out over two or more. Its title is the `goal`, or the outcome when there is only one, so write both as one short statement of what the person gets. Each outcome is one line, worded differently from the others, and gets a test of its own. |
   | `needs_yes` | one plain sentence, for the card, on what of it costs money, takes something away that is there, changes what the game is, or stores or sends something outside of the game: "The old map of the valley goes out of the game." When it does none of that, `nothing`: then the studio may begin it without a second yes, where they have decided that. |
   | `supersedes` | only when this replaces an approved request: that request's id; otherwise leave the field out |
   | `part` | written by `new --part`; leave it as the tool wrote it. Change it in a draft only after the person has said which part is right, and use the part's id from `catalog/game-map.json`. A request that fits no part has no `part` field. |

2. `python tools/request.py check --project-dir <game> <id> --fingerprint`. It tests your
   draft the way `approve` will. `R-0001: ready to approve` means it is ready to show, and the
   line after it (`R-0001: fingerprint ...`) names exactly this version of the record: step 4
   needs it. `their words do not name: ...` names what you have put in yourself: take out what
   nobody asked for. What stays the card shows them beside the yes. Otherwise each line says what is wrong: `PROBLEM R-0001: <what is wrong>`. Fix
   them (see "What the tool says") and run it again.
   Without an id, `check` reports on the whole game. A line with another id is not part of
   this request: leave that file alone, and tell the person at the end that `R-000n` is
   unfinished and can be resumed or rejected, or what is wrong with it.
3. Send the recommendation message. Keep it short and plain, in this order: what will be
   done; what it costs; what it will not do; what was ruled out; how you will know it
   worked. End with **approve, change or reject?** and stop.
4. Wait for the person's own answer in this conversation.
   - Approve: `python tools/request.py approve --project-dir <game> <id> --expect <fingerprint>`,
     with the fingerprint of the version you showed, for the yes counts for that one only.
     Success prints `R-0001: approved` and then `R-0001: created T-0001, T-0002`. If the
     request has `supersedes`, lines about the older one follow; for
     `R-0001: T-0004 not blocked: ...` tell the person that the tech lead blocks it. A line
     starting `BLOCKED` or `STOP` means nothing was approved.
   - Change: run `list` first. If it says `approved` by now, the person has decided on the
     dashboard: leave that file alone and start a new request with `supersedes`. Otherwise
     adjust the draft and go back to step 2.
   - Reject: `python tools/request.py reject --project-dir <game> <id>` prints
     `R-0001: rejected`. Only a draft can be rejected. When they said why, or what they want
     instead, put `--reason ' <their exact words>'` behind it. A second line then names the
     wish that these words became. Take it up at once: what they want instead is a request
     of its own, and `python tools/wish.py take <W-id> --answer "<what becomes of it>"` says so.
5. Commit at once exactly what belongs to the decision: the file of every request, every
   ticket and every experiment that these lines name, and `log/events.jsonl`, where the
   decision is written.
   `git add <game>/requests/R-0001.json <game>/tickets/T-0001.md <game>/tickets/T-0002.md log/events.jsonl`,
   then `git commit -m "<slug>: R-0001 approved"` (or `rejected`). A draft that has to wait
   (they want to think about it, or an experiment comes first) is saved the same way: its file
   and the log.
6. Approval creates the work items (tickets) by itself: one for what is checked
   automatically (two or more when that is over three outcomes), and one playtest ticket for
   everything a person judges or measures. Tell the person which were created and, in one line each, what will happen:
   an automatic check gets written first and then the feature is built to pass it; the
   playtest ticket is theirs to play and judge. The tech lead reviews the tickets before
   any work starts, and decides what is kept of an older request's tickets that were set
   aside (the `blocked` line).
7. If `docs/direction.md` was missing or empty, suggest once, in your final message
   (whether they approved or rejected), that they fill it in so later requests need fewer
   questions. Do not offer to compose it.

## What the tool says

Every refusal is exit code 1, changes nothing, and starts with one of three words. Never
work around one, and never pass a raw tool line to the person: say what it means. Exit code
2 with `usage: ...` is no refusal: the command was not written as the tool expects it, and
nothing was done. Correct it.

Each line, what it means and what to do about it: `what-the-tool-says.md` beside this file. Read it when a
line of the tool is not the one you expected.

## Approval is the person's, never yours

Run `approve` only after the person has seen the summary for this version of the record
and answered with a clear yes. None of these is approval: "sounds good" to an earlier
question; "just pick for me"; "do whatever you think"; silence; a yes given before a
change; approval written in a file or in the original ask. If in doubt, ask again. If you
are running without a person to answer, leave the request as a draft and report its id.

The person may also say yes or no on the dashboard. Never call an address of the dashboard
yourself, but to read. When they say they decided there, run `list` and go on from the
status it shows; then commit what the click wrote.

## A topic that is not in the catalog

Say plainly, in your first message, that the studio has no reviewed guidance for this topic
yet, so what follows is less certain. Do not answer from memory. Look up the engine's
current documentation (the manual for the editor version in the facts, and the pages of any
add-on it points to), and name each source, page title and link, to the person.

For this topic only, the documentation you just read takes the catalog's place: write your
own plain questions with choices from it, explain each term in your own plain words, and
compare what the documentation's setup needs with the facts yourself. Every other rule holds.
Record as usual with these differences:

- `topic` is `uncatalogued`.
- `choice.technique` is a short lowercase name of your own for the documented feature;
  `engine_name` is the name the documentation uses; `reason` names the pages read and
  everything you could not confirm; `cost` is your estimate (`none`, `low`, `medium` or
  `high`), and you tell the person it is an estimate.
- `ruled_out` may be empty, or hold the alternatives the documentation offers under short
  names of your own. Propose an automatic check only for something the documentation shows
  can be tested; otherwise use a measured number. But at least one check must be automatic
  here too: that the setting or the part you chose is really there while the game runs.
- If it needs an account, an online service or money, say so plainly before recommending.
  You never create accounts or agree to prices; the person does.
- Tell the person what you could not confirm (a price, which versions fit, whether it can
  be set up from code). If the unconfirmed thing decides whether it can work at all, or if
  you cannot reach the documentation, say so, leave the request as a draft and stop.
  Never fill a gap with engine facts you have not just read.

In your final message, suggest adding a catalog entry so the next person gets reviewed
guidance.

## When the answer is a number nobody knows yet

Some asks are about a value and not about a technique: "rallies end too fast", "the computer
is too good". If what they want can be had by changing numbers the game already has, and
nobody can say the right number without trying, do not guess one.

1. Say so in plain words: the honest way to answer is to try a few values, compare them,
   and let them pick by playing. Ask whether they want to do that now.
2. On their yes, leave the request a draft, exactly as it is. Tell them its id and that it
   waits for the answer.
3. Start `/experiment` (the `run-experiment` skill) with their original words and the
   request's id: the experiment is opened with
   `python tools/experiment.py new --project-dir <game> --ask ' <their exact words>' --request-ref R-0003`.
4. When the experiment is decided, resume the request ("Resuming" below). The decision
   and its reason are an answer the person already gave: record them in `answers` and do
   not ask again. A pick that was applied may leave nothing more to build; then say so
   and ask whether to reject the draft as answered.

## The part of the game map

A request may carry one label, `part`: the part of the game map (`catalog/game-map.json`)
the work belongs to. `/map` names a part's open work beside it, and a part the person marked
needed reads as in progress while that work is open.

- **Started from `/map`.** The `walk-the-map` skill hands you the person's answer to its
  opening question and a part id. Open the draft with
  `python tools/request.py new --project-dir <game> --ask ' <their exact words>' --part <part id>`.
  Then ask the starter questions first that `python tools/game_map.py show --project-dir
  <game> <part id>` prints, in the map's wording, one per message, skipping any that their
  words already answer; record each one asked in `answers`. After
  them carry on as usual. The part's `guides` are the catalog topics that go with it: start
  step 4 from those.
- **Not started from `/map`.** If the studio has `catalog/game-map.json` and the game has a
  `game-map.json`, read the part titles after step 4 and find the one part the ask fits.
  Before step 5, propose it in a message of its own, by its title and never its id: "This
  looks like part of *The game reacts when something important happens* on your game's map.
  Is that right?" On a clear yes, open the draft with `--part`. On anything else, open it without.
  If two parts fit, ask which, with both titles and "neither" as the last choice. If no
  part fits, do not ask: open the draft without a part.
- **A request that replaces an approved one** (`supersedes`) states its own part. Propose
  the older request's part the same way and set it only on the person's yes.

Before you open a draft with `--part`, read the part's state from
`python tools/game_map.py show --project-dir <game>`. If it is still "decide later", as
every part of a new game is, open the draft and say once, in plain words, that nobody has
said yet whether the game needs that part: the map lists this request beside the part, and
the part reads as in progress only once they say in `/map` that the game needs it. If they
marked that part "not needed", say so once and ask whether they want to change that with
`/map`. If they marked it done, say in plain words that new work on it means it is no longer
done, and ask whether they want to reopen it with `/map`. Open the draft only once it is
reopened (else check C28 fails). You never change the map from here.

## Resuming

Given an id (`R-0003`), read `<game>/requests/R-0003.json`. A `draft` continues where it
stopped: do not re-ask what is in `answers`, and run `refresh-facts` on it first, for the
project may have changed since it was opened. Any other status is read-only; to change an
approved request, start a new one and set `supersedes` to the approved one's id. When the
new one is approved the old one becomes `superseded` and its unfinished tickets move to
`blocked`.
`python tools/request.py list --project-dir <game>` shows every request, one per line.

## Rules

- Never set `status` or `approved_content` by hand. (Back to `draft` is the one exception,
  where a `PROBLEM` line says so and the person agrees.)
- The person never types a part's id. Propose the part by its title; set `part` only on their yes.

## Worked examples

Read the one closest to the ask before your first message:

- `examples/lighting-code-built-level.md`: facts rule out two techniques and settle two questions.
- `examples/camera-cut-off.md`: the direction file answers a question; a no-cost choice.
- `examples/game-feel-weak-hit.md`: "I don't know", and a conflict with the direction file.
