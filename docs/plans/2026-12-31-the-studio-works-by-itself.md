# The studio works by itself, and the person looks in when they want to

Status: begun on 2026-12-31. The goal, in the owner's words: "automated studio game development, with the ability to check in via dashboard when I want".
The approval points stay as they are: the four gates, requests, the plan and the pick of an experiment, the plan of the game, the parts of the map. What
changes is that the studio never stands still for them, and that every one of them can be answered on the dashboard. Whether a run waits for the yes to
the plan of a game, and for a second yes to what they wish in their own words, is up to each person, once for all their games ("Before the yes to a
plan", "Their own words"). It waits until they say otherwise.

## What stood in the way (measured on 2026-12-31)

From the idea of a game to its second gate a person had to type 12 messages into Claude Code, 5 more for a wish and 7 more for an experiment. Of 15 places
where the studio stopped, the page could take the answer at 3. And after a click on the page nothing went on: the click was written down, and nobody noticed.

## How it goes now

1. The person types `/run-studio` once, in Claude Code, in the studio's folder. The dashboard opens. From then on that is where everything happens.
2. The conversation works off what `python tools/whats_next.py` names, until nothing is left that can go on without the person. Whatever it wants to know it
   puts on the page as a question, and goes on with something else meanwhile.
3. Then it rests. A bell wakes it: `python tools/whats_next.py --bell`, a program in the background that ends as soon as there is something new to do, such as
   a click. Claude Code wakes a resting conversation when a program of it in the background ends (tried on 2026-12-31 with 2.1.358, in a terminal and in
   the way the app runs it; it took about a second).
4. On the page the person answers, says yes or no, plays the game, says how it was, tells the studio a wish or an idea for a new game, holds the studio or
   lets it go on. They see what it is doing and what it does next.

Words: the **run** is one conversation that works by itself. The **bell** wakes it. An **item** is something that can go on now. A **question** is a form on
the page. A **wish** is what the person says without having been asked.

## The parts, and what each one promises to the others

### `tools/question.py`, `tools/wish.py` (records in the event log, no files)

Their docstrings say everything. Events: `question.asked`, `question.answered`, `question.left_out`, `question.closed`, `wish.made`, `wish.taken`, all in the kept log with control
C19. `question.read(events)` and `wish.read(events)` give the state. `question.answer`, `wish.make` write as the person and refuse everybody else.
`question.py close` closes only an answered question, and with `--take-back` only one without an answer: one that came meanwhile is shown instead, and acted on.
A no to a request may say why, or what instead: `POST /api/request` takes a `reason` with it, never needed. The words stand in the request (`reject_reason`) and in `request.rejected`, and
`tools/request.py reject --reason` makes a wish of them, `about` that request. So the item `wish` brings them to the conversation, and the page says what became of them.
The plan of an experiment that was opened for that request, and has no yes of its own yet, is given up with it.

**The person's own pages** (`docs/concept.md`, `design.md`, `direction.md`, `kill-criteria.md`) are in their words, and no agent writes there. In a run nobody types them
anywhere but on the dashboard, so the tool takes them from there, sign by sign, and the conversation does not copy them by hand:
- A field may have `into`: `"docs/concept.md#Core loop"`, one of the four pages and a heading in it that is there. Such a field also gets `now`, which `ask` fills in by itself: what
  stands under that heading at the moment, "" while it is only the template's comment (one below their words is not in it either, and stays on the page). The page puts it into the box, so the person changes their own words instead of writing them again.
- A choice may name a wish of theirs (`"wish": "W-..."`), for a text that is too long for a label, such as the idea of a new game. `ask` keeps its words in the choice as `text`, sign by sign, and refuses
  a wish that is not there or is about another game. The page shows `text` below the label, `write` takes it in place of the label, and the answer in plain words says the label.
- No two questions wait for the same heading, but for "Look": the first form and the pictures may both ask about it when nothing stood there for the form, also the next three pictures after a no, and both answers stay on the page, in whichever order they are written.
- **The first form is the first of the four decisions.** A field may have `"gate": "concept"`, only this stage and only one field. It has to be answered, has no `into`, and exactly one of its choices, no two of which read the same, has `"decides": "approve"`. Its `help` is always the tool's own sentence, which says that this is
  a decision and which choice is the yes. `answer` writes `gate.decided` (actor `human`, `gate`, `decision`, `note` with their words, `question`) and then `question.answered`, in one turn: when the program dies in between, the form is still open, and the same answer once more writes the decision no second time.
  Every other choice decides nothing. `ask` refuses such a field when the stage waits on its card or has its decision, and when neither the page nor a field says what the game is (Hook, Core loop). When the game was stopped since, the yes is refused; when the stage has its yes already, everything but a yes is.
- **The click does itself what it says.** A choice may have `"decides": ["done T-0013", "done first-minute"]`, a closed list: `done`, `needed`, `not-needed`, `later`, `reopen` with a part of the map, `done` with a ticket to play, `more-steps` with a ticket that somebody builds
  (as many tool calls again, C14), `take-story` with a draft of the story (below), `give-up` with a ticket, a draft of a request or an experiment, and only of this game. `ask` adds the things to `about`, and to `help` a sentence about what is hard to take back (given up, more steps, not needed, done where another choice says something else). For the rest the page says once beside Send that it goes onto the map, where it can be changed. What stands in several fields happens when it was chosen in all of them. `answer` writes `question.answered` first and then
  does it with the functions of the same commands (`game_map`, `ticket`, `request`, `experiment`), so the log names the question. What could not be done leaves the answer standing: `show` names it, and `close` does it first or refuses. `--not-done` closes all the same, and the person reads what was not done.
  `outcome` of a choice: when all of it is done and there are neither words nor a page to write, the question closes itself with that sentence. No agent writes down with `--answer` what a click can do: Claude Code itself may stop that, and nobody can foresee when. When the person clicked something else there and wrote nothing, `--answer` is refused, and what they say in a later form counts more than an older click that is still to be done.
- A choice may be a picture of how the game may look (`"picture": "docs/drafts/a.svg"`), of that game and one in which `drafts.problems` finds nothing. All choices of the field have one then, but for a last one with the id
  `none`, and the field has `"into": "docs/direction.md#Look"`. An answer counts for the pictures as they were, as for the texts in `show`. `write` refuses when the chosen one was drawn anew after the answer. `write` puts the label, the words and a line `The picture: docs/drafts/a.svg` there, in place
  of what an earlier click has put there; without a picture chosen, only the words. That line is never in `now`, and an answer to another question about "Look" leaves it there. `drafts.chosen(game_dir)` finds the picture by it.
- The further places of a game are fields with a `picture` of their own (`"docs/drafts/place-2.svg"`, and `"game"` for the one that is there), which need no answer, and one field with `"into": "docs/design.md#Places"`, whose choice
  `yes` is for all of them. Name and sentences come out of the picture. `write` puts each place to which they wrote nothing there, with its picture; the others are drawn again.
- A choice may be another way for the story (`"story": "docs/drafts/story-1a.txt"` with `"decides": ["take-story story-1a"]`), in one field without `into`, whose last choice has the id `none`. `ask` takes only drafts in which `story.py check` finds nothing and that differ from the story and from each other. An answer counts for the drafts
  and for the story as they were, without the lines that the studio fills in. The click lays the draft in with `story.take`. What they have changed in their story since counts more. Words alone take nothing, and `--answer` counts for no other way than the one that was clicked.
- `python tools/question.py write <Q-id>` puts the answers of these fields under their headings (chosen label or its text, and the words, as they are; an empty answer changes nothing; a line of theirs that begins with
  `#` must not become a heading of the page) and prints which files it wrote. Only for an answered question that is not closed, and once more does no harm.
  `--leave-out <field>` keeps words that answer nothing ("I don't know") off the page. Not where they chose something, and `close` adds these words to the outcome that the person reads.
- What still needs the yes to a request has no `into`: its words go into the request, and onto the page after the yes.
- In a run (`running.alone()`) `hooks/protect_tests.py` stops every edit of the four pages by hand, also by the conversation, and names that command (C3).

### `tools/drafts.py` (`<game>/docs/drafts/a.svg`, `b.svg`, `c.svg`, then `d.svg`, ...)

How a new game may look, three pictures at a time, drawn by the `designer` agent. `python tools/drafts.py show <game> [a b c]` lets Godot draw them beside each other into `<game>/.studio/drafts.png` (without
names the newest set), and says what is wrong with a file and what Godot leaves out of it. `newest(game_dir)` gives the number of the newest set and the names in it.

`python tools/drafts.py chosen <game> [--wait <seconds>]` says which picture the person has clicked, from the moment of the click. With `--wait` it waits for that, at most so long, and then says the one that the studio suggested, and that it is that.

### `tools/sketch.py` (a ticket of the kind `sketch`, `templates/sketch/`, `<copy>/.studio/round.json`)

The first sketch of a game: small, whole from its beginning to its end, made before there is a plan. It never lands, and the real game grows out of it.

- `new --project-dir <game>` writes its ticket, in stage `ready`. Refused before the person's pages say what the game is or the first form about it has stood open for five minutes, while one is being made, and once a ticket of another kind was begun. No other tool makes a ticket of this kind.
- `worktree.py create` lays `templates/sketch/Assets` over the game in its copy, takes out what `AWAY.txt` names, and saves that with the role `system`. A game that began before there were pictures gets there what `new_game.py art` gives. `update`, `verify` and `land` refuse it, `remove` takes the copy of one that is done without `--force`.
- It stands on the kit that every game has, with its pause, settings and gamepad. Its builder adds the tune, the colours of the pause, `Best.Take` and `Assets/ABOUT.txt`. While the rules are written its builder writes `Assets/ASSUMED.txt`, what it had to choose, for the plan goes by that and by the rules.
- **The real game grows out of it** (`tools/grow.py`). `worktree.py create` lays what the sketch has into the copy of the first ticket that builds something, as long as the game is still the template's and the sketch is `done`: rules, view, pictures, words under the game's own names (`OwlGame`, `OwlView`, by `grow.called` out of the short name), its stand-in as `SimTests/StandIn.cs`, the rest of the tests from `templates/grown/`. Pong goes. It is a commit of the role `system`, "The game as its sketch was", and the Evidence of the ticket in the copy says what is there and what was red or did not build. Where .NET had no time, `grow.py try <copy>` does it.
- **It grows by small pieces.** The first one is the sketch made firm: it plays as the sketch does, its rules and its view lie in files of their own, and at most three things are different, those that the person has asked for after playing it. Each one after it puts the real thing in the place of a simple one, leaves the game whole and names its own files (`## Files`), so that two can be begun beside each other on the first. `tools/ticket.py move` lets none go on with more than 10 promises or 400 words (C1), and `--whole "<why>"` is the one way past that: the reason stands on the card of the plan and beside the piece while it is being made. Before, the first pieces of the trials had 15 to 23 promises and took one to three and a half hours. What a ticket does not promise nobody builds, tests or misses, however much the spec has beyond it. How the plan is cut stands in `.claude/agents/tech-lead.md`.
- `carry.py push` and `fetch` take it along: a sketch in `review` or `done` gets its copy and its pictures (the branch `look/<slug>-T-0001`) on the other computer too, one before that is taken up with `create`. A copy that was taken away stays gone everywhere.
- `try <the game in the copy>` builds `Assets/Sim` alone and lets `Game.Sim.StandIn` play 20 rounds with each of its three hands. It prints how many ended, how long they took, how many were won and the points, and what is odd about that. It writes one round of the fair one, the moments after it and the beginning of the next into `.studio/round.json`, and refuses when that does not play again the same way.
- `ticket.py move ... done` is refused while something in the copy is not saved, or `.studio/look.png` is missing there or older than a file of `Assets/` (`.cs`, `.svg`), or that or `film.webp` was cut off in the middle. The film may be missing. It needs no yes to the plan, and is no sign of one.
- **From the idea alone.** Pictures and sketch decide nothing. So who types an idea and goes away finds both all the same: once the first form (the question with a field into Hook or Core loop) has stood open for five minutes (`WAITED`), both are made from the
  person's exact words and what the form suggests. `idea --project-dir <game>` prints that for who makes them, and what they have answered before it when only a part of the form is still open: then nothing says "alone". The form stays open, nothing of it counts as answered, and nothing comes onto the person's pages. Beside both the person reads
  `ALONE`: "Made from your idea alone. Your answers are not in it yet.", and beside the pictures in one sentence what was assumed. `waits(questions, slug)` is that form, or None; `alone(questions, slug, made)` says whether something was begun before the first answer, the pictures when the designer began with them.
  Where the answers say something else later, the plan goes by the answers, and no second sketch is made by itself.
- `of(game_dir)`: `{"ticket", "copy", "done"}` of the newest that is done and whose copy is there, or None. `making(game_dir)`: `{"ticket", "stage", "since"}` of the one that is being made, or None. `show` says both in words.

### `tools/older.py` (a request with `gives`)

What every new game begins with, a game that began earlier gets after one yes. Its rules and its look stay as they are.

- `lacks(game_dir)` are the lines of `OFFERS` that a game has not: a file of `templates/godot-game`, and the words in which the person reads what it is. Whoever gives all new games one thing more adds a line there. `to_offer(game_dir)` leaves out what the person was asked about
  before, whatever they said, and what the game had and has thrown away, and is empty while such a request is open or its ticket is not done.
- `ask --project-dir <game>` writes the request. Every word of it stands in the tool, so no agent writes one. It is ready at once, and a yes makes one ticket of it. `whats_next.py` names the line (`request`, `what-new-games-have`) when a game that goes on has a real piece. The page says "Shall ... get what every new game has?", with "Not now" in place of "Reject" (`offer` in the list of requests).
- `worktree.py create` lays it into the copy of that ticket (`lay`) and saves it with the role `system`. So it does without a question for the first real piece of a game that is still the template. Such a ticket begins from the whole game: `--after` is refused.
- `lay` goes file by file through what the template has for every game. Missing: it comes in. As some older studio had it: the newest takes its place. Changed: `git merge-file` from the older version that fits best, and what both have changed stands there twice, a whole method each, with git's marks. Nothing older that is like it, as in a studio
  without its history: the game's own stays and is named. Thrown away: it stays away. The general tests, which once stood among the game's own, go to `EveryGame.cs`. `tests/`, `Assets/Sim`, `README.md` and what only Godot writes are never touched.
- The ticket says in its `Evidence` in the copy what came, and what is left for the builder (the marks, the pause in the game's colours, its sounds, one best score, `Assets/ABOUT.txt`) and for QA (the player and the tape of this game in `SimTests/Measure.cs`). The proof that the rules are the same are the recorded games: the same hashes.

### `tools/running.py` (`.studio/run.json`, `.studio/paused`)

Its docstring says what is in the file. `status()` is what the page shows, `alone()` is true in the conversation of the run (and for its agents) unless the
person has just typed something there.

- `hooks/session_facts.py`, UserPromptSubmit, in the conversation of the run: `state` working, `at` now, `nudged` 0, and `here` true when the person typed it
  themselves. What Claude Code sends by itself begins with `<` (`<task-notification>`); that sets `here` to false and is no word of the person's.
  What they type after the end of the run sets `over`: from then on it is a conversation as every other. Every other conversation is told with each message
  that a run is on, so that the two do not work on the same thing.
- `python tools/whats_next.py` without `--bell` sets `here` to false: from then on the conversation works by itself again.
- `hooks/keep_going.py`, Stop, in the conversation of the run only (no `agent_id`): when a bell is among `background_tasks` (a running shell whose command holds
  `whats_next.py` and `--bell`), it notes `state` resting, `helpers` (how many other tasks run; the dashboard's server and the game's window do not count) and
  `left` (the keys of the items there are, as far as `whats_next.py` had named them to it: `seen`), and lets the turn end. Without a bell it sends the conversation back with the line that sets one, three times in a row
  at most (`nudged`); after that it notes `state` failed with the reason and lets it end. An ended run is left alone. The last words of the turn (`last_assistant_message`)
  come into `said` (`running.says`): one or two whole sentences, without markup, and without those that only Claude Code needs. `run.said` of `/api/studio` has the last ten, the newest last.
- The same file, StopFailure: `state` failed, `why` what the input says of the error, `failing` since when the turns fail one after the other ("" after one that ended well), `stops` what kind of error it is, when a limit is over and when it is tried again.
  It waits in the background then (`asyncRewake`) and wakes the conversation by ending with 2: after 10 minutes, then after as long again as it has been failing, an hour at most, for as long as
  every turn fails. Not while the person holds the studio, and not when the run ended or went on before. SessionEnd: `state` ended. Where no hook could note that (closed with its terminal, killed, the computer went off), run.json knows
  the process of its Claude Code (`claude`): once that is not there any more, the page says so (`gone`), and another conversation can begin.
  What was at work in it until then is over (`cut`), so its tickets are taken up at once.
- The same file, PreToolUse of `AskUserQuestion`, `EnterPlanMode` and `ExitPlanMode`: while `running.alone()` they are stopped, for they wait in a window that nobody looks at. The answer names `tools/question.py ask`.
- The same file, when Claude Code shows a permission question in its own window (PermissionRequest, and Notification some seconds later): `state` asking, `why` what it asks, `until` when it is answered for the
  person. The question stands there for that long (`WAIT`, not quite two minutes), and they can answer it. When nobody has, also right after they have typed something (it may have been "good night"), the hook says no, never yes: whoever asked does without
  or ends its work and says what it needs, and the run goes on. The log has it (`control.blocked`, C19, with the command and `left_undone`) once the call itself came back with that no (`hooks/emit_event.py`), and the page names it in `news` (`left-undone`). Who was not there a
  moment ago is not waited for again. In a window that is not in the mode `auto` this ends after three such answers since the person was last there: more would only burn the night, so the question
  stands there until they come (`until` ""), and the page says so. It is over when that call ends, or everything that the one that it was asked for had begun with it (`hooks/emit_event.py`). `asked` in run.json holds all that is asked there, and after the last one the run stands as it did before (`was`). What an agent asks for stays on the page also when the conversation rests or is woken meanwhile, and only that agent stands still. A run whose window is not in the mode `auto` would soon stand still: `hooks/session_facts.py` says so when `/run-studio` is typed.
- SessionStart in the conversation of a run that is not ended (after a compaction, for instance): `hooks/session_facts.py` says that it runs the studio, that `.claude/skills/run-studio/SKILL.md` is to be read again, and that a bell has to be set. An agent of the run whose own window was
  compacted comes to the same hook with the same `session_id`, and is told none of that (`agent_id`).
- `factory_common.not_the_person(what, answer=None, project=None)` refuses in a run. A mark on the map and the giving up of a ticket take `--answer Q-xxxxxx`, for what no click has done: the
  question that the person has answered on the page and that is not closed yet.

### Before the yes to a plan

`python tools/running.py plans at-once | ask-first` (`running.set_plans`, `running.plans_at_once`: true, false, or None when they never said anything). It is the person's alone, as the gates are, and stands in the kept log as `plans.set`
with `at_once`: the last one counts, for every game. So it goes with their repository, and no newer studio changes it. Switched on it holds in a run only:
- `sort` and `build` come as soon as the plan stands on the page as it is (`whats_next.may_begin`, which `tools/ticket.py` asks too): an open question about `<game> plan` with the choice `yes` in its field `plan` and
  `docs/spec.md` in `show`. It holds none of the tickets in its `about`, and a ticket in its `show` may change. After an answer that is no yes nothing new begins until the changed plan stands there: other rules or other
  tickets than the ones they said no to. What is begun goes on, also when it is switched off again.
- Its card says by itself that the studio has begun with it. The question reads the same either way.
- The studio comes to the second gate without the person: `gate` does not wait there for what they say after playing, nor for what is missing in the first stage. Both stand on the page beside it. A part that
  the map calls not started holds it only until the person was asked about it, for one ticket often builds several. A question that only asks about something in the plan holds nothing. What is not
  built, blocked or a wish without its yes holds the gate as ever, and a part that nobody has decided about.

### Their own words

`python tools/running.py wishes at-once | ask-first` (`running.set_wishes`, `running.wishes_at_once`), in the kept log as `wishes.set`. It is held as the switch for plans is, and neither says anything about the other. Switched on it holds in a run only:
- A draft that is ready goes into work without a card when its `ask` stands, in whole sentences, in one wish of theirs, in what they clicked or wrote in one answer, or in their note at a gate (`request.words_of`). `whats_next.py` names
  `request` then, and `python tools/request.py begin --project-dir <game> R-0001` does what a yes does. It refuses everything else, and the log says `system`, and in `words` where the person has said it. So no agent can make a request of its own pass for one of theirs.
- What the studio suggests (`<game> suggestions`) is a draft before it is asked about, and the click on its sentence is the yes to that draft (`decides`: `approve R-0001`), with this switch or without it. `begin` takes it once it is written out (`request.agreed`), as long as its `ask` is still the sentence that they read, and when what they wrote beside the click stands in its `answers`. What that card did not say goes into `needs_yes`, and is asked alone.
- Everything else waits for the click: what new games have, what takes the place of an earlier request, and words to which they have said no once. What costs money, takes something away, changes what the game is, or stores or sends something outside of it stands in the request's `needs_yes`, and waits for the click too. "nothing" is an answer there, and a draft without one is not ready.
- The page says what is being built of it, with "That is not what I meant": `request.py reject`, which takes such a request until all its tickets are done. The open ones are put aside, what is in the game stays, and what they write with it is a wish. The same words wait for a click from then on.

### `tools/whats_next.py`

`items(view)` takes what `studio_view.build()` gives (and looks for itself at what is not in there: bundles of F9, the headings of the documents) and gives
`{"now": [...], "waits": [...]}`. An item: `key`, `kind`, `project`, `title` (of the game), `ids`, `text` (one plain sentence for the person), `how` (one or two lines for the
conversation: which command or which section of which skill). The key is `<kind> <project> <id> <id> ...`; `save` has no project.
`later` is true, and only there then, for what the run knew of when it rested last and left for later (`left`), while an agent is still at work.

Kinds in `now`, in this order:

| kind | ids | when |
|---|---|---|
| `newer` | none | a newer studio was brought in since this run read its rules (`running.py`, `newer`): it reads the skill run-studio again. It is named once |
| `save` | none | the person decided something, and no commit holds it (`studio.unsaved`). Its `how` names the copy of a sketch too that goes with the yes to the second gate |
| `wrong-test` | T-..., the id of the save | a builder has saved "a test is wrong" (`worktree.py`, `said_wrong`), its ticket stands in building or blocked, and no qa agent is at it: one looks at that test at once, while the builder goes on in the same copy. Once for each such save, until qa has saved there, which is the answer |
| `answered` | Q-... | a question is answered and not closed, or it is open and a text that it shows has changed: it takes no answer any more, and has to be asked anew |
| `wish` | W-... | a wish was not taken up yet. When it is older than the yes to the plan, or came before the first builder began, and nothing of that plan is in the game yet, `how` says that it belongs into the plan, with no request and no second question. `ticket.py` begins the first piece only when such words are taken up |
| `story` | W-..., `changed`, `line` | in a game that tells a story. W-...: they want other ways for it: the designer writes them into `docs/drafts/`, and then the person is asked (`<game> ways`). `changed`: what they have changed or taken in `docs/story.txt`, all of it as one item, a minute after the last of it: what it means for the spec and the tickets. It is over with a note that says up to which change it was followed (`FOLLOWED`), and until then no ticket begins that builds one of these moments, and no card of a decision is made. `line`: there is a plan and no `docs/story.txt` yet, once |
| `bug` | the bundle's folder name | `<game>/bugs/<name>/meta.json` is there, and no `bug.reported` names it |
| `drafts` | `look`, `places` | the person's pages say what the game is (Hook and Core loop), or the first form that asks for it has stood open for five minutes (`sketch.waits`, and `how` says that only the idea is there to go by), no picture of how it is to look is chosen, none was asked about, and nothing of the game is built: the designer draws three into `docs/drafts/`, or, when they are there, the person is asked which one it is. After "none of these" three others, also when something of the game is built by then: until they choose, what is drawn goes by how the game looks. It goes on beside the first gate and the plan, and nothing waits for the click: `build` names the picture that was suggested. Where the idea tells of somebody who finds out, looks for or brings back something, `how` has the designer tell two or three ways the story could go, a question about `<game> story` with a field `into` `docs/design.md#Story`. In a game that was planned before there were pictures the plan gets its look first, so that it is asked about once, and `build` says what the game lacks to draw them. `places`: the spec has a list of several places ("The places"), the look is chosen, no question about the story is open and the first place is being built: the designer draws the further ones, and then they are shown in one question. Once more for each to which the person wrote something. Nothing waits for it |
| `sketch` | `sketch` | the same pages say what the game is, or the same form has stood open for five minutes, there is no plan yet, no ticket of another kind was begun, there never was a sketch, and the person has answered no question about `<game> sketch`: its ticket, its copy, and the builder in the background. The same item again when it was cut off, and in `review`, for the look that says `done`, or sends it back once. It waits for no gate and no picture. One in `blocked` stands in `blocked`, and holds nothing up. Neither does an open question about it |
| `carry-on` | T-... | tickets in building, review or qa, and no agent at work on them. One that was begun on another ticket (`worktree.py create --after`) is left out while it waits for that one. When its tests are saved: until the builder of that one has saved "the rules are green", for a ticket with files of its own, or has handed over, and nothing before it is blocked. Handed over itself (`review`) it is named at once, for its review and QA's look. In `qa`, after that look, it waits until that one is in the game, for only then it can get its yes: `update` says what has come in since the review (the reviewer writes the commit that it has read into the log), and which files the reviewer reads again. `how` says what comes first. At most three stand in such a line |
| `versions` | T-... | new versions of a model are kept and nobody asks about them yet: `python tools/models.py ask` makes the card. Until the first is kept the same ticket is `carry-on`, and so it is when a version was taken that did not fit onto the game |
| `pick` | E-... | a version was picked and is not in the game yet |
| `try` | E-... | an experiment has its yes and has not run |
| `build` | T-... | tickets in ready, but for those that a tech lead still at work has just moved there. Which of them waits for which only their own words say, so all are named and `text` says that they are built as they allow it. While one is built whose tests are saved, `how` has the command that begins the tests of the next. A ticket that brings what every new game has (`older.comes_with`) changes the whole game: until it is begun it is the only one that is named, as soon as nothing else is being built, and until it is in the game only tests are written beside it. Before the yes, while a question about the plan is open: the first ticket of a game that grows out of its sketch, for its tests alone ("Write the tests of the first piece while you read the plan"). It stays in `ready`, and after the yes `how` says that the builder begins at once, or that the plan has changed since (`update`, then `qa`) |
| `heavy` | the numbers, such as `draws` | the game takes more than it may on the kind of computer that the person wants it to run on (`catalog/pulse.json`, `weight.due`), the plan has its yes, and no ticket is about it yet. Its `how` is the command that writes the ticket, with the numbers, the place and the piece in it. It waits for no click, and a piece that is being built goes on. The same number comes again only when it has grown by a quarter since its last ticket ended |
| `sort` | T-..., `places` | tickets in the backlog, for the tech lead. When none is ready or begun yet, one goes first alone and is begun, and the rest is made ready meanwhile. One that changes the whole game always goes first. `places`: the second gate is approved, and the person has said yes to places that no ticket names: the tech lead cuts one for each |
| `blocked` | T-... | blocked tickets that nobody gave up or put aside: the person has to be asked. Not again after their answer, until that ticket was blocked once more or something new is in the game |
| `request` | R-... | drafts of requests that are not ready to be shown, and those that need no second yes ("Their own words"). One that has to wait comes when it can be done: when the tickets that it names (`request.py new --waits-for`), or those of the request that replaced theirs, are in the game or given up, and when the experiment that was opened for it has its pick. One that they leave as it is (the choice `later`, in a form about several things in the field with its id in small letters) comes when something new is in the game, and so does an `experiment` |
| `experiment` | E-... | drafts of experiments whose plan is not ready to be shown, also because the game refused it at the person's yes; and those whose game has other values by now, once |
| `concept` | `concept` | the first stage is not approved, and one of its parts is not settled. After a yes in the first form once more, as one small question with only what is missing: as long as the pages do not say what the game is, and for anything else once |
| `plan` | `plan` | the first gate is approved (when that was in the first form, the pages have to say what the game is too), and the person has not said yes to a plan: no question about `<game> plan` was ever answered, and no ticket ever left the backlog, a pick, a round to play or a sketch apart (or there is none). Not while `sketch` is named or one is being made: the plan is written from it, and does not wait for what the person says of it. Without one when it was given up or is blocked. When a second one is blocked, the plan goes by the first, and `text` and `how` say that the second did not come, and what it was to change. Not while a question about `<game> story` is open, unless the studio does not wait for the yes to a plan: then that holds it for five minutes, and the plan goes by the suggested story and says so |
| `sent-back` | the stage | its gate was sent back, and nothing came of it yet |
| `parts` | the stage | a part of the current stage nobody has decided about (not in the first stage: `concept` asks for it). While the decision about a stage waits on its card, those of the stage behind it, so that both stand there at one visit: not beside the first decision, for the plan comes between. What they have answered then is not asked again after the yes |
| `start` | part ids | needed parts of the current stage, or of an earlier one, with nothing begun. Its `how` names what the person has said no to there |
| `finished` | part ids | parts of the current stage whose work is finished: the person says whether they are done. Not those that the card of the decision asks about: all of the second stage, and of the third those that are finished when nothing else is left. The card names them, and the yes makes them done |
| `play` | T-... | tickets of kind playtest whose other tickets are finished, and after a "not yet" what they wanted changed too. Its `how` names the parts that the same form asks about (in the second stage none, for the card of the decision asks that, unless the studio begins with plans at once). When those were all given up, it stands in `blocked`: the person is asked about it as well |
| `look` | `suggestions` | the first piece of the game is in it, or a further place is whole (every ticket that names its picture is done), whatever else is open, and the building goes on beside it. And when everything that is planned for the stage the game is in is built (or all four stages have their yes), nothing of it is under way, and nothing that the person has said waits to be taken up. Then the `designer` agent looks at the game in the background as somebody who sees it for the first time, in a round that the game's own stand-in plays (`godot_run.py picture --played`), and its points, at most two, become drafts and one question about `<game> suggestions`, each with yes or leave it. Once for each such moment, and at rest again when something new is in the game: the question says that there was a look, unless it was taken back, or a `note` that begins with "looked at the game" when nothing was found. Not without a picture of the game (`.studio/look.png`), and not of a sketch. What is to be played and a part to be called done go on beside it. Only `gate` comes after it, and names its points for the brief, so that they stand on that card. A yes is the yes to that draft; `how` names the earlier questions, so that what they left is not suggested again |
| `gate` | the stage | everything the current stage needs is settled, or has only the person's "good enough" missing, which its card asks for too, and nothing of it is open (in the first stage what came of a wish does not count, for nothing is built there): write the brief and ask for the gate. After a no to a later stage only when something came into the game or its map since: until then `next` asks, once |
| `next` | `next` | none of the kinds above names the game, no card of it waits and nobody is at work on it: ask the person how it goes on, or mend the files that hold it back. Once after each answer or decision of theirs about the game, and after each thing that is new in it |

A note of the person's beside the yes to a stage stands in the `how` of `plan`, `parts`, `start` or `gate` of the next one, and after the last one in that of `next`. A ticket that a tech lead still at work has just blocked is named when it is through.

Not in `now`: anything of a stopped game but a wish and an answer; an id that an open question is about (`"<project> <id>"` in its `about`); `sort` and `build` of a game whose plan has no yes yet (then `plan`
stands there, also with tickets in the backlog: its `how` says that they are shown to the person first); a ticket that an agent of any conversation is at work on; with `paused` nothing but `save`. `tuning` and `playtest` tickets are never in `build` or `sort`. Those of the kind `sketch` count nowhere but in `sketch` and `blocked`: they are no work on the game, no yes to its plan and nothing new in it. `waits` holds what `view["waiting"]` holds, one item each.

The output without `--json` is for the conversation: the items with their `how`, then what waits for the person in one line each, then `python tools/whats_next.py --bell` as the next
step when `now` is empty. A conversation that does not run the studio is told instead to set no bell and to ask the person there.

`--bell` waits until: the run is resting and there is an item to ring for; or the time is up (`--minutes`, 110 in the cloud and 720 elsewhere; where nobody sits at the computer, Claude Code ends it after two hours and wakes the conversation as well). Then it
prints the list and that a new bell has to be set first. It works the list out anew when a file has changed, and every minute, for what comes with time alone (`drafts` and `sketch` from the idea alone). With helpers at work it rings only for keys that are not in `left`. For the same keys as last time it waits
longer and longer (at once, 1, 5, 30 minutes) and stops ringing after `MOST_RINGS`: then `status()["stuck"]` is true until the list changes. It ends quietly when the run ended or belongs to another conversation, and when the Claude Code that started it is gone (`running.window()`).

### `tools/studio_view.py`: what `build()` gives in addition

- `run`: `running.status()`.
- `questions`: the open and the answered ones, and those closed in the last 7 days, the oldest first: `{id, project, title, state, text, fields, play, about, asked, answers, said, answered, outcome, closed, seen, changed, shown}`.
  `said` is `question.in_words`. `shown` holds the texts of `show`: `[{"name": "docs/spec.md", "text": "..."}]` for open ones, `[]` else. `changed`: an open one that takes no answer any more, for one of these texts has changed.
- `wishes`: those that wait, then those with an answer of the last 7 days, the newest first: `{id, project, kind, text, title, about, state, made, answer, answered, taken, before}`. A second `take` is a newer answer: `answer` and its time `answered` are the newest, `taken` is the time of the first, and `before` holds the older ones.
- `waiting` has two more kinds. `question`: `{kind, game, title, id, text, ts, seen}`, `game` is `studio` for one about no game. `trial`: a draft of an experiment whose plan is ready, id `E-...`.
  Order: gate, question, request, trial, experiment.
- Each request gets `goes`: it is ready and the studio begins it by itself, so it is not in `waiting`. And `begun`: it was begun so.
- Each request gets `waits_for`: the ids of what its draft still waits for. A draft gets `waited_for` too: those tickets of it that were given up or replaced.
- Each experiment gets `ready`, `not_ready` (of a draft, as `requests` have them), `refused` (`{why, ts}` while the draft is the one that the game refused at the person's yes, else null; it is not ready then), `seen`, `measures` (`[{name, kind, of}]`) and `versions`: `[{"id", "tests", "values": [[name, now, then], ...]}]`.
- `worked`: `[[from, until], ...]`, when somebody was at work in the studio in the last 36 hours, the oldest first.
- `took`: how many minutes each of the last five pieces took on this computer, the newest last. Only the time in which the studio was at work counts.
- Each entry of `games` gets `album`: `[{"id", "what", "sketch", "ts", "at", "film"}]`, a picture of each step that the game has made, the newest first
  (`tools/album.py`, `<game>/.studio/album/`). `id`: `now`, a ticket, `before` (the look that an older game had when its album began) or `draft`, the
  picture that the person has chosen. A piece whose picture is missing is not in it.
- And `making`: `[{"id", "what", "stage", "since", "moved", "back", "at", "film", "same"}]`, its tickets in building, review or qa, but no sketch. `since`: when its building began, `moved`: when it came into
  this stage, `back`: `review` or `qa` when that has sent it back to its builder, else "". `at` and `film` are of the picture in its copy, "" and null while there is none that looks
  different from the game. `same`: only its film does.
- Each entry of `games` gets `picture`: the time of `<game>/.studio/look.png`, or "". And `film`: `{"moments", "across", "rate"}`, as `<game>/.studio/film.webp` says it of itself
  (`tools/godot_run.py film_in`), or null. The picture is the recording's fullest moment, and after the film the page shows it again. A later picture of the very same game leaves it there, one of a changed game takes it away. "Save the film" makes a file of it in the browser (mp4, else webm), twice through, where the browser can.
  And `chosen`: `{"name": "b", "at": its time}`, the picture that the person has chosen for how it is to look, or null.
  And `sketch`: null, or `{"ticket", "state": "making" | "there", "since", "at", "film", "alone", "assumed"}`, its first sketch (`tools/sketch.py`). `alone` is true when it was begun before the person had answered what the game is. `since`: when its ticket was written, or when it was done. `at` and `film` are of the picture in
  its copy. `assumed`: what its builder had to choose because nobody has said it, out of `Assets/ASSUMED.txt` there, five sentences at most. `numbers`: what the person has found with the sliders while they played it, `{name, words, was, now}` each. The real game begins with them, and nobody has to say yes. `late`: the names of those among them that were found after its building had begun, and that it lacks. `news` has the kind `sketch.there` while it can be played.
- `games[].tried`: `{numbers, at, seen}`, the same for the game itself, or for its sketch once the game is there and lacks them, while the person has not said whether it shall keep them. `numbers` is empty when there is nothing to ask.
- `DECISIONS` holds `question.answered` and `wish.made` too, so that the hook names them to the conversation and the page counts them as not saved.

### `dashboard/server.py`

`GET /api/studio` gives in addition `next` (`whats_next.items(view)["now"]` without `how`), `playing` (below) and `screen` (false in the cloud). Every POST has the guards of the two that are there: only
this computer, only this page (a `POST` without an `Origin` is no click), `MAX_BODY`, a JSON object. An answer is `200 {"ok": true, ...}`, `409 {"ok": false, "reason"}` when the tool refuses, `400 {"error"}` for a wrong body.

| route | body | does |
|---|---|---|
| `POST /api/answer` | `{question, answers, seen}`, and `at_once` true from the tick in the card of a plan | `question.answer`; with the yes to a plan also `running.set_plans(True)`. `outcome` comes back when the click did all there was to do and the question is closed |
| `POST /api/wish` | `{project, text, kind, title, about}`, `project` "" or "studio" for none | `wish.make`, gives `wish` |
| `POST /api/experiment` | `{project, experiment, decision, choice, reason, seen}`, decision `approve`, `decide` or `abandon` | `tools/experiment.py` with `--expect`, as `/api/request` does it |
| `POST /api/experiment` | `{project, decision, seen}`, decision `keep` or `leave`, `seen` of `tried` in `games[]` | `tools/experiment.py tried yes` or `no`: what becomes of the numbers that the person has found with the sliders in the window of their game. A yes makes an experiment of them and goes with it as far as the pick, so the studio goes on with its ticket |
| `POST /api/run` | `{do}`, `pause`, `go-on`, `plans-at-once`, `plans-ask-first`, `wishes-at-once`, `wishes-ask-first`, `awake-on`, `awake-off` or `awake-on-battery` | `running.pause`, `running.go_on`, `running.set_plans`, `running.set_wishes`, `running.set_awake` |
| `POST /api/play` | `{project, variant}`, variant "" or `E-0001/a`, or `{project, "sketch": true}` | opens the game's window on this computer (`tools/godot_run.py play`), or that of its first sketch |
| `POST /api/newer` | `{seen}`, the `id` of `newer` | `newer.bring`, and then the server lets a new one take its place |
| `POST /api/program` | `{project}` | makes a finished program out of the game, for this kind of computer (`tools/program.py make`) |
| `GET /api/picture?project=<slug>` | | `<game>/.studio/look.png`, and with `&film=1` `<game>/.studio/film.webp`, only when it is a PNG or a WebP. With `&sketch=1` those in the copy of the sketch. With `&piece=T-0001` the ones of that piece in the album, a WebP or a PNG. With `&making=T-0001` those in the copy of a ticket in building, review or qa |
| `GET /api/draft?project=<slug>&name=a` | | `<game>/docs/drafts/a.svg`, only when `drafts.problems` finds nothing, with `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox` |

`playing`: `null`, or `{"project", "variant", "sketch": true or false, "state": "starting"|"open"|"closed"|"failed", "since", "until", "said": [lines that begin with PROBLEM], "bundles": n}`. One window at a time. It stays after the window
closed, until another one opens, so that the page can ask how it was. The window lives on when the server ends, also when Claude Code ends it with everything below it. What was opened is written down (`.studio/play.json`, and `.studio/program.json` for a program that is being made), and the next server goes on with it: by the lock on the file that the tool writes into it sees whether that still runs. One that ended more than a day ago is forgotten.
`--open` opens the page in the browser. A dashboard
of this studio from before an update stays where it is, and the new one runs on the next free port. When one of the same age runs already, a second one waits and takes its place when it ends,
but not when the studio was updated meanwhile.

`program`: `null`, or `{"project", "state": "making"|"made"|"failed", "since", "until", "said": [lines], "file"}`. One at a time.

`plans`: `{"at_once", "wishes", "begun": [Q-ids]}` (`whats_next.plans`): both switches, and the open questions about a plan that the studio does not wait for.

`awake`: `{"how": "on"|"off"|"on-battery", "state": "holds"|"battery"|"cannot"|"off"|"", "asleep": null or {"from", "to"}}` (`tools/awake.py`). While a run is on and not held, a thread of the server looks every half minute whether the studio can go on without the
person: then it asks the system not to fall asleep, unless it runs on battery. That ends with the program, and no setting is changed. Also while it waits for a usage limit, for six hours at most; there the hook that waits (`keep_going.py`) holds it as well, for Claude Code ends
the server after two hours. When only the person can go on it lets go after an hour: a night costs electricity, and who answers on the page sits at this computer. `state` is empty while nothing has to be held. `asleep` is the last time that the computer slept although the
studio would have gone on, by the clocks of the system and never by a gap alone. The switch is the person's, as the one for plans: `python tools/running.py awake on | off | on-battery`, `awake.set` in the kept log, on as long as they have said nothing.

`newer`: `null`, or `{"id", "new": [headlines], "more": n}`: what a newer studio has (`tools/newer.py`). `started`: since when this server runs, by which the page knows a new one and loads itself again. `new_page`: `""`, `"starting"` while the newer server shows that it can work, or `"fails"`.

### `tools/newer.py` (`refs/studio/newer`)

The studio is made better at its public address, and whoever has it need not hear of that from somebody. Beside the server `ask()` asks that address with git's own question (`git ls-remote`) at the start and every four hours,
ten seconds at most and with no login, and fetches what is missing here into a ref that is no branch. `found()` says what that is. It goes by the commit that the address itself has named since the program began, never by the ref: any agent can write one. Both say nothing without git, a network or a repository, in a pretend studio, and when `studio.json` says
`"newer": false`.

`bring(seen)` is the person's click. It has the turn of a landing, lets git work out the whole merge before a file is touched, and writes it as a landing does. When both sides changed the same lines, when something that is not saved
is in the way, or when only a part of the history is here, it raises `Refused`: everything is as it was, and the message names the sentence for Claude. It writes `studio.updated` (from, to), and `newer` into the run.
Then the new server shows that it can work: started with `--try` it loads everything, builds the view once and ends, in half a minute at most. When it does, the old one closes its door, starts the new one on the same port (`--again`) and waits for it, so the new one ends with whoever started the old one. When it does not, the old one stays, the answer is 409, and the page says what to say to Claude; nothing that came in is taken back. As soon as somebody has mended it, seen within a minute, the new one comes by itself; one that was only too slow, or did not get the port, is tried again after ten minutes. When the new one fails after that, within a minute, the old one takes its place again and says the same.
When the computer goes off while git writes, the server puts that in order at its start (`worktree.py`, `mend`), with the tools as the last commit has them and before it loads any that may be half new.

### The guards

`/api/(gate|request|answer|wish|experiment|run|play|program|newer)` in a command, `question.py answer`, `wish.py say`, `running.py pause|go-on|plans|wishes|awake`, `newer.py bring` are the person's: C19 for the new ones, stopped for every agent as the old ones are. The conversation may run them outside of a run.
In a run the conversation also takes away no request, experiment, ticket or game, reverts no commit, changes nothing in `hooks/`, `tools/`, `dashboard/` and `.claude/`, and clicks in no
browser (`hooks/keep_going.py`). No ticket but a sketch goes to `building` before the yes to the plan, unless they let it (`tools/ticket.py`, `whats_next.may_begin`), and an answer without a choice and a word is no `--answer`.

### The page

When a run is on (`run.state` is working, resting, asking, failed or silent, or it is paused), the page is where everything is done, and no card tells the person to copy a line into Claude Code. When none is on, everything is as it was,
and one card in front says how to let the studio work by itself: `/run-studio`.

- The sky answers in one order, however the studio stands: how it stands and at what it is, or what to do where it stands still; whether something waits for them ("Nothing waits for you." is said too, and where something else comes first the number of things is marked);
  what came while they were away; and the ways to the game, to the news and to the box for their own words, where these do not stand beside it. Last come the studio's own last words with their time, cut to their beginning, and the ones before behind a button.
  It is at work, resting and waiting for them, held by them, asking in Claude Code's own window, failed or silent (and what to do: look into Claude Code), or stuck. While there is no game and no idea was sent, it asks for the first one.
- Where the parts stand (`arrange` in the page): what waits and the game on the left, the studio on the right, the story and the models below both. As long as nothing waits, "Your grove" stands on the left too, below the picture, so that neither side ends long before the other.
  In one column, as on a phone, come what waits, the game, what is new, what the studio does next, their own words, the grove and the settings, and then how the game runs and its story. As long as nothing waits, the game comes first. The parts themselves are moved, so the keys go through them as one sees them;
  those where somebody may be writing never are, one that is in use only when the hand has gone, and what is being read keeps its place in the window.
- Who comes back after half an hour or more reads in the sky what was done since they last looked, or why nothing was, and how long the studio worked in that time. The list of it, "While you were away", stands
  before "What the studio does next", and on a phone below the game, until they put it away or have been away again: then it begins where they left. The browser keeps when a hand was on the page last.
  Where a piece went into a game that has a picture, a button leads to it, "Look at the game". Of what was decided only the newest stands on the path, the rest behind a button.
- "What the studio does next": the texts of `next`, a few of them. What is `later` stands behind the rest, under a line that says so. Before them stands what is being made now, since when, and since when it is being checked, or mended because something was found.
  A line says what the last pieces took on this computer, and before the first one that it can take an hour or two.
- "Tell the studio": a box that is always there. What was sent stands below it with what became of it. A long answer is cut to its beginning, and "Show all" stands below it.
- "How the studio works with you": a line for each setting, shut, with how it stands in a few words: "Your yes to a plan", the same for what they wish in their own words, whether this computer is kept awake, and whether the browser tells them
  when there is something to play or to answer. It unfolds where it is to what it means and its button, and stays open as long as they leave it open. When the computer may fall asleep while the studio works, or messages were refused, its line says so.
  Whatever leads to a setting (`focusOn`) opens its line first. In the card of a plan a tick says the same as the first line together with the yes. "Built at once, as you said it" names what was begun so, until it is built.
- A new game: its name and what it is, in their own words.
- "Play the game" opens the window (`screen`), and afterwards asks how it was. The button, the one for a program to give away and the picture of the game are there once something of the game itself is (`built`): a ticket that is no sketch
  is done, or its files are not those of the small game in the template any more.
- Below "You are done." stands what is still to come of a new game, the three pictures and the sketch, and about when (`to_come`), only while the studio goes on.
- A question is a card on the path like the others: title, text, what is `shown` behind a fold, the fields, one button "Send". A suggested choice is marked, and never chosen beforehand. Where two fields or more have one, a button takes them all, but only where the person has said nothing yet; it chooses and sends nothing, and stands above all that there is to read. Where the decision about the first stage is among them, it says that the studio then begins. What happened lately tells an answer and the decision in it as one line. Where somebody has chosen something and can add words, it says once that the words are added to the choice.
- Two requests or more of one game that are ready stand on one card, and are one stop of the path; what is counted are the requests. Each says in the person's words what was wished, what it brings, what it replaces and which experiment it belongs to; "Read it all" unfolds the rest. One alone is folded in the same way.
  Each can be taken out, stays open then and can have its own no. One button says yes to the others: one `POST /api/request` after the other, in their order, each with the `seen` of what the card has shown. One that is refused is named with the reason, and the others hold; after an answer that is not clear nothing more is sent.
  One that is being read alone when others come stays alone until nobody has been at the page for five minutes, or it is put away.
- Choices with pictures are large, and a click on the picture chooses it. "Larger" shows one as large as the window; from there one goes on to the next and back, and chooses.
- An experiment: the plan with yes and no; the pick with "Play it" beside each version, one to choose and why.
- The game that changed last stands large on the wide side, with its film and the button that opens it: first when nothing waits for the person, else
  below what waits. "How it has grown" shows the other pictures of its album, small and with their names, and a click makes one large. While it stands
  there its card in the grove shows no picture. Above it, in a frame of its own, stands what its tickets look like that are in the making: "being made now, not checked yet", each with its title and since when. When nobody is at it any more, it says "begun, and not checked yet".
- On a card with something to play the button and the picture come first, then the first lines of the text, what is asked, and the rest. Only a plan is read before the yes to it. What was settled stands below what waits. The card of a stage shows the three parts of its brief that are written for the person, and folds "The whole record".
- The picture of the game as it is now, on its card in the grove, on the card of its gate and where the person is asked how it was to play. It is the one that qa made of the last ticket
  that landed (`tools/worktree.py land` keeps it), of a round that the stand-in played, with its time. Without one the picture that they have chosen stands there, "This is how it is to look", and without that nothing is said of it. Where a film belongs to it, that plays once as soon as it can be seen, one at a
  time, and rests on the picture; "Watch again" and "Stop" stand beside the time. Who has asked their computer for less movement starts it themselves.
- Beside a sketch that is `alone`: "Made from your idea alone. Your answers are not in it yet."
- The first sketch of a game. While it is made, the picture that they have chosen or a quiet place, "A first sketch of your game is being made", and since when. When it is there, its film stands in that place, with "Play the sketch" and
  room for what they would like to be different, right below what the studio has assumed, which goes the way of every wish (`played`, about its ticket). The sky and the news say it first of all: "You can play your game for the first time". After its window was closed the page asks once,
  there where the window stood. When the game has a picture of its own, one quiet line with the button is left, until the copy is gone.

### The skill `run-studio`

What the conversation does with each kind of item, how a good question is asked ("instead of asking"), what it does when the person types into it, and what stays theirs. The other commands and skills name it in one line where they say
that the person is asked.

## Who builds what

Each part has its own files. Nobody changes a file of another part; what is missing there goes into the answer.
