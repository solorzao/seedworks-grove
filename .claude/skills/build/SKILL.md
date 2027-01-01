---
description: Build tickets from beginning to end, with failing tests, code, review, QA's yes and the landing in the game (C12, C5, C6, C14, C21; P2, P4)
argument-hint: <game folder> [T-0001 ...]
---
Build: $ARGUMENTS

Ask the person nothing between the steps: they hear from you when it is done, or when only they can decide something. You write no code and no tests yourself (P2).

`<game>` is the game's own folder, such as `games/<slug>`; ticket and copy commands take that one. `<copy>` is the same game in the ticket's copy, which step 2 prints.

When an agent could write no file at all, and no line with `BLOCKED` says why: tell the person that `auto mode on` or `accept edits on` has to stand at the bottom of their window (Shift and Tab together change it; in the app it is "Auto" or "Accept edits", under the box they type in), and begin the step again.

## Which tickets
- `python tools/ticket.py list --project-dir <game>` shows them. No ticket named means every ticket in `ready`, and before them those that an earlier run has left in `building`, `review` or `qa`; when there are none of these, every one in `backlog`. The list does not show the kind, the ticket's file does.
- One that was left, and that this conversation has not worked on itself, may be in the hands of another one: `.studio/sessions/` holds a file for each session, with the time of its last shell command (yours is `CLAUDE_CODE_SESSION_ID`). When another one is less than half an hour old, leave the ticket out, and say that `/build <game> T-0001` takes it up all the same.
- In `backlog`: the `tech-lead` agent goes through it first and moves it to `ready`. In `blocked`: it waits for the person ("At a no"), and one marked as given up is left out.
- `kind: playtest` is the person's own work and does not count here: offer `/playtest <game>` in the report.
- `kind: sketch` goes the short way: "A sketch" below.
- `kind: tuning` needs no copy and no builder: the `qa` agent applies the pick in `<game>` ("Applying an experiment's pick" in its file). Until you have committed what that wrote, verify and land nothing else of this game.
- Tickets that do not change the same files of the game are built at the same time, each in its own copy by its own agents: start them all in one message. The tech lead's answer says which these are; else compare what they ask for. Never two that change the rules of the game, except places that are files of their own. In doubt, one after the other.
- Tickets that have to wait for each other go in a line, three at most at the same time: "In a line" below.

## In a line
T-0002 has to wait for T-0001, and T-0003 for T-0002. Start in one message what one moment allows:

| The moment | What begins |
|---|---|
| The tests of T-0001 are saved | its `builder`. And `python tools/worktree.py create --project-dir <game> T-0002 --after T-0001`, T-0002 to `building`, commit that, its `qa` agent (step 3) |
| The tests of T-0002 are saved | the same for the tests of T-0003 (`--after T-0002`). When T-0001 is handed over: `python tools/worktree.py update --project-dir <game> T-0002`, then the `builder` of T-0002 |
| The `builder` of T-0001 has saved `the rules are green` | when T-0002 has its tests and files of its own: `update` of T-0002, then its `builder` |
| T-0001 is handed over | its step 5. And once the tests of T-0002 are saved: `update` of T-0002, then its `builder` |
| T-0002 is handed over before T-0001 has landed | at once `update` of T-0002 and its step 5, also after a no to T-0001. The reviewer gets the branch of T-0001 (`ticket/<slug>-T-0001`), and QA is told that `verify` waits. Once the tests of T-0003 are saved: `update` of T-0003, then its `builder` |
| T-0001 has landed | the tests of T-0004 (`--after T-0003`). And `update` of T-0002, once it is handed over and nobody is looking at it. Was it looked at already, a `reviewer` agent reads only what the answer of `update` names, and a `qa` agent looks at what came in and says yes. Else its step 5 |
| A no to T-0001 | its `builder` ("At a no"). Agents of the others that are at work go on. The `builder` of T-0002 does not begin until the rules are green again, or T-0001 is handed over |

- No `builder` begins before that `update`: it brings the code that the tests stand on, and runs those of the rules, which nobody has seen fail until then. When some pass already, or the build lacks a name that is not the ticket's to add, a `qa` agent looks at them first. What it says nobody has looked at, such as the boot tests, you tell the `qa` agent of step 5.
- When it leaves places to solve, whoever it names solves them, and then it runs once more. When something is not saved because an agent was cut off, a fresh one of the same kind goes on with that and saves it first.
- T-0001 is blocked: T-0002 and T-0003 wait with it. Given up: `update` of T-0002 says what to do, and T-0003 goes on when T-0002 has landed.

## When the person is away
They have said so, for instance that they sleep. Until the report nobody answers you, so ask nothing and wait for nothing.
- In a run (`/run-studio`) this holds always. What only they can decide goes onto the page at once: see "Instead of asking" there. There is no report: the page shows what was built, and what it cannot show, such as a change that you have put aside, goes into a question.
- In the cloud begin with `python tools/carry.py fetch`, for they may have decided something at home since this session was opened, and end every ticket, landed or blocked, and every sketch, with `python tools/carry.py push`. For that, and to install what is missing, their word beforehand is the yes. Without it push nothing, and say so in the report. When something could not go to its place on GitHub, it lies there beside it: go on, and put it into the report.
- Go on until no ticket is left that can go on without them: when `ready` is empty, with those in `backlog`.
- What only they can decide costs one ticket and not the night, and so does a tool that refuses a second time. Move the ticket to `blocked` and commit it as after the third no ("At a no"), with the question and what you suggest, in words that they understand in the morning without this conversation. Then take the next one that does not need this one.
- What is in the way of every ticket blocks none of them. A change that nobody can explain: put it aside with `git stash push -u -- <its path>`, name it in the report, and go on with the same ticket. Something that is missing and cannot be had, such as .NET: the night ends there, with the report.
- What is theirs stays theirs: no gate, no yes to a request, an experiment or a changed spec, no `--without-godot`.

## What you commit
What an agent writes in `<game>` it names in its answer, and you commit exactly these files before anything else goes on:
- The tech lead's: `git add <game>/tickets/T-0001.md <game>/docs/spec.md log/events.jsonl`, then `git commit -m "<slug>: T-0001, <what is new>"`. When it has split a ticket of a request, both tickets and `<game>/requests/R-0001.json`, which lists them.
- A pick that QA has applied: `git add <game>/Assets/tuning.json <game>/tests/expected.json <game>/tests/tapes/sample.json <game>/experiments/E-0001.json <game>/tickets/T-0001.md log/events.jsonl`, then `git commit -m "<slug>: T-0001, the pick of E-0001"`.

**When the ticket or the spec changes while the ticket has its copy**, the agents still read the old one there. So before the next one begins, commit the change and bring it into the copy: `python tools/worktree.py update --project-dir <game> T-0001`.

When a tool refuses because something is not committed: commit what the studio itself wrote (tickets, spec, requests, experiments, map, briefs, critiques, `log/`) or the person's own documents, and say so in the report. A change whose origin you do not know, above all of tests, tools or hooks, may come from a program that a builder has run: commit none of it, stop and ask.

## The steps
Hand each agent `<game>`, `<copy>`, the ticket's id and what you want from it now; for a bug also the path of its bundle in `<game>`; in a later round the exact output that sent the work back; never what another agent thinks of its own work.
A message to an agent at work throws away what it is just writing, often a whole file. Send one only when the work in hand would be wrong without it: the rest goes into the ticket, or to the next agent.
When it has ended, go by what is there, not only by its answer: `python tools/worktree.py list --project-dir <game>` shows the ticket's stage and whether all in its copy is saved.

1. The ticket is in `ready` and committed, and Godot is there (the first lines of this session say it, and `python tools/setup_computer.py`): without Godot the checks end in `RESULT: INCOMPLETE`, and no ticket gets through. If it is missing, tell the person what that tool says, and get it with their yes.
2. The copy: `python tools/worktree.py create --project-dir <game> T-0001`, then `python tools/ticket.py move --project-dir <game> T-0001 building`.
3. The tests: the `qa` agent writes them ("Before the builder" in its file). When it says that the game does this already, or that a criterion cannot be understood: the `tech-lead` agent with QA's words, then this step again. A ticket in `ready` whose tests are saved already got them while the person read the plan: it goes to `building`, and on to step 4. When its `Evidence` in `<copy>` says that the game grows out of its sketch, a test of what the sketch does already passes at once, and that is right. When the `Evidence` begins with what every new game has, and the game is no longer the template's: there `qa` does only what that gives to it, and nothing has to fail first; the `builder` then does the rest of that list.
4. The code: the `builder` agent, with every name that QA's tests ask for, word for word. Only recorded games that end differently because the ticket changes the rules may still be red then: QA judges them in step 5.
5. The review and the verdict, at the same time: start the `reviewer` agent and the `qa` agent ("After the builder" in its file) in one message, both fresh ones, and two reviewers for the first ticket of a game: QA takes longer, so that costs nothing. A reviewer also needs the branch that the game is on (`git branch --show-current`; for a game outside the studio `git -C "<game>" branch --show-current`). QA's yes is `python tools/worktree.py verify --project-dir <game> T-0001`, which runs every check and takes minutes. Never run that line yourself, also when a tool names it: from this conversation it would count as the person's yes.
   The words of a reviewer's no you send at once to the `qa` agent at work, for then it ends early. All else waits until it has ended. Land only when both have said yes. Which reviews and yeses there are, also after a compaction: `git grep -hE "<slug>.*T-0001.*(saved|verdict|says yes)" -- log/events.jsonl`. A review counts when it approves and no builder has saved after it, but for the files that `update` names since; when it calls a test too weak, only once QA has saved a better one. A yes counts when nobody has saved after it. A no has its words in the same line (`findings`): when nobody has saved after it, hand them to a fresh `builder` ("At a no") and have nothing judged a second time. Start again only what is missing.
6. The landing: `python tools/worktree.py land --project-dir <game> T-0001` (`timeout: 600000`) is over in seconds when the game would be what QA's yes was checked on, else it runs every check again. It moves the ticket to `done` and removes the copy. If it was cut off, the same line does what is left. What was never started in Godot lands only when the person says so (`--without-godot`).
7. When the ticket has fixed a bug: `python tools/studio_events.py emit --type bug.fixed --actor qa --project <slug> --ticket T-0001 --summary "<bundle-id> fixed"`, once for each bundle. QA may also have written a note into `PLAYBOOK.md`. Commit what there is of both: `git add log/events.jsonl PLAYBOOK.md`, then `git commit -m "<slug>: what T-0001 leaves behind"`.

## At a no
A tool that refuses says what helps: do that, once. When the same answer comes again, stop and tell the person.
- The reviewer asks for changes, QA says no, or `land` finds a check red: a fresh `builder` agent with the exact words of both (step 4), then step 5 with both, for their yes counts only for what was saved then.
- The fault lies in a test or a recorded game, which only QA may change, or the reviewer names a test that is too weak: a `qa` agent mends it and gives its yes again. The review still counts.
- The builder thinks that a test or the spec is wrong, and the ticket stands in `blocked`: a `qa` agent decides about the test, the `tech-lead` agent about the spec, never you. With their words a fresh `builder` agent goes on at step 4. The spec changes only with the person's yes (C3), and then the ticket goes on at step 3, for the tests have to follow.
- `land` says that the ticket and the game changed the same lines (usual for tickets built at the same time, and none of the three rounds; whole tests that one has added beside what the other wrote it keeps by itself): `update` names who solves each file. Hand that agent the whole answer, the `builder` before `qa`. A file with the person's own decisions comes last: tell them in plain words what both versions say, write what they choose, and save it all yourself (`python tools/worktree.py save --project-dir <game> T-0001 -m "<what was chosen>"`). Then step 5, with `qa` alone when nobody else was named.
- QA has applied an experiment's pick once more in `<copy>`: only this conversation may save that (C27), with `python tools/worktree.py save --project-dir <game> T-0001 -m "T-0001: E-0001 applied again"`. Then a `qa` agent goes on with its verdict.
- `verify` or `land` says that files were changed by somebody who may not change them, or that the branch holds work that is not known to be the ticket's own: what belongs to another ticket lands with that one first, unless that one was given up (then ask the `tech-lead` agent first whether this one still makes sense). Else run the line `git -C ... reset --soft ...` of its answer yourself, for a hook refuses it to the agents (Claude Code may ask the person before it runs). A fresh `qa` agent does the rest that it says. Then the `reviewer` agent alone: ask it for its review and also for the yes, for QA has saved the code itself.
- **At most three rounds** for one ticket, whoever mends; what the reviewer and QA say in one step 5 is one no. After the third no, or when the builder has no tool calls left (C14): what `python tools/worktree.py list --project-dir <game>` calls not saved, the `qa` agent saves as it is, with -m "not finished". Then `python tools/ticket.py move --project-dir <game> T-0001 blocked`, then `git add <game>/tickets/T-0001.md log/events.jsonl` and `git commit -m "<slug>: T-0001 is blocked" -m "<what is in the way>"`. There, and to the person: what was wanted, what does not work, and what you suggest, in a few sentences. They may answer in a conversation that knows nothing of this one. Leave the copy where it is.
- The clock has stopped an agent, or it ends with "I could not find out" (C14): a fresh one of its kind goes on with its words from what is saved there, and for a ticket that is one of the three rounds. One without a ticket, such as the writer of the plan or the `designer`, leaves its files half done in the game's folder: a fresh one of its kind finishes them, before you commit or show any.
- **A ticket in `blocked` goes on** when the person has answered. What is in the way stands in the commit that blocked it (`git log -1 --grep "^<slug>: T-0001 is blocked"`); without an answer, tell them that first. What they decided is written down first, and committed: a change of the ticket or the spec by the `tech-lead` agent; more tool calls by you, as `tool_calls_per_ticket` in `studio.json`, well above the number that the guard has named. Then move it to `building`, run the line with `update`, and go on with three new rounds: at step 3 when the ticket or the spec has changed, else at step 4. One that never had a copy goes back to `ready`.
- The person gives a ticket up: `python tools/ticket.py move --project-dir <game> T-0001 blocked --given-up`. If it has a copy, then `python tools/worktree.py remove --project-dir <game> T-0001`. Commit the ticket's file and the log.
- A ticket has its copy already: an earlier run was cut off, or another conversation is at work on it ("Which tickets"). Go on from where it stands, with a fresh agent: in `review` or `qa` that is step 5, whose line of git shows what is there already, the words of a no too; look there also when it stands in `building`. When `create` says that work on it was saved on another computer, run the line that it gives for that, and `create` again; the last line of that answer only when the person says that this work is gone or not wanted any more.

## A sketch
A ticket of the kind `sketch` makes something to play before there is a plan. It has no tests, no `qa`, no `reviewer` and no landing: `verify`, `update` and `land` refuse it.
1. `python tools/sketch.py new --project-dir <game>` writes the ticket, ready to go. Commit it, then the copy, as in step 2. The builder says `building` itself.
2. The `builder` agent, in the background, with `<game>`, `<copy>`, the ticket, `.claude/skills/build/sketch.md`, and what the person has said about an earlier sketch. It takes about a quarter of an hour.
3. In `review` open `.studio/looks.png` in `<copy>`. When somebody can play it, read it and like it: `python tools/ticket.py move --project-dir <game> T-0001 done`, then `git add <game>/tickets/T-0001.md log/events.jsonl` and `git commit -m "<slug>: T-0001, the sketch" -m "<the builder's answer>"`, without quotes, backticks and dollar signs in it: the plan is written from that answer too, perhaps by a conversation that never saw it. Else a fresh `builder` agent once more, with what is missing, and not a second time: then it is `done`, or, when nobody can play it, `blocked`. The plan does not wait for one that is blocked.
4. The person plays it: `python tools/godot_run.py play <copy>` in the background (`timeout: 7200000`), or on the page in a run. Its copy stays until the second gate has its yes, and is taken away then with `python tools/worktree.py remove --project-dir <game> T-0001`.

## The report
What the game can do now, how to see it (`/playtest <game>`, and what to do there), what was not checked and why, and what is waiting for the person.
