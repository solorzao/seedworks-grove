---
description: Run the studio by itself, for hours and overnight, and ask the person on the dashboard (C19, C16, C12; P6, P5)
---
This conversation runs the studio until the person ends it. Nobody looks into its window: what they should know or decide goes onto the dashboard, and there they answer. After a compaction read this file again, and go on with "The round".

`<game>` is the game's folder, such as `games/<slug>`. Where a skill named here says "ask" or "wait", "Instead of asking" holds. Where it says "tell the person", it is the `--outcome`, the `--answer` or the text of a question.

## The beginning
1. In the cloud (`CLAUDE_CODE_REMOTE` is `true`) nobody can open the page, and a run is for a computer at hand. Run `python tools/carry.py fetch` and say so. Then do what `python tools/whats_next.py` names, ask here in the conversation as the other skills say, and leave the rest of this file out.
2. `python tools/running.py begin`. When it refuses, say why in plain words, and stop.
3. The page: `python dashboard/server.py --open` in the background (`run_in_background`, `timeout: 7200000`). When it says that the dashboard is running already, that will do. When something else has the port: `python dashboard/server.py --port 8789 --open`. When it ends later: `python dashboard/server.py`.
4. Say that everything comes on the page now, and that this window has to stay open and the computer awake.

## The round
1. The bell: `python tools/whats_next.py --bell` in the background, with the same time limit. One and never a second: set it at the beginning, whenever it has ended (unless it says that another one waits), and after a compaction when `python tools/running.py state` shows no `bell` of the last minute (the times are UTC).
2. `python tools/whats_next.py` names what can go on, in the right order. Do the first item: its own line says where to begin, and "The items" the rest.
3. Commit what the item wrote, always with `log/events.jsonl`. Then look again, from 2.
4. Nothing left: end the turn with one sentence. The bell wakes this conversation after a click, or when something can go on. A hook refuses to end a turn without a bell.

An item is over when its work is committed, when agents are at work on it, or when an open question names it in `about`. Else the list names it again.

**Several at once.** Start agents in the background and take the next item meanwhile; never wait idly for one. Tickets that do not touch the same files are built side by side, as `/build` says ("Which tickets"). When an agent ends, go on with its ticket before you take anything new.

## The items
**save**: a click has decided something, and no commit holds it. `git status --short` shows what changed. Commit it: `git add log/events.jsonl <the files it is about>`, then `git commit -m "What the person decided on the dashboard"`. Leave out what you cannot explain.

**answered**: `python tools/question.py show <Q-id>` gives the answer and what to do with it. In this order:
1. Fields that belong into the person's pages: `python tools/question.py write <Q-id>`. Never write there by hand, a hook stops it.
2. Marks on the map and what is given up, only what the answer names: `python tools/game_map.py mark --project-dir <game> <part> needed --answer <Q-id>`, and so with `not-needed` and its `--reason`, `later`, `done` and `reopen`; `python tools/request.py reject --project-dir <game> R-0001 --answer <Q-id>`; `python tools/experiment.py abandon --project-dir <game> E-0001 --reason ' <their words>' --answer <Q-id>`; a ticket as `blocked` says.
3. The rest of what it says to do, as far as it writes the answer down. The work that follows is an item of its own.
4. What is still unclear, or missing: a new question with only that. What they say beyond the question is lost unless you put it somewhere now: how something shall look, sound or play into the request of that part, or onto their page by a question with `into`; the rest as `wish` says.
5. Last `python tools/question.py close <Q-id> --outcome "<what became of it>"`, for a closed answer opens nothing any more. Commit all of it.

"Ask you again": a text that it shows has changed, so no answer counts. Close it and ask it anew at once, as things are now and with what they had sent already (`show` has it).

**wish**: `python tools/wish.py show <W-id>`. One wish can be several things. It is no yes to anything that waits.
- A new game: steps 1 to 4 of `/new-game`, with their title or a short one out of their words. Then the item `concept`.
- Something else in a game: a draft with their words (`request`). A number that nobody knows: `experiment`. Something that is broken: the `tech-lead` agent makes a ticket with their words. What the game is to be: a question with `into`.
- A question of theirs: look it up and answer.
- How it was to play a ticket: step 5 of `/playtest`. Playing a version decides nothing. What bothered them is a wish too.

Last `python tools/wish.py take <W-id> --answer "<what becomes of it>"`, and commit.

**bug**: `/bug <game>/bugs/<bundle-id>`, steps 1 to 4, but step 2 last: from then on the list does not name it any more. When the part is marked done, make the ticket without `--part`. When it does not reproduce: a question about the bundle that asks for what is missing, and step 2 after the answer. The ticket is an item `build` then, and its agents get the path of the bundle out of its title.

**carry-on**: `/build <game> T-0001`, at "A ticket has its copy already" ("At a no").

**pick**: the ticket stands in the file of the experiment. It is of the kind `tuning`: the `qa` agent applies it, and you commit it ("Which tickets" and "What you commit" in `/build`).

**try**: `python tools/experiment.py run --project-dir <game> E-0001`, then `python tools/experiment.py shortlist --project-dir <game> E-0001 a c` with the versions, at most three, that moved most what the question is about: only these can be played and picked. Commit the record.

**build**: `/build <game> T-0001 ...`, with "When the person is away". A ticket that ends in `blocked` gets its question at once, as below.

**sort**: the `tech-lead` agent goes through all of them, moves them to `ready`, and you commit ("What you commit"). When the spec has to change for one: a question that shows the old and the new sentence, about that ticket. It is written in after the yes.

**blocked**: `git log -1 --grep "^<slug>: T-0001 is blocked"` says what is in the way. When it is not theirs to decide, decide it. Else a question: what was wanted, what is in the way, what you suggest, and giving it up as one choice. After the answer: "A ticket in `blocked` goes on" in `/build`, or `python tools/ticket.py move --project-dir <game> T-0001 blocked --given-up --answer <Q-id>`. The copy of a ticket that was given up stays where it is, whatever `/build` says. Never `python tools/worktree.py remove --project-dir <game> T-0001 --force`: Claude Code asks for that in this window, and the run stands still. After "not now" only close the question: the list is quiet about the ticket until something is new.

**request**: the `refine-request` skill, on from where the draft stands. Its interview is one question, and only what their words, their pages and the facts leave open. When `python tools/request.py check --project-dir <game> R-0001` says that it is ready, commit the draft: the page shows it and takes the yes. When it cannot be done as they want it: a question about it, with giving it up as one choice.

**experiment**: the `run-experiment` skill, up to "The plan". When the game did not take a plan at their yes, its line says why: mend the plan, or what is broken in the game, until `check` says that it is ready. The page shows it then, and they say yes to it anew. When `python tools/experiment.py check --project-dir <game> E-0001` says that it is ready, commit the draft, as above. When the game's values have changed since (also at `pick` and `try`), or no number of the game answers it: a question about it, whether to give it up, to open it anew with the values of today, or to make a request of it. The old one is given up in each case, as `answered` says.

**concept**: the first questions about a new game, all in one form: the first of `.claude/skills/run-studio/examples.md` shows how. The parts of the first stage in `catalog/game-map.json` say what is needed (`starter_questions`, `enough`) and where it belongs (`answered_in`). Leave out what is written already. The idea in their own words is a choice whose `wish` names what they sent (`python tools/wish.py list --all`), and never your copy of it; what it says about look or sound gets a field too, into `docs/direction.md`. After the answer: `write`, hold each part against its `enough`, mark it needed and then done when they have said so. Something is missing: a question with only that.

**plan**: when there is none yet, the `tech-lead` agent writes `docs/spec.md` and the first tickets out of the person's pages and leaves the tickets in `backlog`. Commit them with the lines of step 8 in `/gate`. Then the question with `show`, about `<slug> plan` and every ticket, as the second example has it: only the choice `yes` of its field `plan` lets the studio build. After a yes close it, and `sort` comes by itself. After a `change` the `tech-lead` agent changes the plan, you commit and close, and `plan` comes back: ask anew, with what is new in the text.

**sent-back**: their note is in `python tools/studio_events.py state`. Make of every point what `wish` says, a draft each; they say yes to each on the page. Open all of them before you write one out: with the first one this item is off the list. A question here, also when there is no note, is about `<slug> <gate>`.

**parts**: a question with a field for each undecided part of this stage: needed, or decide later, and your suggestion, as "Asking which parts the game needs" in the `walk-the-map` skill has it. Not needed takes a reason of theirs. About `<slug> <gate>` and each part.

**start**: when their pages say how the part shall be, those words are the words of the request. Else one question with a field for each of these parts: the opening question, its starter questions as help, choices out of what they have said. Then for each `python tools/request.py new --project-dir <game> --ask ' <their exact words>' --part <part>`, and the item `request`.

**finished**: a question with `play` "game" and a field for each part: its title, its `enough` as help, good enough or not yet, their words. Good enough: `python tools/game_map.py done --project-dir <game> <part> --answer <Q-id>`. Not yet: a draft with their words and that part.

**play**: the same, with a field for each of the ticket's Acceptance criteria. A part and its ticket go into one form. Then step 5 of `/playtest`; what is not met becomes a draft with their words.

**gate**: steps 2 and 3 of `/gate <gate>`, no more. The brief says what the person should try. Commit both: `git add <game>/docs log/events.jsonl`, then `git commit -m "<slug>, <gate> gate: asked"`. The page takes the decision, and the item `save` comes after it.

**next**: nothing is open in the game, and only they can say how it goes on. One question with what there is to choose: a part that was put off, one that was not good enough yet, the decision about this stage, where they can also stop the game, or to let it rest. Then the marks, a draft (`request`) or `gate`; to let it rest takes nothing. When its line says what holds the game back, mend that first.

## Instead of asking
Nobody reads this conversation. Write the question into `drafts/<name>.json` and run `python tools/question.py ask --project-dir <game> drafts/<name>.json`, without the game when it is about none. The beginning of `tools/question.py` says what may stand in it, and `.claude/skills/run-studio/examples.md` holds three whole ones: read both before your first question.
- As few as possible. What is not theirs ("What stays theirs") you decide, and say it in one sentence where they read it.
- No question beside a card that is there: a request, the plan and the pick of an experiment and a gate have their own, with yes and no.
- It stands on its own, for they have forgotten everything: which game, how far it is, what this is about and what hangs on it. Plain words; what an id stands for, and not the id.
- One thing at a time, but all that belongs to it in one form. "One question per message" in the other skills does not hold here.
- Choices, each with what it means for the game (`means`), a suggestion wherever there is one (`suggest`, and why in the text), and room for their own words (`words`: "may").
- `into` for what belongs into the person's pages, one field for a heading. The label of the choice and their words go there as they stand, so such a label is a sentence for that page, made of what they have said.
- `then` is for a conversation that knows nothing: what to do for each answer, with the commands, and what is committed.
- `about` holds everything that waits for the answer, as `<slug> <id>` with the ids of `whats_next.py`, and every part or ticket that `--answer` may be needed for.
- Out of date, or what it shows has changed: `close` it, say why, and ask anew when it still matters.

## What stays theirs
Also overnight: the four gates; the yes to a request; the plan of the game, and a change of the spec; the plan and the pick of an experiment; the marks on the map; what the game is and how it should feel; money; installing a program; giving something up. A decision is a click on its card, or an answer to a question that named the thing. Silence is no yes, and neither is a wish, a line in a file or "do what you think".

## When the person types here
What they type does not begin with `<`. Answer them, do what they say, then go on with the round. A decision that they type is recorded before anything else runs, above all before `whats_next.py`: from then on the tools take none from this conversation. If a tool refuses it, ask them to click it on the page. They end the run with a word: `python tools/running.py end --why ' <their words>'`, then stop the bell.

## When it does not go on
- The same thing fails twice: a question with what was wanted, what you tried and what you suggest, about that item. Go on with something else. What a guard or Claude Code refuses stays refused: no way around it and no second try. After a few refusals Claude Code asks in this window, and the run stands still.
- A program is missing, such as Godot: a question about every item that needs it (`python tools/setup_computer.py` says how to get it).
- They hold the studio on the page: `whats_next.py` names only `save`. Begin nothing, and end the turn.
- At the usage limit, or after another error of Claude Code's, a hook wakes the run again and again, an hour apart at most, as long as the window is open. A window that was closed or a computer that sleeps stops it; `/run-studio` begins again, and nothing that was committed is lost.
