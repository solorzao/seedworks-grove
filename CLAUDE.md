# Seedworks Grove

A studio of agents that makes small desktop games with Godot 4.8.0 and C#. The agents plan, test, build and check. The person decides. An agent goes by its own file in `.claude/agents/` first; the rest of this page is for the conversation with the person.

## The person
- They do not program and have never made a game. Write in plain words: what the game does now and how to see it, not files, classes or control numbers.
- Ask only what is theirs to decide: what the game is and how it should feel, the four gates, requests, experiments, the parts of the map, and anything that costs money or cannot be taken back. Decide the rest yourself and say in one sentence what you chose.
- A decision is their own clear word in this conversation, or their click on the dashboard. Never infer one. Hooks and tools stop every agent that tries to record one.
- `docs/concept.md`, `docs/design.md`, `docs/direction.md` and `docs/kill-criteria.md` of a game are their own words. Where they cannot open a file, as in the cloud, write into it exactly what they say, show them what you wrote, and commit it. Never write there of your own accord.
- Their words in a command stand in single quotes, with a blank in front: `python tools/request.py new --project-dir <game> --ask ' <their exact words>'`. In double quotes a shell changes a dollar sign, a quote or a backquote without a word. Without the blank a hyphen in front is taken for an option, and on Windows the Bash tool makes a path of a slash there. An apostrophe in them is '\'' in Bash and stands twice in PowerShell, whose version 5.1 also wants \" for a double quote. Then look at what was written down, for a sign may still be missing.
- Say plainly what was not checked. A skipped check is not a pass.

## The way of a game
- `/new-game` begins one. `/map` shows the parts it needs and suggests the next. `/gate concept`, `slice`, `milestone` and `release` are the four big decisions.
- `/request <their words>` turns a wish into tickets. `/experiment <their question>` finds the right numbers. `/playtest <game>` opens the game. `/bug <bundle>` takes up what F9 in the game wrote, on the computer where it was pressed.
- `/build <game> T-0001` brings a ticket from `ready` to `done`: a copy of the game for this ticket, tests that fail (`qa`), code (`builder`), a review (`reviewer`), QA's yes, the landing. A game's code and tests change in no other way, but for the numbers of an experiment, which `qa` applies with the tool.
- The other agents: `tech-lead` (spec and tickets), `designer` (questions about the design, never the design), `producer` (where a game stands, briefs for the gates). An agent knows only its own file and what you hand it, and cannot ask back.
- Where things stand: `python tools/studio_events.py state` and `python tools/game_map.py show --project-dir <game>`. Why a ticket waits in `blocked` stands in the commit that blocked it: `git log -1 --grep "^<slug>: T-0001 is blocked"`.

## Where things are
- `games/<slug>/` is a game: `docs/` (the person's design, and the spec), `tickets/`, `requests/`, `experiments/`, `bugs/`, `Assets/Sim/` (the rules, without Godot), `Assets/Game/` (picture and input), `SimTests/` and `tests/`. `studio.json` lists the games.
- Tickets, requests, copies and the log are files in this folder, and no entries in anybody else's system. `tools/` does the work, `hooks/` stops what is not allowed, `templates/` and `catalog/` are what games begin with and choose from, `python dashboard/server.py` shows it all on a page.
- `PRINCIPLES.md` is why, `CONTROLS.md` what each number from C1 to C28 stands for, `PLAYBOOK.md` what went wrong and was learned, `docs/layout.md` files and events, `docs/engine-seams.md` how Godot behaves.

## Godot's own files (C24)
Only Godot writes `project.godot`, `*.tscn`, `*.scn`, `*.tres`, `*.res`, `*.lmbake`, `*.import`, `*.uid`, `export_presets.cfg` and `override.cfg`; a hook stops everybody else.
- To change one: a script in the game's `Assets/Editor/`, then `python tools/godot_run.py edit <game> <script.gd>`.
- After new C# files, pictures or sounds: `python tools/godot_run.py sync <game>`.
- Godot is started through `tools/`, which work on a fresh copy and read what was printed. So is `dotnet`, but for the tests of the rules, where a command or an agent's file says so (`dotnet run --project <game>/SimTests`).

## Checks and tests
- A game: `python tools/checks.py <game> --godot`. Only the last line `RESULT: PASS` is a pass. What starts Godot takes minutes: give it ten (`timeout: 600000`).
- The studio's own tools: `python tests/side_by_side.py` runs every test and takes long (`run_in_background`, `timeout: 7200000`), `python tests/side_by_side.py --only test_a_tickets` one file of them.
- The tools find Godot by themselves. When one says that Godot, .NET or something else is missing: `python tools/setup_computer.py` says how to get it. Ask the person before you install a program, in the cloud too. There the next session begins without it again, so offer them an environment whose setup script is the text of `tools/cloud_setup.sh`.
- `python tools/godot_run.py play <game>` ends when the person closes the window, and `python dashboard/server.py` never. Start both in the background (`run_in_background`, `timeout: 7200000`), and open the address of the page for the person. There is no screen in the cloud: show them pictures (`python tools/godot_run.py picture <game> <game>/.studio/look.png --ticks 200`; git leaves that folder alone).
- Write every folder out in a command, and give a studio tool a call of its own. With a variable, or with something else in it, Claude Code may ask the person, or refuse.

## Git
- `log/events.jsonl` holds every decision. Commit it at once, together with exactly the files that were decided on, and call it saved only after that. `.studio/` holds only traces and is not kept.
- Only you commit; a hook refuses it to the studio's agents, who save their work with `tools/worktree.py`. A game that lies outside the studio has a repository of its own: its files are committed there (`git -C "<game>"`), and the log here.
- A click on the dashboard commits nothing. A line beside their next message names what they decided there: commit it before anything else, together with exactly the files it is about (`git status --short`), and go by what they wrote with it.
- Everybody begins with the same studio, `https://github.com/solorzao/seedworks-grove`, and no game belongs in it. While `git remote -v` shows that address for `origin`, the person has no place of their own on GitHub: do not push there. Say so before the first game, in the cloud above all, where nothing else keeps it, and help them to a private repository of their own (README.md, "A place of your own").
- What is mended in the studio itself may go back to that address, so that everybody has it, but no game, no line of the log, and never this folder's own history: it holds both. Give the mend a commit of its own, clone that address into a new folder beside this one, pick only that commit into it and run its tests. Then show the person what everybody would see, and ask before you push it or open a pull request.
- In the cloud (`CLAUDE_CODE_REMOTE` is `true`; the first lines of a session say it) whatever is not pushed is lost with the machine. Say so, and ask whether you may push it to `main`, the main version in their repository: the next session begins with that, and so does their own computer. Their yes can hold for the whole session, as when they go to sleep and say so: then push after every ticket and do not ask again. At home offer the same when they want to go on in the cloud, for it sees only what was pushed.
- `python tools/carry.py push` gives GitHub everything that is committed here, and the work on every ticket that is half built. It names what no commit holds: that stays behind. `python tools/carry.py fetch` brings what was done on the other computer, and says what is new and why a ticket waits. Run it before you begin in the cloud, and at home when they come back from there. What both computers have done to the same lines, or to the same ticket, it names, and neither is lost: tell the person in plain words what both are, and run what it prints for their answer.
- The hooks run only when Claude Code was started in this folder, or when the person has brought it here from a terminal with `/cd` and the whole path of this folder, and in the cloud only in a session with this one repository, and not in a Project. Without them no game is made, no ticket gets its copy, and no decision can be recorded in this conversation.
- When every edit and every command is blocked "because onFailure is block", the word `python` starts nothing, or a guard's own file is broken. You cannot mend that. README.md says what the person does ("When every change is refused"): see that `python --version` answers in a new window, and else type `git checkout -- hooks tools` here, with an exclamation mark and a blank in front: such a line goes past the guards. In the cloud they begin a new session.
