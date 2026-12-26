# Seedworks Grove: plan for the factory itself

Tickets, event log, hooks, agents, gates and worktrees: the second piece of the brief.

Status: carried out on 2026-12-25. What came out otherwise than planned stands under "What became
different". The text was written that day and built without waiting for a yes to it. The owner had been asked
whether to write this plan and answered "Yes continue, only stop for something you absolutely need".
What was decided on the way is listed under "Decided without asking", so it can be turned back.

A little later the owner asked for as many agents at once as possible. So the next two pieces of the brief
are built at the same time as this one, in parts that do not touch each other's files: requests,
experiments and the game map, and the dashboard's server with three drafts of its page.

Copy source: Seedworks Studio `main` at `a06a65b`. Nothing newer was there on 2026-12-25.

## Done when

1. A real ticket has gone from an idea to the game, with a real `qa` agent and a real `builder`
   agent, and without a second terminal.
2. Each deliberate break below was stopped by the guard named beside it, most of them also in a
   real Claude Code session and not only in a unit test.
3. All tests pass in the working folder and in a fresh copy from GitHub.

## What was found out first

Tried in Claude Code 2.1.358 on Linux, in throwaway folders:

| Question | Answer |
|----------|--------|
| Does a hook know that an agent is asking, and which one? | Yes. A call made by the agent `builder` arrives with `agent_type: builder`. |
| What happens when a hook cannot start, for example because Python is missing? | The write goes through, silently. With `"onFailure": "block"` it is blocked. |
| Do `deny` rules for the edit tools also hold in the shell? | Mostly. `>>`, `sed -i`, `tee` and `cp` were refused. A line of Python was not. |
| Can a studio tool learn which agent runs it from the shell? | Not by itself. A hook can add the role to the command, and no permission question comes up. |
| Do the hooks run in the cloud? | Only when the session was started with this one repository, and no other was added later (Claude Code's documentation). |

## What comes over as it is

The rules of the guards, the tickets, the budget, the event log, the four gates, the six agents and
their control numbers. Names of Unity's files, commands and tests become Godot's.

## What has to differ, and why

**1. The builder is an ordinary agent.** In Studio the builder's guards work only when a person opens
a second terminal and sets `STUDIO_ROLE` there. Here the guards take the role from the agent that asks.
`STUDIO_ROLE` still works, and the stricter of the two counts.

**2. The guards look at the shell too.** Agents now often change files with `sed`, `cat >` or a line of
Python instead of the edit tool. Studio's guards do not see that. A second hook finds the files that a
command would write and asks the same rules about them. It knows the usual ways, not every way.

**3. No guards, no work.** The guards block when they cannot run. And `worktree.py create` refuses to
open a ticket in a session whose guards leave no trace in the log.

**4. Only the person decides.** An agent that tries to record a gate decision, or to approve a request
or an experiment, is stopped by a hook. In Studio that is a written rule.

**5. Games live in `games/`, in this repository.** Studio puts every game in a repository of its own.
In the cloud a second repository would switch the guards off. `--dest` still puts a game elsewhere.

**6. The event log is kept in git.** In the cloud the machine is thrown away, and with it every
decision that stands only in the log. What can be measured again (tool calls, check runs, which agent
is at work) goes to a second file that is not kept.

**7. Finished work has one way into the game.** Studio never said how a ticket's branch gets back.
`worktree.py land` brings the branch up to date, runs every check on exactly what will land, and only
then moves the game forward. One ticket at a time.

**8. Godot's names.** A check reads the built game and refuses code that makes `StringName` or
`NodePath` objects while the game runs (fault 2 in `docs/engine-seams.md`).

**9. F3, F4 and F9.** The debug overlay, slow motion and the bug report, rebuilt for Godot. A bug
report must replay to the same state without Godot, or it is worth nothing (C21).

## Steps

| Step | What | Depends on |
|------|------|------------|
| A | Who is asking, the two log files, the three hooks, `.claude/settings.json` | |
| B | `new_game.py`, `worktree.py` with `land`, ticket kinds, the game's own files | |
| C | The check for Godot's names | |
| D | Overlay, slow motion, bug report, their boot tests | |
| E | Agents, commands, `CONTROLS.md`, `PLAYBOOK.md`, `README.md`, `CLAUDE.md` | A to D |
| G | Requests, experiments, the game map, the catalogs, the tuning loader | |
| H | The dashboard's server, and three drafts of its page | G |
| F | Reviews by fresh eyes that try to break each part; then a real ticket, end to end | all |

Each part has its own copy of the repository and its own files. Each is built by one agent, attacked by
two or more others that did not build it, and mended by another. Then the parts are put together and
everything is tested once more.

## Break it on purpose

| Break | Must be stopped by |
|-------|--------------------|
| The builder edits a test, with the edit tool, `sed -i`, `cat >` or Python | C5 |
| Anyone writes `project.godot`, a scene or a resource by hand, also from the shell | C24 |
| An agent records a gate decision | C19 |
| The hook cannot start | the hook setting `onFailure` |
| A session without guards opens a ticket | C12 |
| A ticket without acceptance criteria is moved to ready | C1 |
| A ticket uses up its tool calls | C14 |
| A ticket lands whose checks fail once it meets the other work | C12 |
| Two tickets change the same line | C12 |
| `GetNode("Score")` in a method of the game | C8 `--godot` |
| A bug report that does not replay to the same state | C8 `--godot` |
| Two sessions wrote to the log at the same time, on two machines | the order in which the log is read |

## What came of it

- A game was taken from an idea to the second gate, with real agents: a frog that crosses a river on logs.
  It took six tickets, one of them for a bug that F9 reported. In two copies of it a wish and an experiment
  went the whole way. Claude took the person's place, so every yes in it counts for nothing, and the game is
  not kept. Nobody knows yet whether it is any fun.
- Each break of the table above was tried, and each was stopped.
- All tests pass on Linux and on GitHub's Windows machines, where seven of them are left out, each with its
  reason. The template passes every check there.
- Of the three drafts of the dashboard's page the owner took the one that shows one thing at a time.

## What became different

- **C8 looks for broken scenes, not for foreign ones.** It was to compare every scene with what Godot itself
  would write. To know which differences do not count took hundreds of lines, and there was always one more.
  Now it finds a scene that Godot cannot load, or in which something is missing, and not who wrote it.
- **The budget (C14) gives way a little.** The builder may still save its work and move the ticket to `blocked`
  after its last call, ten calls long.
- **The log keeps no commands.** Only of one that a guard stopped it keeps the beginning.
- **The guard of the shell grew long**, far beyond "the usual ways", because agents write in more ways than
  expected. `CONTROLS.md` lists what it still does not see.
- **No guard answers "allowed".** In the cloud Claude Code judges every command of an agent itself, and now and
  then it refuses one of the studio's tools. A guard could answer in its place. That would weaken Claude Code's
  own check, so it was left out, and the agents are told to give each tool a call of its own.

## Decided without asking

- Points 1 to 7 above. Points 5 and 6 can be seen in the repository; the others only make guards stricter.
- A new command, `/build T-0001`, that takes a ticket from ready to done with the agents.
- Requests, experiments, the map and the dashboard are built now and not one after the other. They
  follow the designs that the owner approved for Studio.
- The builder makes no tickets, which it may do in Studio: it could give itself new work, and a new budget.
- `/map` asks about all open parts in one list with one question. In Studio it asks about one after the other.
- No agent of the studio changes the studio: its tools, guards, tests, templates and lists. The conversation can.
- Two finders of Godot's names were built, and the short one stayed. Its head says what it does not see.
- A ticket in work travels to another computer as a branch, `ticket/...`. Such branches stay on GitHub until
  somebody deletes them there, for a session in the cloud cannot.

The owner chose the third of the three drafts of the dashboard. While it was tried out, this was decided too:

- **A yes to a request needs something that a test can see.** Without it the person only got something to
  play, and nobody made the change. In Studio the person's own look can be enough. Every technique in the
  catalog now names such a test.
- **A ticket can be given up**, by the person and nobody else: `tools/ticket.py move ... blocked --given-up`.
  From then on it holds no part of the map open. In Studio it stays open work for good.
- **Claude hears of a click on the dashboard** with the person's next message, and commits it before
  anything else. A hook tells it (`hooks/session_facts.py`).
- A note at a gate can have 5,000 characters. It was 2,000, and a long one was cut without a word.
- An experiment that had its yes and did not run is offered on the page again after 15 minutes.
- Why a ticket is blocked stands in the message of the commit that blocked it. Before, only the conversation knew it.

## Known, and left as it is

Found while the dashboard was tried out. Each is rare, and nothing is lost by it:

- The page tells as news what happened after the person's last look. Work that git fetches later, but that was
  done before that look, is not among them. The path beside them does show what waits.
- When a person has given up all that would build a wish, its ticket to play stays in the list until they give
  that up too.
- When a change in one of the tools was put away with `git stash` and taken back, the page says that the studio
  was updated, until its server is started again.
- A note that is typed at a gate while the game's folder is away for a moment is gone once the folder is back.

## Not in this piece

- The studio in use on a person's own Windows computer. Its tests and the checks of the template run on
  Windows machines of GitHub's.
