---
description: Build tickets from beginning to end, with failing tests, code, review, QA's yes and the landing in the game (C12, C5, C6, C14, C21; P2, P4)
argument-hint: <game folder> [T-0001 ...]
---
Build: $ARGUMENTS

Run this from beginning to end in this conversation, without asking the person between the steps. They hear from you when it is done, or when something is in the way that only they can decide. You write no code and no tests yourself: every step below has its own agent, so that nobody grades their own work (P2).

`<game>` is the game's own folder, such as `games/<slug>`, and `<copy>` the folder of the same game in the ticket's copy, which step 2 prints. Ticket and copy commands take `<game>`, never `<copy>`.

## Which tickets
- `python tools/ticket.py list --project-dir <game>` shows them. No ticket named means every ticket in `ready`, and before them those that an earlier run has left in `building`, `review` or `qa`; when there are none of these, every one in `backlog`. One that was left, and that this conversation has not worked on itself, may be in the hands of another one right now: when `python tools/studio_events.py state` shows under `recent` that an agent worked on it in the last half hour, leave it out, and tell the person that `/build <game> T-0001` takes it up all the same.
- In `backlog`: hand it to the `tech-lead` agent first, who goes through it and moves it to `ready`.
- `kind: playtest` is the person's own work: offer `/playtest <game>`.
- `kind: tuning` needs no copy and no builder: the `qa` agent applies the pick in `<game>` ("Applying an experiment's pick" in its file). Commit what it changed, and report.
- Tickets that do not change the same files of the game can be built at the same time, each in its own copy and by its own agents: start the agents of all of them in one message. The tech lead's answer says which tickets these are; if it does not, compare what they ask for. Build two that change the rules of the game one after the other: each changes how the recorded games end, and `tests/expected.json` holds that. In doubt, one after the other. They land one after the other in any case.

## The steps
An agent begins with an empty head. Hand each one `<game>`, `<copy>`, the ticket's id and what you want from it now; for a ticket that fixes a bug also the path of the bundle in `<game>`; in a later round the exact output that sent the work back. Do not hand on what another agent thinks of its own work.
When an agent has ended, go by what is there and not only by its answer: `python tools/worktree.py list --project-dir <game>` shows the ticket's stage and whether everything in its copy is saved. What is missing goes back to an agent of the same kind.

1. The ticket is in `ready`, and it is committed: its copy is made from what is committed. `GODOT_BIN` is set: without Godot the checks end in `RESULT: INCOMPLETE`, and the ticket cannot get through. If it is not set, stop here and tell the person what is missing (README.md says how).
2. The copy: `python tools/worktree.py create --project-dir <game> T-0001`, then `python tools/ticket.py move --project-dir <game> T-0001 building`.
3. The tests: the `qa` agent writes them in `<copy>`, sees them fail for the right reason and saves them ("Before the builder" in its file). If the game does it already, or a criterion cannot be understood, the ticket goes back to the `tech-lead` agent with QA's words.
4. The code: the `builder` agent. Tell it which tests fail now, and every name QA's tests ask for. It hands off green, but for one thing: when the ticket changes the rules, the recorded games end differently, and only QA may say, in step 6, that the new end is right.
5. The review: the `reviewer` agent, a fresh one. Give it also the branch that the game itself is on (`git branch --show-current`).
6. The verdict: the `qa` agent, a fresh one ("After the builder" in its file). Give it also what the reviewer says about the tests: whether one of them is too weak is for QA to decide. Its yes is `python tools/worktree.py verify --project-dir <game> T-0001`. Never run that line yourself: from this conversation it would count as the person's yes.
7. The landing: `python tools/worktree.py land --project-dir <game> T-0001`. It brings the ticket's work into the game, checks both together, moves the ticket to `done` and removes the copy.
8. Commit a note that QA has written into `PLAYBOOK.md`. Then the report, as below.

## At a no
- The reviewer asks for changes, QA says no, or `land` finds a check red: back to step 4, with a fresh `builder` agent and the exact output. Then review and verdict again. When the fault lies in what only QA may change (a test that does not build any more, a recorded game that ends differently since another ticket has landed), the `qa` agent mends it instead, and then comes step 6.
- The builder thinks that a test or the spec is wrong: a `qa` agent decides about the test, the `tech-lead` agent about the spec. Never the builder, and never you. A change of the spec needs the person's yes (C3).
- `land` says that the ticket and the game changed the same lines. That is usual for tickets built at the same time, because their tests stand in the same file, and it is not one of the three rounds. `python tools/worktree.py update --project-dir <game> T-0001` marks the places in the copy and says for each file who solves it. Hand that agent the whole answer. Only `qa` is named: it solves them, saves, and gives its verdict again (step 6). The `builder` too: the `builder` agent first and the `qa` agent after it, who saves it all; then steps 5 and 6 again.
- `land` says that something was saved after QA's yes: step 6 again.
- **At most three rounds** for one ticket, whoever mends. After the third no, or when the budget guard has stopped the builder (C14): `python tools/ticket.py move --project-dir <game> T-0001 blocked`, commit the ticket and `log/events.jsonl`, leave the copy where it is, and tell the person why in plain words: what was wanted, what does not work, and what you suggest.
- `create`, `verify` or `land` refuses because something in `<game>` or in the studio's own files is not committed: commit what the studio itself wrote (tickets, requests, experiments, the map, bug bundles, `log/`) or the person's own documents, and say so in the report. Anything whose origin you do not know, above all a change of tests, tools or hooks, may come from a program that a builder has run: commit none of it, stop and ask.
- `create`, `verify` or `land` says that the studio's guards do not run in this session: do what its line says, once. If the answer stays the same, stop and tell the person what the line says. There is no way around it.
- `land` offers `--without-godot`: whether something may land that was never started in Godot, only the person decides.
- A ticket has its copy already, because an earlier run was cut off: `python tools/worktree.py list --project-dir <game>` says how far it got, and the ticket's branch what was saved. Go on from there, with a fresh agent for the step that was under way. When the folder is gone, `create` makes it again from that branch.

## The report
In plain words, for somebody who does not program: what the game can do now that it could not do before, how to see it (`/playtest <game>`, and what to do in the game), what was not checked and why, and what is waiting for them. No file names and no control numbers unless they ask.
