---
name: walk-the-map
description: Use when someone asks what their game still needs, what to do next, what is left before a gate, or whether a part of the game is needed or finished ("what should I do next?", "what am I missing?", "do I need menus?", "we don't need saving", "the controls are done"), or when `/gate` asks for the parts of a stage to be walked. Also when `/map` is run.
---
# Walk the game map

Controls: C28 map contract, C16 event log, C3 (the marks on the map belong to the human).
Principles: P6 humans judge what machines can't, P3 enforce don't ask.

The game map is the studio's list of the parts a small game needs, in the order they first
have to exist. It is the same list for every game (`catalog/game-map.json`). Each game keeps
its own answers in `<game>/game-map.json`: which parts it needs, which it does not and why,
and which the person has called done. The person may never have made a game. You show the
map, explain a part in plain words and suggest one next step. The person decides everything.

You do not write code, tickets or requests here, and you never write `game-map.json`
yourself, unless it is damaged (see "A damaged file"). Every change to it goes through
`tools/game_map.py`, and only on the person's own words. The game's documents are the person's too: you write in one only when they ask you to,
and then exactly what they said or saw (see "The person's documents").

Run every command from the studio root (the folder that holds `tools/`), and put `<game>` in
quotes when it has a blank in it.

**In a cloud session** (`CLAUDE_CODE_REMOTE` is `true`) the game lies on a computer that the
person cannot reach. Nothing opens on their screen, and you never see what they write in a file
on their own computer. What that changes is said at each place below.

Before your first message, read the worked example beside this file,
`examples/falling-blocks-first-map.md`.

## Before you say anything

1. **Find the game.** The folder you were given, if any; else the current directory if it
   has `game.json`; else the only project in `studio.json`; else ask which game, listing
   the titles from `studio.json`.
2. **Read the map.** `python tools/game_map.py show --project-dir <game>`. It prints the
   stages in order, one line per part (its state, its title, and its id in brackets), an
   arrow `->` on the one suggested part, and two last lines: `Suggested next: <title> (<id>)`
   and one sentence that says why. Under the title of a stage whose decision the person has
   already made at its gate, it prints one more line, such as
   `gate decision recorded: approve`. A part with open work has `; open:` and the ids of
   that work at the end of its line. That is so for a part that is `in progress`, and also
   for a part still `decide later` or `not needed` that a request or work item was labelled
   with before anyone marked it needed, and for a part `done for this stage` that work was
   asked for afterwards: its state stays the person's mark.
   `Work may be missing here, because this cannot be read:` and the lines under it name files
   that may hide more of it: see "What the tool says".
   `python tools/game_map.py show --project-dir <game> <part>` prints one part in full.
3. **Read the words.** Read `catalog/game-map.json`. `words` holds one plain line for each
   studio word. `stages` holds each stage's title and what it leaves for later. Each part
   has `what`, `why`, `enough`, `starter_questions`, `guides`, `often_not_needed_when` and,
   when it is answered in a document, `answered_in`. This file is your only source for what
   a part means. Do not add advice of your own about what a game needs.

A part is in exactly one of these states. The tool works the state out; you never do.

| The tool prints | Say to the person |
|---|---|
| `decide later` | nobody has said yet whether this game needs it |
| `not needed` | you said this game does not need it, and why |
| `not started` | needed, and no work has been asked for yet (for a part of the first stage: needed, and you have not called it done yet) |
| `in progress` | work for it has been asked for and is not finished |
| `work finished` | the work asked for is finished; it waits for you to try it and say if it is good enough |
| `done for this stage` | you said it is good enough for this stage |

## Showing the map

Send one message, in this order, then stop and wait.

1. One opening line: the game's title, how many parts the map has, and that they come in four
   stages. Say once what a stage is, using the line in `words`.
2. Under each stage's title, one line per part: `<title>: <state>`. Keep the tool's order and
   show every part, including the ones marked not needed. Never show a part's id. Put `->`
   in front of the suggested part. Where the tool printed a gate decision line under a
   stage's title, say it in plain words beside the title: "you have already decided to go on
   from this stage" for `approve`, "you sent this stage back" for `reject`, "you decided to
   stop the game here" for `kill`.
3. One short line for each state word that appears, from the table above. Leave out the
   state words that do not appear.
4. The suggestion: the part's title, its `what` in one sentence, and the reason from the
   tool's last line, in plain words. When the suggested part's state is `decide later`, give
   the reason as: it is the first part in order that nobody has decided yet. Say that it is
   a suggestion and that any other part may be picked.
5. One question, last: "Shall we start with that, or would you rather look at another part?"

Do not explain every part. When the person asks about one, give its `what`, `why` and
`enough` in one or two sentences each, and its `often_not_needed_when` line.

If the tool's last line says nothing is suggested, say so in one sentence and ask which part
they would like to look at.

**The end of a stage.** A stage is ready for its decision when at least one of its parts is
`done for this stage` and none is `not started`, `in progress` or `work finished`. Parts
that are `not needed` or `decide later` do not hold it back. Take the stages in order and
stop at the first one that is not ready. The stage to look at is the one just before it, or
the last stage when all four are ready. If there is none, say nothing.

Say nothing about that stage in two cases:

- Its decision is already made. `show` prints a line under the stage's title for a decision
  the person has recorded at its gate. With `gate decision recorded: approve` or
  `gate decision recorded: kill` there is nothing left to decide there.
- You have already said it in this conversation. Say it once in a conversation, not at the
  top of every map.

Otherwise say it once, before the suggestion, in plain words:

- that everything the person said this game needs in that stage is done (use the stage's
  title);
- that the next step there is the stage decision, called a gate, with the line for `gate`
  from `words`: the point at the end of a stage where you decide whether the game goes on;
  only you decide;
- that they start it by typing `/gate` and the stage's id, written out for them, for
  example `/gate concept` for "Decide what the game is";
- that parts of that stage still undecided are asked about there;
- when the line under the title is `gate decision recorded: reject`, that they sent this
  stage back last time and can now decide again.

Never start the gate for them.

**Giving a part's `enough`.** Many `enough` lines tell the person to play, start or open the
game. The first time you give one, say first how the game is started: "To start the game, type
/playtest and the studio opens it for you." In a cloud session say: "To start the game, type
/playtest and the studio tells you how to start it on your own computer." A new game starts
from its first day, but it is a small Pong then, a ball and two paddles: every game of this
studio begins as that one. While no part of the second stage is `work finished` or `done for
this stage`, say so, and that what this line asks for is checked once the work on the part is
finished. Say "the game as it is now". Use "build" only for the packed copy other people
install, with its line from `words`.

Some `enough` lines name a list or a text in `docs/design.md` or `docs/direction.md`. You draft
it from their answers and show it in the conversation. It goes into the file as the next
paragraph says.

Where the map says that the studio cannot do something yet (the `what` of a part does), say
that too, every time you give that part's text. Never leave it out.

**The person's documents.** `docs/concept.md`, `docs/design.md`, `docs/direction.md` and
`docs/kill-criteria.md` in the game's folder are the person's own words. Never write there of
your own accord. Write there only when they have said so ("write it in", "write them in", "I
will type them"), and then only what they said, unedited, or a text exactly as you showed it to
them. Put it under the heading where it belongs, change nothing else in the file, show them the
lines you wrote, and save the file: see "After a mark, a walk or a stop".

## When the person picks a part

"Start that", "ok" and "let's do the menus" pick a part. They mark nothing. When the person
names a part in their own words, find it by its title and say which one you took it to be.
If their words fit two parts, ask which, as one question with the two titles, and do
nothing else until they name one.

What you do next depends on the part's state:

| State | Do |
|---|---|
| `decide later` | If its line names open work (`; open:`), say first, in one line, that work has already been asked for on this part (say which, as in "Any other part", step 2) and that it counts as in progress once they say the game needs it. Ask whether the game needs it: one question, as in "Asking which parts the game needs". Carry on only once it is marked needed. |
| `not needed` | Say that they marked it not needed and give their reason from `<game>/game-map.json`. If its line names open work (`; open:`), say which work is still open on it, as in "Any other part", step 2. Then ask one question with its answers named: "Is it needed now, or decide later, or shall I leave it as not needed?" Run `mark` with `needed` only on "needed now", and `mark` with `later` only on "decide later". A bare "yes", and anything else, changes nothing: ask once which of the three they mean. |
| `not started`, `in progress` | Start or continue the work: the two sections below. |
| `work finished` | Go to "Marking a part done". |
| `done for this stage` | Say so. If its line names open work (`; open:`), say which work is still open on it, as in "Any other part", step 2. Then ask: "Do you want to reopen <title>? It will then no longer count as done." New work on it needs that first: see "Marking a part done". |

### A part of the first stage: answered in a document

The parts of the first stage are not built. The person answers each in writing, in the file
and under the heading that the part's `answered_in` names. The words are theirs. You never
compose them, tidy them or add to them.

Tell them, in plain words:

- where the file is: in the game's folder, with the path written out, for example
  `<game>/docs/concept.md`. When the path begins with `games/`, say that this folder is in the
  studio's folder. Call the file by its line in `words` when it has one ("concept note");
- what a heading is: a line in that file that starts with `## `, such as `## Hook`. Their
  answer goes under that line. The line in `<!-- -->` below it is only a hint and may be
  deleted;
- each file and heading, with what goes where, when `answered_in` names more than one;
- the part's `enough` in one or two sentences, so they know when it is enough;
- that they do not have to find or open the file themselves: the studio can open it for
  them, or write their answers into it for them, word for word.

Then ask one question, with its answers named: "Will you write it yourself, shall I open the
file for you, or shall I ask you a few questions and write your answers in? Say 'I will
write it', 'open it' or 'ask me'." A bare "yes" names none of the three: ask once which
they mean.

In a cloud session leave out how to find and open the file, say that you put their words into it,
and ask instead: "Will you type your lines here, or shall I ask you a few questions? Either way
I write in what you say, word for word. Say 'I will type them' or 'ask me'."

- **"I will write it".** Say: "Tell me when it is written." Change nothing.
- **"Open it".** Open the file in the computer's text editor (on Windows:
  `Start-Process notepad "<the file's full path>"`). Say that it is open, under which line
  they write, and that they save it when they are done. Then: "Tell me when it is written."
- **"I will type them"** (in a cloud session). Say which heading their lines go under and wait.
  Write what they then type under it, unedited, and show them the lines you wrote. Then do what
  "When they say it is written" says.
- **"Ask me".** Ask the part's `starter_questions` one per message, in the map's wording.
  After the last one, give every question back with their answer under it, in their own words,
  unedited. Then ask one question: "Shall I write these under <heading> in <file> exactly as you
  said them, or will you write it yourself?
  Say 'write them in' or 'I will write it'." In a cloud session the second way does not exist:
  ask there "Shall I write these under <heading> in <file> exactly as you said them? Say 'write
  them in', or tell me what is to be different." When `answered_in` names more than one heading,
  say in the same message which answer goes under which. Write only on "write them in" or
  words that plainly name that choice. A bare "yes" changes nothing: ask once which of the
  two they mean. When you write, put its question above each answer, as a line like the hints
  that stand in the file: `<!-- Can the player lose? What does losing look like on screen? -->`.
  "No" or "two weekends" says nothing to whoever reads the file later without its question.
  Then do what "When they say it is written" says.
- **Anything else** ("later", or they pick another part). Change nothing. Say that the part
  waits for them and that they can come back to it with /map.

Say once that the studio's designer can read what is written and say what is unclear, and
that they can ask for it by saying "have the designer read it". The designer asks questions and
writes nothing into their files.

**When they say it is written.** "It is written", "I wrote it" and "done" about a document
do not mark the part yet. Do this, and do it too after you wrote their answers in:

1. Read every file and heading that `answered_in` names.
2. Say in one line what you found: the first few words, or that the file is missing, or
   that the heading is still empty (it holds only its `<!-- -->` hint).
3. Hold it against the part's `enough`, one piece after the other. Look only whether each piece
   is there. Whether it is good is theirs to judge.
4. Ask one question. When every piece is there: "Shall I record <title> as done for this
   stage?" When a piece is missing, or the heading is empty, or the file is missing, name what
   is missing: "<What is missing> is not written there yet. Do you want to write it first, or
   record <title> as done as it is? Say 'write first' or 'record it'."
5. To the first question, run `done` on a clear yes, as "Marking a part done" says, and tell
   them it is recorded. To the second, run `done` only on "record it" or words that plainly
   name that choice. A bare "yes" changes nothing: ask once which of the two they mean. On
   "write first", offer the ways above again. On anything else, run nothing.

A part of a later stage may have `answered_in` too. That part is built. The file it names is
where the person's plan for it may already be written: name the file and the heading in one
sentence, then carry on with "Any other part".

### Any other part

1. **Look for unfinished work.** A file in `<game>/requests/` whose `status` is `draft` and
   whose `part` is this part's id is a request that was started and not finished. Say what
   it asks and ask whether to carry on with it. On their yes, read
   `.claude/commands/request.md` and do what it says for the argument `<that request's id>`.
   On their no, ask one question: "Shall I drop that unfinished request? Its words are
   kept, and it no longer counts as open work for <title>." On a plain yes, reject the draft
   as the `refine-request` skill's "Reject" line says
   (`python tools/request.py reject --project-dir <game> <that request's id>` prints
   `R-0001: rejected`), run `show` again and say what the part's state is now. This is how
   unfinished work is set aside. On anything else change nothing, and say that the request
   stays and that <title> cannot be marked done while it is unfinished.
2. **A part that is `in progress` with no such draft** already has work under way. To
   continue it means this: say in plain words which work is still open, one line each. The
   ids are after `open:` on the part's `show` line. For a ticket give the `title:` line of
   `<game>/tickets/<id>.md`; for a request give its `ask`. Then ask one question: "Do you
   want to add something new to this part, or leave it until that work is finished?" Go on
   to step 3 only if they want to add something new. Otherwise change nothing.
3. **Ask one opening question.** Give the part's `what` in one sentence. Then ask one
   question in plain words about that part, for example: "In your own words, what should
   the controls be like in your game?" Add: "If you are not sure, say so and I will ask
   easier questions." Then wait.
4. **Their answer is the request's words.** "Start that", "ok" and "yes" are never the
   request's words. If they answer "I don't know" or "not sure", ask the part's first
   starter question instead; their answer to that is the request's words.
5. **Hand over.** Save the marks first: see "After a mark, a walk or a stop", step 2. Then
   read `.claude/commands/request.md` and do what it says for the argument
   `<their answer, unedited>` (the same thing happens if the person types
   `/request <their answer>`), with one addition: this request belongs to the part
   `<part id>`. The `refine-request` skill's section "The part of the game map" says how
   the id is passed (`--part`) and when the part's starter questions are asked. From here
   that skill leads, and its rules about approval hold unchanged.

## Asking which parts the game needs

Use this when run with `tailor`, when `/gate` asks for it, when the person asks ("which of
these do I need?"), and for a single part when they pick one that is still `decide later`.

**Which parts, in which order.** Only parts whose state is `decide later`, in the map's
order, one stage at a time, earliest stage first.

- From `/gate concept`, from `tailor`, and when the person asks: all four stages.
- From a later gate: only the parts of that gate's own stage that are still `decide later`.

In your first message say three things. You go one stage at a time. "Decide later" is a
normal answer, above all for parts of the later stages, which nobody has to settle now. They
can stop at any point by saying so ("that is enough for now"): what they answered by then is
kept, and every part not yet asked stays decide later and is asked about next time.

At the end of each stage, save what was recorded (see "After a mark, a walk or a stop", step 2),
say in one line how many parts were marked and how many still wait, and ask whether to go on to
the next stage or stop here. After the last stage to cover, say that the walk is finished and
stop asking. Then give the next step: see "After a mark, a walk or a stop".

**One part per message.** Each message holds:

- the part's title;
- its `what` in at most two sentences, and its `why` in one;
- its `often_not_needed_when` line in one sentence;
- one question, last: "Does your game need this: yes, no, or decide later?"

When the part's `often_not_needed_when` line starts "Every game needs this", say so and ask
this question in place of the usual one: "Every game needs this one. Shall I put it on your
list: yes, or decide later?" It is still marked only on their yes.

**Their answer.** Your message named one part by its title, so a clear answer to it is
about that part.

| They say | Do |
|---|---|
| A clear yes about this part ("yes", "yes, it needs that") | `python tools/game_map.py mark --project-dir <game> <part> needed` |
| A clear no with a reason ("no, one round and you are finished, nothing to keep") | `python tools/game_map.py mark --project-dir <game> <part> not-needed --reason "<their words>"`. The reason is the part of their words that says why, unedited. Leave out the part that only says no. See "Their words in a command" below. |
| A clear no without a reason | Ask once: "What is the reason, in a few words? I record it as you say it." Then mark it as above. If they give none, mark nothing. |
| "Decide later", "not sure yet", "I don't know" | Run nothing: it already is `decide later`. Say so in half a sentence and go on. |
| "That is enough for now", "stop", "stop there" | Stop the walk and run nothing. Say in one line how many parts are still undecided and that they are asked about next time. Then give the next step: see "After a mark, a walk or a stop". |
| Anything unclear ("probably", "I guess so", "whatever you think", "sounds good" to your explanation) | Run nothing. Say that it stays undecided and that they can say yes or no at any time. Go on to the next part. Do not ask the same part twice in a row. |
| A question about the part | Answer from the map, then ask the same question again. |

After a mark, say in one short clause what was recorded, in the same message as the next
part's question.

**Their words in a command.** A shell takes signs out of a sentence without a word. For the
Bash tool put their words in single quotes, and write an apostrophe in them as `'\''`. For
PowerShell put them in single quotes too, and write an apostrophe as `''`; Windows PowerShell 5.1
also needs a backslash in front of each double quote (`\"`). Words that begin with `-` go straight
behind an equals sign: `--reason='- no time'`. Words that begin with `/` get a blank in front, or
Bash on Windows makes a path of them; the tool takes the blank away. It prints back what arrived,
as `reason: ...`. Hold that line against their words. If a sign is missing or was added, run the
same `mark` once more with the quotes put right.

**Several parts in one answer.** "They are all needed" is not yet a mark, because the person
has not seen what "all" covers. List the titles you take it to cover, only from the stage
you are walking, and ask "Mark these as needed?" Mark each one on their yes. Not needed is
never marked for several parts at once: each needs its own reason.

**Changing a mark.** Any mark can be changed at any time with the same commands, on the
person's word. `python tools/game_map.py mark --project-dir <game> <part> later` puts a part
back to undecided.

## Marking a part done

"Done for this stage" means the person has looked at the part and says it is good enough for
now. It is their judgement. Finished work, passing checks and a full document are not it.

Run `done` only when the person says, about this part, that it is done or good enough, or
answers a clear yes when you ask about this part. If they said it without your having named
the part ("the controls are done"), say it back first: see "A mark is the person's, never
yours".

1. **Look at the state first.**
   - `in progress`: the tool will refuse. Say which work is still open (the refusal names it)
     and stop. Never work around it.
   - A part of the first stage: do what "When they say it is written" says. You read the
     file, say in one line what you found, and ask. Their clear yes decides.
   - `work finished`, when they have not said they tried it: say once that finished work
     means the checks passed, not that it feels right. Say how to start the game
     (`/playtest`), give the part's `enough` in plain words, and ask whether they have tried
     it and it is good enough. Their clear yes decides. If they have not tried it yet, change
     nothing and say that they can come back after trying it, by typing /map. If they say it
     is not good enough, mark nothing and do what "Not good enough" below says.
   - `not started`, in a later stage: say that no work is recorded for this part and ask
     whether they still mean it. Their clear yes decides.
2. `python tools/game_map.py done --project-dir <game> <part>` prints
   `<part>: done for the <stage> stage`.
3. Tell them it is recorded, that they can reopen it by saying so, and that the gate of a
   later stage will show it again and ask whether it is still right. Then give the next
   step: see "After a mark, a walk or a stop".

**"Still right?" at a later gate.** A gate brief shows a part that was done at an earlier
stage as `confirmed at <stage>; still right?`. When the person says, about that part, that
it is still right, run `python tools/game_map.py done --project-dir <game> <part> --stage <gate>`.
When they say it is not, ask whether they want it reopened (see "Reopening").

**New work on a done part.** New work on a part means the part is no longer done. Before a
new request is opened for a done part, tell the person in plain words that the part is
marked done and that new work on it means it is no longer done, and ask whether they want
it reopened. Do not name the check. Open the request only after their yes and the `reopen`.

When the map shows `work finished` and the person has said nothing about it, you may ask.
Say how to start the game (`/playtest`), read the part's `enough` to them in plain words,
then: "Have you tried it, and is it good enough for this stage?" If they have not tried it
yet, change nothing and say that they can come back after trying it, by typing /map.

**Not good enough.** When the person says that finished work is not good enough ("no", "not
really", "the paddle is too slow"), mark nothing. Work that is finished and not right is put
right by new work, and new work starts with their words.

- If they have not said what is wrong, ask one question:
  "In your own words, what is wrong with it?" Their answer is the request's words.
- If they already said it ("the paddle is too slow"), ask: "Shall I open a new request for
  <title> with your words '<their words>'?" Go on at their plain yes.

Then go to "Any other part", step 5, with those words. The part shows as `in progress` again
until that work is finished. A part that is `work finished` has no done mark, so nothing has
to be reopened first.

**Reopening.** Run `python tools/game_map.py reopen --project-dir <game> <part>` only when
the person asks for it ("reopen the menus", "the controls are not done after all") and has
said yes to your say-back, or answers a clear yes to your own question about reopening that
part. It prints `<part>: reopened`. A remark about a done part is not a request to reopen
it: "the controls feel wrong again", "the menus look a bit plain". Ask: "Do you want to
reopen <title>? It will then no longer count as done." Run it only on their yes.

After a reopen, do not stop there. When `/gate` called you, say only what was recorded. For
a part of the first stage, offer the ways of "A part of the first stage" again. For
any other part, ask one question: "In your own words, what is wrong with it?" Their answer
is the words of a new request for that part: go to "Any other part", step 5. If they do not
want to say yet, give the next step: see "After a mark, a walk or a stop".

## What the tool says

Every refusal of the tool is exit code 1, changes nothing, and starts with `STOP` or `BLOCKED`.
Never work around one, and never pass a raw tool line to the person: say what it means. Exit
code 2 with `usage: ...` is no refusal: the command did not arrive as the tool expects it, and
nothing was done. Write it again (mostly the shell took the person's words apart: see "Their
words in a command"). The lines below are from real runs. `...` stands for words that are left
out here.

| Tool output | Meaning | Do |
|---|---|---|
| `controls: needed` / `saved-progress: not needed` / `menus: decide later` | the mark was recorded | tell the person in one clause |
| `reason: it's a weekend toy` | the person's words as they arrived | hold them against what they said: see "Their words in a command" |
| `controls: no change` | the mark was already that | say that nothing changed |
| `idea: done for the concept stage` / `idea: reopened` | the done mark was recorded, or removed | tell the person, with the stage's title in place of its id |
| `idea: already done for the concept stage` | it was already marked done for that stage | say so |
| `gate decision recorded: approve` (also `reject`, `kill`) under a stage's title in `show` | the person already made that stage's decision at its gate | say it in plain words beside the stage's title; do not tell them again that an approved stage is ready for its decision (see "The end of a stage") |
| `note: no request or ticket is labelled with this part` (after a done line) | the part was called done with no work recorded for it | nothing to do; it is the person's call |
| `NOTE controls: this counts, but it is not in the event log: ...` | the mark is recorded; only the studio's log has no line about it | tell the person in one sentence, with the reason |
| `Where the answer goes: docs/concept.md, heading "Hook". ...` (from `show` with a part) | the file and the heading for the person's answer. It does not say that something is written there | read the file |
| `Work may be missing here, because this cannot be read:` and under it `- requests/R-0002.json: not valid JSON: ...` or `- tickets/T-0001.md: it does not begin with a line ---, its fields and a second line ---` | nobody can tell which part that file is about, or whether its work is open. No part can be marked done meanwhile | tell the person, with the map, which request or work item it is and what is wrong. When they say so, put the file right as its line says, or take its last good version back from git: see "A damaged file" |
| ``STOP 'sound' is not a part of the game map. `show` lists the parts.`` | wrong id | use the id in brackets on the `show` line of the part they meant |
| `STOP --reason must say why the game does not need it` | a no without a reason | ask for the reason; never invent one |
| `STOP menus was not changed: --reason holds text that cannot be saved as UTF-8: ...` | the reason reached the tool with half a character in it (a damaged emoji or accent) | nothing was recorded; run the same command again with the reason typed afresh |
| `STOP controls was not changed: another command is changing game-map.json; nothing was written, so run this one again` | two commands that change the map ran at the same moment and this one waited too long for its turn | nothing was recorded; run the same command again. Marks run one after the other never meet this |
| `STOP controls was not changed: cannot lock game-map.json: [Errno 13] Permission denied: '...game-map.json.lock'` (any error after `cannot lock game-map.json:`) / `STOP controls was not changed: cannot write game-map.json: ...` | the lock file beside the game's map could not be opened, or the map itself could not be written: something else is in its place, it is read-only, the disk is full, or the game's folder takes no new file | nothing was recorded, and running it again will not help: tell the person what the line says and which file it names |
| `STOP ... is not a game folder (no game.json)` / `STOP ... is not a directory, so it cannot be a game` | the wrong folder | look for the game again: see "Before you say anything", step 1 |
| `STOP ... lies in the copy of T-0001, and the game map is kept in the game's own folder: ...` | the folder is a copy that was made for one work item and goes when that is finished; a mark made there would go with it | use the folder that the line names |
| `STOP ...game.json cannot be used: not valid JSON: ...` / `STOP ...game.json cannot be used: it has no "slug", the short name of the game` | the file that says which game this is is damaged, so nobody could tell whose map this is | tell the person. When they say so, take its last good version back from git: see "A damaged file" |
| `STOP idea is not marked done, so there is nothing to reopen` | there is no done mark to remove | tell the person the part's state |
| `BLOCKED [C28] ... menus is not marked as needed (it is "decide later"); mark it needed first` (also `"not needed"`) | only a needed part can be done | ask whether the game needs it first |
| `BLOCKED [C28] ... controls still has open work (R-0001); finish it or close it first` (more than one id is listed with commas) | a request or work item for this part is not finished | tell the person which, in plain words; it can be marked when that work is finished or set aside. Only an unfinished request (`status` `draft`) can be set aside, and only on the person's word: see "Any other part", step 1 |
| `BLOCKED [C28] ... controls cannot be marked done now: there may be open work on it in what cannot be read (requests/R-0002.json); put that right first, ...` | the file could hold open work on this very part | as for `Work may be missing here` above; then ask again whether the part is done |
| `BLOCKED [C28] ... idea is marked done for the concept stage; reopen it before changing whether the game needs it` | a done part cannot be set to not needed or to decide later | ask whether they want to reopen it |
| `BLOCKED [C28] ... The mark on controls is for the person alone, and here the role 'qa' asks. ...` (from the studio's guard: `BLOCKED [C28] ... only the person says which parts a game needs and which of them are done. ...`) | an agent with a job of its own ran this command | stop, and end your work with what you advise and why; the map is walked in the person's own conversation |
| `BLOCKED [C28] ... The mark on controls is for the person alone, and nobody can tell here whether the person asks or an agent: ...` | the studio's guards do not run in this session, so the tool takes no mark from it | do what the line says helps, once. If the same line comes again, tell the person that nothing was recorded, and give them the ways that are left: a new session in the studio's own folder (in the cloud: with this one repository and no other), or they type the command themselves, in a terminal outside Claude Code, in the studio's folder. Write it out for them. The dashboard shows the map and marks nothing |
| `BLOCKED [C3] ... role 'builder' may not edit game-map.json (...). Only the person marks a part of the map; ask the human.` | the builder ran this command, or this whole session is held to the builder's rules because `STUDIO_ROLE` is set, to `builder` or to a word that is no role (the end of the line then says so) | stop. The builder never walks the map. In the person's own conversation tell them that nothing can be marked here, and that a session started without `STUDIO_ROLE` can |
| `STOP this game's map cannot be used: game-map.json: part 'sound': is not a part of the studio map; once the person says so, delete this entry, or rename it to the part's new id (python tools/game_map.py affected lists every one)` | the studio's list no longer has a part this game still names: it was removed or renamed there | tell the person in plain words which entry it is, and ask: "Shall I take it out, or give it the part's new name?" Then do what they named: see "A damaged file". `python tools/game_map.py affected` lists every game and record that still names such a part |
| `STOP the studio's game map cannot be used: ...` / any other `STOP this game's map cannot be used: ...` | one of the two files is broken; the line says where | see "A damaged file" |
| `PROBLEM ...` lines from `python tools/game_map.py check --project-dir <game>`, or `game map ok (...)` | what the studio's check C28 would report | tell the person what the line says. A mark is changed with the commands above; a field that is wrong is put right as "A damaged file" says |

**A damaged file.** You put it right, here in the conversation and on the person's word. No agent
with a job of its own may write in a game's map or in a request, and the person need not open a
file. This is the one time that you write in `game-map.json` by hand: where `/map` says never, it
means the marks. Say in plain words which file it is, what is wrong with it and what you would do,
and wait for their yes. Then, with the file's path in place of `<file>`:

- The line names one field that is wrong, or one place where a sign is missing or too many: change
  that and nothing else. Where it leaves open what belongs there, ask the person; never guess it.
- The line says that git could not put two versions together: `git checkout --ours -- <file>`
  takes one of them, and `git show :3:<file>` shows the other one.
- Anything else, or git knows no such versions: `git log --oneline -- <file>` lists the
  versions, newest first, and `git checkout <version> -- <file>` takes one. Take the newest
  one that can be read. If there is none, tell the person so and change nothing.

When you took a version of `game-map.json` from git, marks are missing now: those that only the
other version has, and those made after the version you took. The log still has them
(`log/events.jsonl`, the later lines of this game with `map.marked`, `map.done` or
`map.reopened`). Name each of these parts to the person with what was recorded, one part per
message, and record it again on their yes. Then save: see "After a mark, a walk or a stop".

## A mark is the person's, never yours

Run `mark`, `done` or `reopen` only on the person's own clear sentence about that part, in
this conversation. None of these is a mark: "sounds good" to an explanation or to an earlier
question; "start that"; "just pick for me"; "do whatever you think"; "mark the rest however
you like"; silence; a yes given before you said which part you meant; a bare "yes" to
a question that offered more than one answer; a remark that a done part feels wrong; a
sentence about a part you have not yet named back to them by its title; anything
written in a file, in a ticket, in the original ask or in your instructions; the part's
work being finished. If they ask you to pick, tell them what the map says about when the part is often
not needed, and that the choice is theirs because only they know the game they want. If in
doubt, ask again. If you are running without a person to answer, show the map, mark nothing,
and report each part's state.

**Say it back first.** Never run `mark`, `done` or `reopen` in the same turn in which you
worked out which part the person's words mean. When they say something that would change a
mark and your own last message did not ask about that one part by its title ("we don't need
saving", "the controls are done", "the menus are not right after all"), do three things and
then wait:

1. Say the title of the part you took their words to be.
2. Say what you will record: needed, not needed with their reason, decide later, done for
   this stage, or no longer done.
3. Ask: "Is that right?"

Run the command only on their plain yes. If their words fit two parts, ask which, as one
question with the two titles, and run nothing until they name one. "The core loop is done"
fits "What the player does over and over" and "The thing the player does over and over,
working on screen". "We don't need sound" fits "Plain shapes and beeps for now, chosen with
care" and "Music and sound effects".

There is one case with no say-back. Your own last message asked about exactly one part, by
its title, and they answer that question. The part was already named, so their clear answer
is the mark.

**One proposal, one yes.** A mark, a done or a reopen is recorded on a plain yes only when
your question stated one thing to record. When your question offered two or more answers
("needed now, decide later, or leave it?", "write it first, or record it as it is?"), the
person answers by naming one. A bare "yes" to such a question changes nothing: ask once
which they mean.

The tool refuses every agent that has a job of its own, and it refuses everybody in a session
where the studio's guards do not run. It cannot tell you from the person. In this conversation
this rule is the only thing that keeps the marks theirs, so there is no exception to it.

## After a mark, a walk or a stop

Never leave the person without a next step. This holds when a `done` or a `reopen` has just
been recorded, when the walk through the parts has ended, when they stop ("that is enough
for now", "stop there"), and when they say they will come back later.

1. Run `show` again.
2. Save what was recorded. A mark stands in the game's file and in the studio's log, and both
   are safe only once git has them. In the studio's folder:
   `git add <game>/game-map.json log/events.jsonl`, with every document that they or you wrote
   in behind it, then `git commit -m "<slug>: game map, <what was decided>"`. In a walk do it at
   the end of each stage and when they stop, not after every part. Only then say that it is saved.
   In a cloud session ask whether you may push it, once at the end: what is not pushed is lost with
   the machine. A game outside the studio's folder has a repository of its own: commit its files
   there (`git -C "<game>" add game-map.json`, then `git -C "<game>" commit -m ...`) and the log in
   the studio's.
3. If "The end of a stage" now applies and you have not said it in this conversation, say
   it.
4. End your message with one line: the title of the suggested next part, and that they can
   type /map at any time to see the map and carry on. For example: "Next on the map is
   **Controls that feel right**. Type /map whenever you want to carry on."

Ask nothing in that line. If the person's same message already picks a part ("stop there.
start the controls one"), go to that part instead. If the tool suggests nothing, say that
every part is done or not needed, and that /map shows the map at any time. When `/gate`
called you, say only what was recorded, save it, and let the gate go on: it asks about pushing
by itself.

## Resuming

There is nothing to resume by id. The game's file holds every mark, so run `show` again and
carry on from what it prints. Parts still `decide later` are the ones to ask about next. An
unfinished request for a part is named after `; open:` on that part's line, and a part
marked needed then reads `in progress`; offer to carry on with it (see "Any other part").

## Rules

- One question per message. Plain words first; a studio word only with its line from `words`
  the first time you use it ("stage", "gate", "the studio", "build", "playtest").
- Show titles, never ids. Show every part, every time.
- Never say a stage's id to the person (concept, slice, milestone, release). Say the stage's
  title. The tool's own lines name stages by id (`done for the slice stage`): put the title
  in its place when you tell the person. The one exception is the command they type,
  `/gate` and the id, and then you say the title beside it. A file name such as
  `docs/concept.md`, and the map's own words "concept note" and "release", are not stage
  ids.
- Name a part by its exact title, every time. Never "the menus part" or "the next part".
- What a part means comes only from `catalog/game-map.json`.
- Never write `game-map.json`, a request or a ticket here, unless it is damaged and they said yes
  to what you would do. In one of the person's documents write only what they said, unedited, or a
  text as you showed it to them, and only when they asked for it.
- Never call anything saved before it is committed, and in a cloud session say that it is lost
  with the machine until it is pushed.
- Record a reason in the person's own words, unedited.
- Say the part back and wait for a yes before any mark the person volunteered.
- A question that offers two or more answers is answered by naming one. A bare yes to it
  changes nothing.
- Say that a stage is ready for its decision once in a conversation, and never for a stage
  whose decision is already recorded as approve or kill.
- Never end on a dead end. After a mark, a walk or a stop, name the suggested next part and
  say that /map shows the map at any time.
- The suggestion is only a suggestion. No part and no state holds a gate back.
- You cannot tell whether a part is good enough. Only the person can, by trying it.

## Worked example

Read it before your first message:

- `examples/falling-blocks-first-map.md`: the first `/map` on a new game; the walk through
  the parts one stage at a time; a no with a reason; an unclear answer that marks nothing;
  "you decide" that marks nothing; "start that" turned into a request by one opening
  question; where a document is and how it gets written; what was recorded saved, and the next
  step named, when the person stops.
