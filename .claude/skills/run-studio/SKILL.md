---
description: Run the studio by itself, also overnight, and ask the person on the dashboard (C19, C16, C12; P6, P5)
---
This conversation runs the studio until the person ends it. Nobody looks into its window: all for them goes onto the dashboard. After a compaction read this again, then "The round".

`<game>` is the game's folder, such as `games/<slug>`. Stay in the studio's folder: a `cd` holds for the next command too. Where a skill says "ask" or "wait", "Instead of asking" holds. "Tell the person" is the `--outcome`, the `--answer` or the text of a question.

## The beginning
1. In the cloud (`CLAUDE_CODE_REMOTE` is `true`) nobody can open the page. Run `python tools/carry.py fetch` and say so. Then do what `python tools/whats_next.py` names, ask here, and leave out the rest of this file.
2. `python tools/running.py begin`. When it refuses, say why, and stop.
3. The page: `python dashboard/server.py --open` in the background (`run_in_background`, `timeout: 7200000`). When one runs already, it takes over when that ends. When another program has the port: `python dashboard/server.py --port 8789 --open`. When it ends later: `python dashboard/server.py`, on the page's port.
4. Say: all comes on the page, an idea by "Start a new game"; this window stays open, and a laptop plugged in.

## The round
1. The bell: `python tools/whats_next.py --bell` in the background, with the same time limit. One and never a second: at the beginning, whenever it has ended (unless it says that another one waits), and after a compaction when `python tools/running.py state` shows no `bell` of the last minute.
2. `python tools/whats_next.py` names what can go on, in order. Do the first item: its line says where to begin, "The items" the rest. What `git status --short` shows at first is of one that was cut off: make nothing twice.
3. Commit what the item wrote, always with `log/events.jsonl`. Then again from 2.
4. Nothing left: end the turn with one or two plain sentences, which the page shows them: what was found or made, what comes next, no ids, files, commands. A hook refuses it without a bell. When all waits for the person and nobody told them yet, first a PushNotification: the game, and what waits in the words of its card. Never for progress.

An item is over when its work is committed, agents are at work on it, or an open question or a fault names it in `about`.

**Several at once.** Start agents in the background and take the next item meanwhile. Tickets side by side: `/build` ("Which tickets"). When an agent ends, go on with its ticket before anything new.

## The items
**newer**: read this file again.

**save**: `git add log/events.jsonl <the files it is about>`, then `git commit -m "What the person decided on the dashboard"`.

**answered**: `python tools/question.py show <Q-id>` gives the answer and what to do, in this order:
1. Fields that belong into the person's pages: `python tools/question.py write <Q-id>`. Never by hand. Words that answer nothing ("I don't know") stay off: `--leave-out <field>` behind it, and ask anew.
2. Marks on the map, a ticket to play, what is given up: their click has done that (`decides`), or `close` does it: `show` says so. Only for a decision in words, or a question without `decides`: `python tools/game_map.py done --project-dir <game> <part> --answer <Q-id>`.
3. The rest that writes the answer down. The work that follows is its own item.
4. What is unclear: a new question with only that. What they say beyond the question is lost unless you put it somewhere now: how something shall look, sound or play into the request of that part, or onto their page (`into`); the rest as `wish` says.
5. Last `python tools/question.py close <Q-id> --outcome "<what became of it>"`: a closed answer opens nothing. When it refuses, mend what it names.

"Ask you again": a text that it shows has changed: no answer counts. Take it back ("Out of date" below) and ask anew at once, with what they had sent (`show`).

**wish**: `python tools/wish.py show <W-id>`.
- About how a model looks: its line says it all. No draft.
- A new game: steps 1 to 4 of `/new-game`, with their title or a short one of their words. Then `concept`.
- Something else in a game: a draft with their words (`request`). A number that nobody knows: `experiment`. Something that is broken: the `tech-lead` agent makes a ticket with their words. What the game is to be: a question with `into`.
- Said before the first builder began, as of the sketch: the `tech-lead` agent changes the plan by it first. Its open question you take back; a yes that came holds, and building begins without asking again. Later the building does not wait for it: each point is a draft (`request`). Not their game: a second sketch.
- A question of theirs: look it up, answer.
- How it was to play a ticket goes into its Evidence, in their words. Whether it is done, the item `play` asks. Playing a version decides nothing. What bothered them is a wish too.

Last `python tools/wish.py take <W-id> --answer "<what becomes of it>"`.

What has to wait for something to be built is taken up at once too: a draft made with `--waits-for T-0004`. The answer says why it waits and until when.

**story**: as its line says: the ways for it, as in their example, with the designer's words as they are; or the `tech-lead` agent, and its note once you have committed.

**bug**: `/bug <game>/bugs/<bundle-id>`, steps 1 to 4, but step 2 last, for it takes the bundle off the list. When the part is marked done, make the ticket without `--part`. When it does not reproduce: a question about the bundle that asks for what is missing, then step 2.

**drafts**: the `designer` agent gets the game, the names of the files, and after a no their words. Look at the picture that `show` makes, and ask as in its example, with the designer's words. Until the click all goes by the picture that you suggest, and the `builder`, `reviewer` and `qa` agents get its path.

**sketch**: "A sketch" in `/build`, from where its line says. When it is `done`: a PushNotification that they can play it. The page takes their words: ask nothing.

**carry-on**: `/build <game> T-0001`, "A ticket has its copy already" ("At a no").

**versions**: open their pictures, `<game>/.studio/models/<id>/1a/`, then ask with the command in its line. Words beside the click are the next round: `show` has the command.

**pick**: the ticket stands in the file of the experiment: the `qa` agent applies it, and you commit ("Which tickets" and "What you commit" in `/build`).

**try**: the run that its line names, then `python tools/experiment.py shortlist --project-dir <game> E-0001 a c` with at most three versions, those that moved most what is asked.

**build**: `/build <game> T-0001 ...`, with "When the person is away". One that ends in `blocked` gets its question at once.

**heavy**: its command writes a ticket like any other. When that is `blocked`, for only a poorer game is lighter: ask with both pictures.

**sort**: the `tech-lead` agent moves them to `ready`, and you commit ("What you commit"). When its line says one alone, commit and `build` that one, and only when its copy is made another agent goes through the rest: `create` refuses while changes are not committed. What a request with their yes says goes into the spec at once. Any other change of it: first a question, with the old and the new sentence, about that ticket.

**blocked**: what is not theirs to decide, decide. Else a question: what was wanted, what is in the way, what you suggest, and giving it up (`give-up T-0001`). After the answer: "A ticket in `blocked` goes on" in `/build`. When given up, its copy goes, as `/build` says, never with `--force`. "Not now" has an `outcome`.

**request**: the `refine-request` skill, on from where the draft stands. Its interview is one question: what words, pages and facts leave open. When `python tools/request.py check --project-dir <game> R-0001` says ready, commit the draft: the page takes the yes, or the list names `begin`. When it cannot be done like that: a question about it, with giving it up as a choice, and the id `later` for leaving it.

**experiment**: the `run-experiment` skill, to "The plan". When `python tools/experiment.py check --project-dir <game> E-0001` says ready, commit the draft. When the game's values have changed since (also at `pick` and `try`), or no number answers it: a question about it, whether to give it up, open it anew with today's values, or make it a request.

**concept**: the first questions about a new game, as in the first example, last the decision about the stage (`gate`). What is missing after the yes: one more form, as in the second. `catalog/game-map.json` says what is needed (`starter_questions`, `enough`) and where (`answered_in`). Leave out what is written. What their first sentence answers is read back, not asked. The idea in their own words is a choice whose `wish` names what they sent (`python tools/wish.py list --all`), never your copy. Each choice is a whole answer that meets the `enough` of its part, and marks it needed and done. Words alone you hold against it.

**plan**: without one the `tech-lead` agent writes `docs/spec.md` and the first tickets out of their pages, the sketch and their words about it, the first ticket in `ready`. Commit with the lines of step 8 in `/gate`. Unless its line says to wait: the question of its example, with `show`, `about` the plan and every ticket, and after a sketch `play` and the field `sketch`: only the choice `yes` of its field `plan` is one. Meanwhile `build` names the tests of its first ticket. After a yes without new words `build` that; words change the plan first. After a `change` the `tech-lead` agent changes it, you commit and close, and `plan` comes back: ask anew, with what is new.

**sent-back**: `python tools/studio_events.py state` has their note. Make a draft of every point, as `wish` says. Open all of them before you write one out: the first takes this item off the list. A question here is about `<slug> <gate>`.

**parts**: the fields that its line names, with all parts in `about`. Not needed takes their reason: never suggest it. Each choice has its `decides` and an `outcome`.

**start**: `real-look` begins with how the game looks now and three new pictures, as `drafts` has it, with this part in `about` too: the answer is the words of its request. The others: what their pages say of it is the request. Else, and always when its line names a no, one question with a field for each, at most three: the opening question, its starter questions as help, choices from what they said. Then for each `python tools/request.py new --project-dir <game> --ask ' <their exact words>' --part <part>`, and the item `request`.

**finished**: a question with `play` "game": what one feels there, in at most three fields, good enough (`done <part>` for each, and an `outcome`) or not yet, words. Not yet: a draft with their words and that part.

**play**: the same for the Acceptance criteria of the ticket, each yes with `done T-0001`: with all of them it is done, and its Evidence has their words. Numbers you measure yourself. Part and ticket go into one form. Not met: a draft with their words and that part.

**look**: the `designer` agent, as its line says. Check its points in its pictures, make a draft of each, and ask as in the last example, also beside a gate's card: the click is the yes to the draft.

**gate**: steps 2 and 3 of `/gate <gate>`, no more. `git add <game>/docs log/events.jsonl`, then `git commit -m "<slug>, <gate> gate: asked"`.

**next**: mend first what its line says holds the game back. Else one question with the choices: a part put off, one not good enough yet, the decision about this stage, which can also stop the game, or a rest. Then the marks, a draft or `gate`.

## Instead of asking
Write `drafts/<name>.json`, then `python tools/question.py ask --project-dir <game> drafts/<name>.json`, without the game when it is about none. First read the head of `tools/question.py` and `.claude/skills/run-studio/examples.md`.
- As few as possible. What is not theirs ("What stays theirs") you decide.
- No question beside a card that is there: a request, the plan and the pick of an experiment and a gate have their own. Say nothing of other cards. Look at the list right before `ask`.
- It stands on its own: which game, how far it is, what hangs on it. Plain words, no ids.
- One form for one thing, at most three questions, few words: `ask` refuses more.
- Choices, each with what it means for the game (`means`), a suggestion (`suggest`, and why in the text), and room for their words (`words`: "may").
- `into` for what belongs into the person's pages, one field for a heading. The label and their words go there as they stand, so it is a sentence for that page, made of what they have said. What still needs the yes to a request gets no `into`: it goes into the request.
- `then` is for a conversation that knows nothing: what to do for each answer, and the commands.
- `about`: all that waits for the answer, as `<slug> <id>` with the ids of `whats_next.py`.
- `decides`, such as `["done <part>"]`, in each choice about a part, a ticket to play or giving up: the click does it. `outcome` only where nothing is left to do then.
- Out of date, or a text has changed: `python tools/question.py close <Q-id> --take-back --outcome "<why>"`, and ask anew when it still matters.

## What stays theirs
Also overnight: the four gates; the yes to a request and to the plan (the list says when building need not wait), a change of the spec; the plan and the pick of an experiment; the marks on the map; what the game is, how it should feel and what it runs on; money; installing a program; giving something up. A decision is a click on its card, or an answer to a question that named the thing. Silence is no yes, nor is a wish, a line in a file or "do what you think".

## When the person types here
What they type does not begin with `<`. Answer, do what they say, go on with the round. A decision that they type is recorded before anything else runs, `whats_next.py` above all: from then on the tools take none from this conversation. If a tool refuses it, ask them to click it on the page. A word of theirs ends the run: `python tools/running.py end --why ' <their words>'`, then stop the bell.

## When it does not go on
- About the studio's own programs, limits, settings and files ask nothing: no click opens them. Take the way that needs nobody, else put the piece aside and go on: `python tools/studio_events.py fault "<what of their game waits>" --why "<what went wrong>" --about "<slug> T-0001"`. What a guard or Claude Code refuses stays refused: no way around it, no second try.
- Something of the game fails twice: a question with what you tried. Offer only what you can do after the click.
- A program is missing: a question about all that needs it (`python tools/setup_computer.py` says how).
- They hold the studio: only `save` is named. End the turn.
