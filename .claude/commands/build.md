---
description: Build tickets from beginning to end, with failing tests, code, review, QA's yes and the landing in the game (C12, C5, C6, C14, C21; P2, P4)
argument-hint: <game folder> [T-0001 ...]
---
Build: $ARGUMENTS

Run this from beginning to end in this conversation, without asking the person between the steps. They hear from you when it is done, or when something is in the way that only they can decide. You write no code and no tests yourself: every step below has its own agent, so that nobody grades their own work (P2).

`<game>` is the game's own folder, such as `games/<slug>`, and `<copy>` the folder of the same game in the ticket's copy, which step 2 prints. Ticket and copy commands take `<game>`, never `<copy>`.

## Which tickets
- `python tools/ticket.py list --project-dir <game>` shows them. No ticket named means every ticket in `ready`, or, when there is none, every one in `backlog`.
- In `backlog`: hand it to the `tech-lead` agent first, who goes through it and moves it to `ready`.
- `kind: playtest` is the person's own work: offer `/playtest <game>`.
- `kind: tuning` needs no copy and no builder: the `qa` agent applies the pick in `<game>` ("Applying an experiment's pick" in its file). Commit what it changed, and report.
- Tickets that do not touch the same files can be built at the same time, each in its own copy and by its own agents: start the agents of all of them in one message. The tech lead's answer says which tickets these are; if it does not, compare what they ask for. Two that change the rules of the game (`Assets/Sim`) always touch the same file, `tests/expected.json`: it holds how the recorded games end. In doubt, one after the other. They land one after the other in any case.

## The steps
An agent begins with an empty head. Hand each one `<game>`, `<copy>`, the ticket's id and what you want from it now; for a ticket that fixes a bug also the path of the bundle, which lies in `<game>` and not in `<copy>`; in a later round the exact output that sent the work back. Do not hand on what another agent thinks of its own work.
When an agent has ended, go by what is there and not only by its answer: `python tools/worktree.py list --project-dir <game>` says what is saved in the copy, `python tools/ticket.py list` the stage. What is missing goes back to an agent of the same kind.

1. The ticket is in `ready` and committed: its copy is made from what is committed.
2. The copy: `python tools/worktree.py create --project-dir <game> T-0001`, then `python tools/ticket.py move --project-dir <game> T-0001 building`.
3. The tests: the `qa` agent writes them in `<copy>`, sees them fail for the right reason and saves them ("Before the builder" in its file). If the game does it already, or a criterion cannot be understood, the ticket goes back to the `tech-lead` agent with QA's words.
4. The code: the `builder` agent. Tell it which tests fail now, and every name QA's tests ask for. It hands off green, but for one thing: when the ticket changes the rules, the recorded games end differently, and only QA may say, in step 6, that the new end is right.
5. The review: the `reviewer` agent, a fresh one. Give it also the branch that the game itself is on (`git -C <game> branch --show-current`).
6. The verdict: the `qa` agent, a fresh one ("After the builder" in its file). Only its own `python tools/worktree.py verify --project-dir <game> T-0001` counts as its yes.
7. The landing: `python tools/worktree.py land --project-dir <game> T-0001`. It brings the ticket's work into the game, checks both together, moves the ticket to `done` and removes the copy.
8. The report, as below.

## At a no
- The reviewer asks for changes, QA says no, or `land` finds a check red: back to step 4, with a fresh `builder` agent and the exact output. Then review and verdict again.
- The builder thinks that a test or the spec is wrong: a `qa` agent decides about the test, the `tech-lead` agent about the spec. Never the builder, and never you. A change of the spec needs the person's yes (C3).
- `land` names files that were changed on both sides: the same way, with its whole message.
- `land` says that something was saved after QA's yes: step 6 again.
- **At most three rounds** through step 4 for one ticket. After the third no, or when the budget guard has stopped the builder (C14): `python tools/ticket.py move --project-dir <game> T-0001 blocked`, commit the ticket and `log/events.jsonl`, leave the copy where it is, and tell the person why in plain words: what was wanted, what does not work, and what you suggest.
- `create` refuses because something in `<game>` is not committed: commit what the studio itself wrote (tickets, requests, experiments, the map, `log/`) or the person's own documents, and say so in the report. Anything whose origin you do not know: stop and ask.
- `create` says that the studio's guards do not run in this session: stop, and tell the person what its line says. There is no way around it.
- The copy is there already from an earlier time: `python tools/worktree.py list --project-dir <game>` says how far it got. Go on from there.

## The report
In plain words, for somebody who does not program: what the game can do now that it could not do before, how to see it (`/playtest <game>`, and what to do in the game), what was not checked and why, and what is waiting for them. No file names and no control numbers unless they ask.
