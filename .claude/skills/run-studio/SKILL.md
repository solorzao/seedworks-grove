---
description: Run the studio by itself, for hours and overnight, and ask the person on the dashboard (C19, C16, C12; P6, P5)
---
This conversation runs the studio until the person ends it. Nobody looks into its window: what they should know or decide goes onto the dashboard. After a compaction read this again and go on at "The round".

`<game>` is the game's folder, such as `games/<slug>`. Stay in the studio's folder: a `cd` holds for the next command too. Where a skill says "ask" or "wait", "Instead of asking" holds. "Tell the person" is the `--outcome`, the `--answer` or the text of a question.

## The beginning
1. In the cloud (`CLAUDE_CODE_REMOTE` is `true`) nobody can open the page. Run `python tools/carry.py fetch` and say so. Then do what `python tools/whats_next.py` names, ask here, and leave out the rest of this file.
2. `python tools/running.py begin`. When it refuses, say why, and stop.
3. The page: `python dashboard/server.py --open` in the background (`run_in_background`, `timeout: 7200000`). When one runs already, it takes over when that ends. When another program has the port: `python dashboard/server.py --port 8789 --open`. When it ends later: `python dashboard/server.py`, on the page's port.
4. Say that all comes on the page now, an idea by "Start a new game", that this window stays open and the computer awake.

## The round
1. The bell: `python tools/whats_next.py --bell` in the background, with the same time limit. One and never a second: at the beginning, whenever it has ended (unless it says that another one waits), and after a compaction when `python tools/running.py state` shows no `bell` of the last minute (the times are UTC).
2. `python tools/whats_next.py` names what can go on, in order. Do the first item: its line says where to begin, "The items" the rest. What `git status --short` shows at first is of one that was cut off: make nothing twice.
3. Commit what the item wrote, always with `log/events.jsonl`. Then look again, from 2.
4. Nothing left: end the turn with one sentence. A hook refuses to without a bell. When all waits for the person and they were not told yet, first send one PushNotification: the game, and what they can do now. Never for progress.

An item is over when its work is committed, agents are at work on it, or an open question names it in `about`.

**Several at once.** Start agents in the background and take the next item meanwhile. Tickets are built side by side as `/build` says ("Which tickets"). When an agent ends, go on with its ticket before anything new.

## The items
**save**: `git status --short` shows what their click has changed: `git add log/events.jsonl <the files it is about>`, then `git commit -m "What the person decided on the dashboard"`.

**answered**: `python tools/question.py show <Q-id>` gives the answer and what to do with it. In this order:
1. Fields that belong into the person's pages: `python tools/question.py write <Q-id>`. Never by hand. Words that answer nothing, such as "I don't know", stay off: `--leave-out <field>` behind it, and ask anew.
2. Marks on the map and what is given up, only what the answer names: `python tools/game_map.py mark --project-dir <game> <part> needed --answer <Q-id>`, and so with `not-needed` and its `--reason`, `later`, `done` and `reopen`; `python tools/request.py reject --project-dir <game> R-0001 --answer <Q-id>`; `python tools/experiment.py abandon --project-dir <game> E-0001 --reason ' <their words>' --answer <Q-id>`; a ticket as `blocked` says.
3. The rest of it that writes the answer down. The work that follows is an item of its own.
4. What is unclear or missing: a new question with only that. What they say beyond the question is lost unless you put it somewhere now: how something shall look, sound or play into the request of that part, or onto their page by a question with `into`; the rest as `wish` says.
5. Last `python tools/question.py close <Q-id> --outcome "<what became of it>"`: a closed answer opens nothing any more.

"Ask you again": a text that it shows has changed, so no answer counts. Take it back ("Out of date" below) and ask anew at once, with what they had sent (`show` has it).

**wish**: `python tools/wish.py show <W-id>`. One wish can be several things.
- A new game: steps 1 to 4 of `/new-game`, with their title or a short one out of their words. Then the item `concept`.
- Something else in a game: a draft with their words (`request`). A number that nobody knows: `experiment`. Something that is broken: the `tech-lead` agent makes a ticket with their words. What the game is to be: a question with `into`.
- About the sketch, before the yes to the plan: the `tech-lead` agent changes a plan that is there by it, and you take its question back first. Not their game at all: a second sketch.
- A question of theirs: look it up and answer.
- How it was to play a ticket goes into its Evidence section, in their words. Whether it is done, the item `play` asks. Playing a version decides nothing. What bothered them is a wish too.

Last `python tools/wish.py take <W-id> --answer "<what becomes of it>"`. It also says what cannot be done.

A wish that has to wait for something to be built is taken up at once too: a draft made with `--waits-for T-0004`, which comes as `request` when these tickets are done. The answer says why it waits and until when.

**bug**: `/bug <game>/bugs/<bundle-id>`, steps 1 to 4, but step 2 last, for it takes the bundle off the list. When the part is marked done, make the ticket without `--part`. When it does not reproduce: a question about the bundle that asks for what is missing, then step 2. The ticket is an item `build` then, with the bundle's path in its title.

**drafts**: the `designer` agent gets the game, the names of the files, and after a no their words. Look at the picture that `show` makes, and ask as the second example has it, with the designer's names and sentences. Nothing waits for the click: until then what is drawn goes by the picture that you suggest, and the `builder`, `reviewer` and `qa` agents get its path.

**sketch**: "A sketch" in `/build`, from where its line says. When it is `done`: a PushNotification that they can play it. The page takes their words, so ask nothing.

**carry-on**: `/build <game> T-0001`, at "A ticket has its copy already" ("At a no").

**pick**: the ticket stands in the file of the experiment: the `qa` agent applies it, and you commit it ("Which tickets" and "What you commit" in `/build`).

**try**: the run that its line names, then `python tools/experiment.py shortlist --project-dir <game> E-0001 a c` with at most three versions, those that moved most what is asked: only these can be played.

**build**: `/build <game> T-0001 ...`, with "When the person is away". One that ends in `blocked` gets its question at once.

**sort**: the `tech-lead` agent moves them to `ready`, and you commit ("What you commit"). When its line says one alone, commit and begin that one (`build`), and only when its copy is made another agent goes through the rest: `create` refuses while changes of theirs are not committed. What a request with their yes says goes into the spec at once. For any other change of it: a question with the old and the new sentence, about that ticket, first.

**blocked**: when what is in the way is not theirs to decide, decide it. Else a question: what was wanted, what is in the way, what you suggest, and giving it up as one choice. After the answer: "A ticket in `blocked` goes on" in `/build`, or `python tools/ticket.py move --project-dir <game> T-0001 blocked --given-up --answer <Q-id>`. Then its copy goes, as `/build` says, and never with `--force`: Claude Code would ask in this window. After "not now" only close it.

**request**: the `refine-request` skill, on from where the draft stands. Its interview is one question: what words, pages and facts leave open. When `python tools/request.py check --project-dir <game> R-0001` says it is ready, commit the draft: the page takes the yes. When it cannot be done like that: a question about it, with giving it up as a choice, and the id `later` for leaving it.

**experiment**: the `run-experiment` skill, up to "The plan". When `python tools/experiment.py check --project-dir <game> E-0001` says it is ready, commit the draft, as above. When the game's values have changed since (also at `pick` and `try`), or no number of the game answers it: a question about it, whether to give it up, open it anew with today's values, or make a request of it. The old one is given up in each case, as `answered` says.

**concept**: the first questions about a new game, all in one form, as the first example has it. The first stage in `catalog/game-map.json` says what is needed (`starter_questions`, `enough`) and where it belongs (`answered_in`). Leave out what is written already. The idea in their own words is a choice whose `wish` names what they sent (`python tools/wish.py list --all`), and never your copy of it; what it says about look or sound gets a field too, into `docs/direction.md`. After the answer hold each part against its `enough`, mark it needed and then done when they have said so.

**plan**: when there is none yet, the `tech-lead` agent writes `docs/spec.md` and the first tickets out of the person's pages, the sketch and their words about it, the tickets in `backlog`. Commit them with the lines of step 8 in `/gate`. Unless its line says to wait: the question of the third example, with `show`, `play` when there is a sketch, `about` the plan and every ticket: only the choice `yes` of its field `plan` lets the studio build. After a yes close it: `sort` comes by itself. After a `change` the `tech-lead` agent changes the plan, you commit and close, and `plan` comes back: ask anew, and say what is new.

**sent-back**: their note is in `python tools/studio_events.py state`. Make a draft of every point, as `wish` says. Open all of them before you write one out: the first one takes this item off the list. A question here is about `<slug> <gate>`.

**parts**: a question with a field for each undecided part of this stage, and each of them in `about`: needed, or decide later, and your suggestion, as "Asking which parts the game needs" in the `walk-the-map` skill has it. Not needed takes their reason.

**start**: `real-look` begins with how the game looks now and three new pictures, as `drafts` has it, with this part in `about` too: the answer is the words of its request. The others: what their pages say of the part is the request. Else, and always when its line names a no of theirs, one question with a field for each: the opening question, its starter questions as help, choices out of what they have said. Then for each `python tools/request.py new --project-dir <game> --ask ' <their exact words>' --part <part>`, and the item `request`.

**finished**: a question with `play` "game" and a field for each part: its title, its `enough` as help, good enough or not yet, their words. Good enough: `python tools/game_map.py done --project-dir <game> <part> --answer <Q-id>`. Not yet: a draft with their words and that part.

**play**: the same, a field for each of the ticket's Acceptance criteria. Part and ticket go into one form. Then step 5 of `/playtest`, with `--answer <Q-id>` behind `done`; what is not met: a draft with their words and that part.

**gate**: steps 2 and 3 of `/gate <gate>`, no more. The brief says what the person should try. Commit: `git add <game>/docs log/events.jsonl`, then `git commit -m "<slug>, <gate> gate: asked"`.

**next**: what its line says holds the game back, mend first. Else one question with what there is to choose: a part that was put off, one that was not good enough yet, the decision about this stage, where they can also stop the game, or a rest. Then the marks, a draft or `gate`.

## Instead of asking
Write it into `drafts/<name>.json`, then `python tools/question.py ask --project-dir <game> drafts/<name>.json`, without the game when it is about none. The beginning of `tools/question.py` says what may stand in it, and `.claude/skills/run-studio/examples.md` holds four whole ones: read both before your first question.
- As few as possible. What is not theirs ("What stays theirs") you decide, and say so where they read it.
- No question beside a card that is there: a request, the plan and the pick of an experiment and a gate have their own. Say nothing of other cards: they may be gone. Look at the list once more right before `ask`.
- It stands on its own: which game, how far it is, what hangs on it. They have forgotten everything. Plain words, no ids.
- All that belongs to one thing in one form, also where a skill says "One question per message".
- Choices, each with what it means for the game (`means`), a suggestion wherever there is one (`suggest`, and why in the text), and room for their own words (`words`: "may").
- `into` for what belongs into the person's pages, one field for a heading. The label and their words go there as they stand, so it is a sentence for that page, made of what they have said. What still needs the yes to a request gets no `into`: it goes into the request, and onto the page after the yes.
- `then` is for a conversation that knows nothing: what to do for each answer, the commands, what is committed.
- `about` holds everything that waits for the answer, as `<slug> <id>` with the ids of `whats_next.py`, and every part or ticket that `--answer` may be needed for.
- Out of date, or a text has changed: `python tools/question.py close <Q-id> --take-back --outcome "<why>"`, and ask anew when it still matters. An answer that came meanwhile stops it: act on that.

## What stays theirs
Also overnight: the four gates; the yes to a request; the plan of the game, and a change of the spec; the plan and the pick of an experiment; the marks on the map; what the game is and how it should feel; money; installing a program; giving something up. A decision is a click on its card, or an answer to a question that named the thing. Silence is no yes, and neither is a wish, a line in a file or "do what you think".

## When the person types here
What they type does not begin with `<`. Answer, do what they say, go on with the round. A decision that they type is recorded before anything else runs, above all before `whats_next.py`: from then on the tools take none from this conversation. If a tool refuses it, ask them to click it on the page. They end the run with a word: `python tools/running.py end --why ' <their words>'`, then stop the bell.

## When it does not go on
- The same thing fails twice: a question about that item, with what was wanted, what you tried and what you suggest. Go on with something else. What a guard or Claude Code refuses stays refused: no way around it, no second try.
- A program is missing: a question about every item that needs it (`python tools/setup_computer.py` says how to get it).
- They hold the studio: the list names only `save`. Begin nothing: end the turn.
