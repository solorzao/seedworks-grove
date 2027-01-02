# Controls

Each control holds one rule of the studio and implements a principle from `PRINCIPLES.md`. The
numbers are those of Seedworks Studio, so a number means the same rule in both.

A control is ON when something runs without anyone remembering it (a hook, a tool, a check), or, for
the decisions of a person, when the step is part of the normal way of working; and when a test shows it.
Off means that it is designed and not active. The last column then says what should make you switch it on.

"You" is the person who decides. What a control that is ON cannot do stands below the table. Read that part too.

| ID | Name | Principle | The rule, and what holds it here | Status | Shown by; or, for one that is off: turn it on when |
|----|------|-----------|----------------------------------|--------|------|
| C1 | Ticket contract | P1 | **Nothing is built before it is written down what is wanted, and what is not.** `tools/ticket.py move` lets a ticket into no stage but `backlog` and `blocked` while Acceptance criteria or Out of scope is empty. Nor does it let one go on that promises more than 10 things (a line counts once for each 40 words) or says more than 400 words, for a game grows by small pieces that each leave it whole (P4): that one is cut, or goes on with the tech lead's `--whole` and a reason that the person reads. `tools/worktree.py create` makes no copy for a ticket in `backlog`, and `land` lets none in that has lost one of the two | ON | `tests/test_a_tickets.py`, `tests/test_a_worktree.py`, `tests/test_vv_first.py` |
| C2 | Traceability commit -> ticket -> spec | P1 | **Every change says which ticket asked for it.** Half of it is here: `tools/worktree.py save` ends every commit with the lines `Studio-Ticket:` and `Studio-Role:`, and a ticket names its `spec_ref`. Nothing refuses a commit without them | off | You cannot answer "why does this code exist?" for a recent change. |
| C3 | Spec change control | P1 | **What was agreed does not change on the way, nor does the studio.** None of the studio's agents may write its `hooks/`, `tools/`, `tests/`, `catalog/`, `templates/`, `dashboard/`, `.claude/`, `CLAUDE.md` and `studio.json`, where the limits of C14 stand. No agent at all writes your own pages in a game's `docs/`: `concept.md`, `design.md`, `direction.md` and `kill-criteria.md`. While the studio works by itself (`/run-studio`) the conversation does not either: `python tools/question.py write` puts there what you have answered on the dashboard, sign by sign. The story as a line, `story.txt` beside them, is written down by the `tech-lead` with the plan. Once you have said yes to that plan, or have changed something in the story, it changes only with your click or your words: `tools/story.py`. How the whole game looks is your click alone: nobody writes `<game>/Assets/STYLE.txt` and `<game>/docs/star/` by hand, not even the conversation, `tools/styles.py take` lays them with your answer, and C7 finds a game that does not look as you have chosen (`tools/star.py`). The builder may also not write the rest of the game's `docs/`, any `game.json`, `CLAUDE.local.md`, `AGENTS.md` or `.mcp.json`, and the studio's `log/`. In the studio's own folder none of the studio's agents writes these last three names either. `hooks/protect_tests.py` holds that for the edit tools, `hooks/shell_guard.py` for shell commands, `tools/worktree.py` for what really changed: `save` and `land` in the ticket's copy, `verify` and `land` outside it. New versions of a model (kind `look`) change only `Assets/Game` and `Assets/Art`: `save`, `verify` and `land` refuse the rest, whoever asks | ON | `tests/test_a_protect.py`, `tests/test_j_hook_failclosed.py`, `tests/test_n_shell_guard.py`, `tests/test_a_worktree.py`, `tests/test_p_questions.py`, `tests/test_qr_tale.py`, `tests/test_qr_rounds.py`, `tests/test_qx_guard.py`, `tests/test_ss_hold.py` |
| C4 | Holdout scenarios in a separate private repo | P2 | **Some tests lie where the builder never sees them.** Nothing yet | off | Builder-passing tests keep missing bugs that a person finds. |
| C5 | Test protection | P2 | **Whoever builds does not touch the tests.** The builder may not write the game's `tests/`, `SimTests/` and `Assets/Tests/`, nor, in any folder, a file that says how the tests are built (`*.csproj`, `*.props`, `*.targets`, `*.rsp`, `*.user`, `global.json`, `nuget.config`) or how git brings two changes of it together (`.gitattributes`). Only a program of its own, outside of the studio, may have its `*.csproj`. The same files hold it as for C3. Before a ticket lands, `tools/worktree.py` works out what these files ought to be: as the game has them, together with what anybody but the builder saved for the ticket. Anything else in them stops it, however it came in. `tools/checks.py` and `tools/experiment.py` build `SimTests` from its own project file alone, in a new folder each time | ON | `tests/test_a_protect.py`, `tests/test_n_shell_guard.py`, `tests/test_a_worktree.py`, `tests/test_a_guard_ways.py`, `tests/test_a_guard_states.py`, `tests/test_a_guard_words.py`, `tests/test_c_checks.py` |
| C6 | Fresh-context review | P2 | **Somebody who did not write a change reads it.** `.claude/agents/reviewer.md`, a step of `/build` for every ticket. No tool refuses a ticket that had no review. But `tools/worktree.py land` waits for one when something has come into the game since the yes that touches the same as the ticket (`tools/mixture.py`) | off | A bug escapes that a second reader of the change would have caught. |
| C7 | Static gate | P3 | **The code is sound, and the rules of a game use nothing that they must not.** `python tools/checks.py <game> --controls C7`: builds the rules and their tests with warnings as errors, reads `Assets/Sim`, looks for file names that Windows cannot hold, and holds `game.json` against Godot's own project (`tools/game_schema.py`, `tools/project_facts.py`). A story that cannot be read is named with its lines (`tools/story.py`), and so is a game that does not look as the person has chosen or a view that switches the style off (`tools/star.py`) | ON | `tests/test_c_checks.py`, `tests/test_f_project_facts.py`, `tests/test_ss_hold.py` |
| C8 | Boot smoke | P3 | **The game starts and runs.** `python tools/checks.py <game> --controls C8`: the unit tests of the rules and 600 steps of play. With `--godot` also the game itself in Godot, without a window (`tools/godot_run.py`, `Assets/Tests/BootTest.cs`), and no code that makes Godot's names while it runs (`tools/godot_names.py`). Each part passes only when it says how much it ran. A Godot that crashed by itself, with no red test and no error before it, is started once more, and the line says so, also of a pass. Nothing else is tried twice. A finished program to give away is started once too, without Godot and .NET, before `tools/program.py` keeps it; of one for another kind of computer it says that nobody has started it | ON | `tests/test_c_checks.py`, `tests/test_godot.py`, `tests/test_godot_names.py`, `tests/test_q_program.py` |
| C9 | Determinism check | P3 | **The same keys always lead to the same end.** `python tools/checks.py <game> --controls C9`: every recorded game in `tests/tapes/` is played twice, in two programs, and must end in the state that `tests/expected.json` names | ON | `tests/test_c_checks.py` |
| C10 | Scripted playthrough | P3 | **A recorded game plays a whole level to its end.** Nothing yet | off | You have a level or loop long enough that testing by hand is a chore. |
| C11 | Performance budget | P3 | **The game stays fast and light.** The studio measures a game with each piece that lands (`tools/pulse.py`), and holds that against the measuring before and against what a game may take (`catalog/pulse.json`, for a small laptop, an ordinary computer or one for games). What is beyond it becomes a ticket by itself, with the place, the moment and the piece (`tools/weight.py`, `tools/whats_next.py`). No landing is refused for it. Times count only with a real graphics card, on a computer that did nothing else, twice in a row. What a game shall run on only you say (C19) | ON | `tests/test_pf_keep.py` |
| C12 | Worktree isolation | P4 | **A ticket is built in a copy of its own and has one way back into the game.** `tools/worktree.py create` makes the copy, and none in a session without guards. There no game is begun either, nor in a second working folder of Claude Code's, where it would be lost to the studio (`tools/new_game.py`). The builder writes only there and nothing in a `.git` (`hooks/protect_tests.py`), has Godot write only there (`tools/godot_run.py`), moves its ticket only to `building`, `review` and `blocked` (`tools/ticket.py`), and may not push, merge or change branches (`hooks/shell_guard.py`). No agent deletes a copy by hand: `remove` does it. `verify` writes down the yes of QA, the reviewer or you to what is saved at that moment, after every check has passed on it. From the second look on only what has to be right before you play sends a ticket back, and a no of QA about an older save than the one handed over sends back none. What is small goes word for word into a ticket of its own that is built next, and the one that lands says what it lacks (`tests/test_vv_flow.py`). `land` lets in only what has that yes, after every check has passed on exactly what lands, and never does it for the builder. C7, C8 and C9 do not run a second time on what they passed on at the yes. None of the studio's agents may run `git commit` and the like: `save` does it, and says in each commit whose work it is. No agent at all may push with force, run `git revert`, which could take back a decision of yours, or write a setting of git, which could send the next fetch to another place. Only you give a ticket up, and only you take it up again: `tools/ticket.py` refuses both to every agent, also to one that is still at work on it, and while the studio works by itself it wants your answer on the dashboard (`--answer`). `tools/carry.py` takes a ticket in work to your other computer and back, for you and the conversation with you. When it went on on both, `settle` brings in what you want of it, and what has landed meanwhile stays in the game. Every version of a model that you were shown is a commit on its ticket's branch, and goes wherever the branch goes (`tools/versions.py`) | ON | `tests/test_a_worktree.py`, `tests/test_a_carry.py`, `tests/test_a_tickets.py`, `tests/test_a_protect.py`, `tests/test_a_who.py`, `tests/test_n_shell_guard.py` |
| C13 | Scoped permissions per role | P4 | **Each agent can do only what its role needs.** Little of it is here: the reviewer's file in `.claude/agents/` gives it no tool that edits. All six have the shell, and `.claude/settings.json` is the same for every role | off | An agent touches files or runs commands outside its role. |
| C14 | Budgets / circuit breakers | P4 | **An agent that goes in circles or loses itself is stopped.** `hooks/budget_guard.py` stops a builder after `budgets.tool_calls_per_ticket` calls for one ticket (`studio.json`; 250 when that cannot be read). Saving the work and moving the ticket to `blocked` still go through, for ten calls more. After that nothing does, and the conversation with you moves the ticket. Only you give a ticket as many calls again. Every agent of the studio has a clock too: after `budgets.minutes_until_told` of work (45) it is told with each edit and command to come to an end, and after `budgets.minutes_until_stopped` (90) only the ten commands more go through with which it ends: save, `verify`, move its ticket, a line in the log | ON | `tests/test_a_budget.py`, `tests/test_j_hook_failclosed.py` |
| C15 | Diff size limit | P4 | **A change is small enough to be read in one sitting.** Nothing yet; a landing refused when a ticket changes more than N lines | off | Tickets come back too large to review in one sitting. |
| C16 | Event log | P5 | **What is decided and done leaves a line, and nobody edits it.** `hooks/emit_event.py` and the tools write it, `tools/studio_events.py` reads it. `log/events.jsonl` keeps what was decided and is in git, and with it every question of the studio, your answers and your wishes, which stand nowhere else (`tools/question.py`, `tools/wish.py`); `.studio/trace.jsonl` holds what can be measured again and is not. No role writes in either by hand: `hooks/protect_tests.py`, `hooks/shell_guard.py` | ON | `tests/test_b_events.py`, `tests/test_a_emit.py`, `tests/test_d_fallback_append.py`, `tests/test_a_protect.py`, `tests/test_p_questions.py` |
| C17 | Evidence packs | P5 | **For every ticket the proof lies in one place.** Nothing yet; a bundle with checks, results and pictures | off | A gate brief cannot be checked against the log alone. |
| C18 | Reproducible builds / pinned engine | P5 | **The same files give the same game on every computer.** Half of it is here: C7 fails when the version of Godot is not the same in the three places that name it, and C8 `--godot` when another Godot is started. The version of .NET is not pinned, and no two builds are compared | off | A build differs between machines, or after an update of .NET. |
| C19 | Four human gates | P6 | **Four times you decide whether a game goes on.** `/gate` and the `producer` write the brief; you decide in the conversation or on the dashboard (`POST /api/gate`). The first decision, whether the studio begins with a game, can stand in the first form about it: then your answer writes it down (`tools/question.py`, `gate`), and the form says so itself. So it is when you click that a part is done or not needed, that a ticket to play is done, that something is given up, that your story goes another way, that a version of a model comes into the game, or how the whole game looks (`decides`, `styles`): your click does it, and no agent writes it down for you. New versions of a model get no yes and do not land before you have taken one (`tools/worktree.py`). Your answers to the studio's questions and your wishes are your words too (`tools/question.py`, `tools/wish.py`, `POST /api/answer`, `POST /api/wish`). What kind of computer a game shall run on is said by your click or your answer alone (`tools/weight.py`, `POST /api/pulse`), and whether it shows its numbers while you play by your click (`tools/running.py`, `numbers`). Photographs for a game as real as it gets are fetched from the Internet by your click alone, and no agent fetches or deletes any (`tools/photos.py`). A newer studio comes in by your click alone too (`tools/newer.py`, `POST /api/newer`). `hooks/shell_guard.py` and `tools/studio_events.py` stop every agent that tries to write a decision down. While the studio works by itself (`/run-studio`) nobody sits beside it, so the conversation is stopped as well: a decision comes from the dashboard, or from what you have just typed there yourself (`tools/running.py`, `tools/factory_common.py`). `hooks/keep_going.py` keeps it from asking in a window that nobody looks at, answers no there when Claude Code itself asks and nobody has answered after two minutes, never yes, writes down what was left undone, and keeps it from clicking on the dashboard in a browser. It begins no ticket before your yes to the plan (`tools/ticket.py`), nor the first piece while something that you have said since the sketch is not in the plan yet, or, when you have decided that for all your games, before the plan stands on the dashboard (`tools/running.py`, `plans`; `POST /api/run`, `POST /api/answer`), and it takes away nothing of a game and changes none of its own guards | ON | `tests/test_n_shell_guard.py`, `tests/test_b_events.py`, `tests/test_b_server.py`, `tests/test_m_dashboard.py`, `tests/test_p_questions.py`, `tests/test_p_running.py`, `tests/test_w_newer.py`, `tests/test_dd_switch.py`, `tests/test_ee_click.py`, `tests/test_qr_rounds.py`, `tests/test_qr_ways.py`, `tests/test_rr_cards.py`, `tests/test_qx_guard.py`, `tests/test_ss_hold.py`, `tests/test_pf_page.py` |
| C20 | Kill criteria written at concept gate | P6 | **Before a game is begun you write down what would end it.** `templates/docs/kill-criteria.md` lies in every new game, and the map asks for it at the concept gate. No tool refuses the gate while it is empty | off | You catch yourself continuing a game out of habit. |
| C21 | Bug-to-regression | P7 | **A bug becomes a test before it is mended.** F9 in the game saves a bug bundle that plays the bug again. `/bug` and `.claude/agents/qa.md`: first a test that fails because of it, then the fix. C8 `--godot` makes such a bundle, plays its tape again and fails when it ends in another state | ON | `Assets/Tests/BootTest.cs` in the game, `tests/test_godot.py` |
| C22 | Escape review | P7 | **For every bug that got through a gate somebody asks which control should have caught it.** Nothing yet | off | The first bug escapes past a gate. |
| C23 | Factory metrics | P7 | **The studio counts how often it stumbles.** Half of it is here: `python tools/studio_events.py state` counts what was blocked, checks that failed, and bugs. Nothing counts what escaped or was done twice | off | You have two or more finished games' worth of events. |
| C24 | Scene safety | P3 | **Only Godot writes Godot's own files.** Nobody, in any role, writes by hand `project.godot`, `project.binary`, `*.tscn`, `*.scn`, `*.tres`, `*.res`, `*.lmbake`, `*.import`, `*.uid`, `*.remap`, `export_presets.cfg`, `override.cfg` and anything in `.godot/`: `hooks/protect_tests.py`, `hooks/shell_guard.py` and, in the studio's own folder, the `deny` list in `.claude/settings.json`. In a copy of a game that somebody makes outside of the studio to try something they are files like any other, and no folder that holds one which was changed there comes back into a game. In a game they change through `python tools/godot_run.py edit <game> <script.gd>`; `export_presets.cfg` is only ever made in a copy, by `tools/program.py`. C8 `--godot` fails when one is broken, or when a `.uid` or `.import` file is missing or left over. It does not find out who wrote a sound one | ON | `tests/test_a_protect.py`, `tests/test_n_settings.py`, `tests/test_n_shell_guard.py`, `tests/test_rr_guard.py`, `tests/test_godot.py` |
| C25 | Request contract | P1 | **A wish becomes work only after your yes to exactly what will be done.** No agent writes in a game's `requests/`, none approves or rejects, and none deletes, moves or overwrites a whole game: `hooks/protect_tests.py`, `hooks/shell_guard.py`, `tools/request.py`. You do, in the conversation (`.claude/skills/refine-request/`), on the dashboard (`POST /api/request`), or with a click on the very sentence in a question (`decides`, `approve`): then `tools/request.py begin` writes it out and begins it, and only what that card did not say, such as money or something that is taken away, is asked once more. A wish needs an outcome that a test can see, or nobody would build it: without one no yes is taken. `python tools/checks.py <game> --controls C25`: every topic of `catalog/godot/` and every request is valid, an approved request is still what was approved and lists its tickets, each promised outcome stands in a ticket, and a ticket names only an approved request that lists it | ON | `tests/test_i_c25.py`, `tests/test_e_catalog.py`, `tests/test_h_request_tool.py`, `tests/test_n_shell_guard.py`, `tests/test_rr_cards.py` |
| C27 | Experiment contract | P6 | **The numbers of a game are tried out, and you pick.** No agent writes in a game's `experiments/` or its `tuning.json`, and none approves a plan, decides or abandons: `hooks/protect_tests.py`, `hooks/shell_guard.py`, `tools/experiment.py`. You do, in the conversation (`.claude/skills/run-experiment/`) or on the dashboard (`POST /api/experiment`). `python tools/checks.py <game> --controls C27`: every experiment is valid and within the limits in `studio.json`, its plan and its table are the ones the tool wrote, a decided one and its ticket agree, and `Assets/tuning.json` and the sample tape hold exactly what was applied last | ON | `tests/test_k_c27.py`, `tests/test_k_experiment_tool.py`, `tests/test_k_hook_experiments.py`, `tests/test_n_shell_guard.py` |
| C28 | Map contract | P6 | **You say what your game needs, and what of it is done.** No agent writes a game's `game-map.json`, and none marks a part: `hooks/protect_tests.py`, `hooks/shell_guard.py`, `tools/game_map.py`. You do, in the conversation (`.claude/skills/walk-the-map/`), or while the studio works by itself with your answer on the dashboard: the click marks the part itself, and the question says so (`tools/question.py`, `decides`). Your yes at the second and the third gate calls the parts good enough whose work is finished, and the card names them first (`POST /api/gate`). A ticket names every part that it builds. `python tools/checks.py <game> --controls C28`: the map in `catalog/game-map.json` is valid, a game marks only parts the map has, gives a reason for every "not needed", and calls no part done while work on it is open | ON | `tests/test_l_c28.py`, `tests/test_l_map_tool.py`, `tests/test_l_hook_map.py`, `tests/test_l_part_labels.py`, `tests/test_gg_parts.py`, `tests/test_n_shell_guard.py` |

C26 is not in the table. The number is kept for work plans per ticket, which are not built.

## What the controls that are ON cannot do

### The guards as a whole

A guard is a small program in `hooks/`, a hook. Claude Code starts it before an agent changes a file or runs a
command, and it can say no. C3, C5, C12, C14, C16, C19, C24, C25, C27 and C28 lean on guards, and a guard has to run.

- Claude Code starts the hooks from `.claude/settings.json` when it was itself started in this folder, or when you have
  brought it here from a terminal with `/cd` and the path of the folder. That was tried with 2.1.358. Started in a
  game's folder or in a ticket's copy it runs none of them. In the cloud they run only in a session with this one
  repository. With a second one, when one is added later, or in one of Claude's Projects, no hook runs. Nobody says so.
- What holds then: `/run-studio` does not begin. `tools/new_game.py` makes no game. `tools/worktree.py` makes no copy, so no ticket can be built. It believes nobody who says
  yes to one, and lands none. `tools/ticket.py` moves none to `qa` or `done`.
  The tools that write down a decision of yours refuse everybody, because they cannot
  tell who asks. Decide in a session with this one repository, on the dashboard, or in a terminal outside
  Claude Code. The checks run as always. Everything else in this table that names a hook is a written rule there.
  The tools go by a mark that the shell guard renews at every command, and believe it for 10 minutes. For so
  long they may not notice a second repository that is added later.
- When a hook cannot start, for example because Python is missing, the call is blocked (`onFailure` in
  `.claude/settings.json`). That was tried with Claude Code 2.1.358. An old version does not know that word and lets
  the call through.
- They see what an agent does. A person at the keyboard, in an editor or another terminal, is not
  covered by them, nor is a command that you type into Claude Code with `!` in front.
- `STUDIO_ROLE` is a word in the environment that the guards trust, not a proof of who somebody is. When
  it names no role, the session is held to the builder's rules.

### The shell guard

`hooks/shell_guard.py` reads a command before it runs. It is made against habit and haste, not against
somebody who sets out to deceive.

- It knows the usual ways to write a file, and looks into a line of Python or another language when the code
  stands in the command itself, or in a file that the same command writes and starts. It does not see what
  another program does that lies in a file: a script that was written before, or a build that writes. When such a
  script names the studio's tools, they are told which agent started it, unless it lies in the studio's own `tests`,
  `tools`, `dashboard` or `hooks`.
- A command that it cannot read is stopped for the builder, and for any agent when it names one of the
  studio's tools. Everybody else gets through. When `hooks/shell_words.py` or `hooks/protect_tests.py` is missing or
  broken, or a path cannot be judged, every agent is stopped, and your own conversation goes on.
- It follows what an ordinary command does and leaves the rest out on purpose, or it would never be finished. It
  does not see what a function of PowerShell is given, a script of PowerShell that the same command writes and
  starts, what is written through a link that the same command makes, or through a hard link, what `exec` runs or
  `os.open` opens in Python, C# that the same command writes for `dotnet run`, a build event on the command line of
  `dotnet`, what `7z`, `zip`, `split`, `script`, `ex -s` and other programs, or classes of .NET, write that it does not
  know, a path for git that begins with `:/`, a decision that a program sends over a raw socket, or what runs in a
  `tmux` that was started before. Bash's `!(a|b)` cannot be read. It does not look into an archive: the builder unpacks
  one into a folder such as `Assets/Art`, not over the whole game.
- It reads Bash and PowerShell. On a Mac, and for some on Linux, Claude Code runs the commands in zsh. An ordinary
  command does the same there, and what is different in it the guard knows, but for two things: the entries of a list
  are counted from 1, and a variable without quotes stays one word when there is a blank in it. What only zsh has, such
  as `zmv` or `^a.txt`, it does not see.
- What such a program writes in a ticket's copy is looked at again: `tools/worktree.py save` and `land` judge what has
  really changed there. What it writes in the studio's own files, or in the tests and the code of the game itself,
  `verify` and `land` notice as long as it is not committed. They do not look at the rest, such as the log (C16) or a
  game's requests and its map. Nor do they look at git's own settings: there a program can tell git to pass over a file, or
  to change files while it saves them or brings them together. And one that writes into git's own folder can do more, such
  as give the main branch itself another state. A hook of git runs only at `save` and at a push, and `save` names what one
  has changed.
- For Godot's own files (C24) it is C8 `--godot` that looks, for every role. It finds a broken file, not who wrote a
  sound one: a scene from another program goes through when Godot can load it and nothing in it is missing. Scenes
  and resources in a folder `addons/` it does not load.

### One by one

- **C1** sees that the two sections hold text. Whether the text is any good, QA and you see.
- **C3, C5, C12** hold the builder more than the others. Those are asked, in their own files, not to leave their
  field. Each of them, and the conversation, can change the code of a game itself without a ticket, a review or a
  check. Of these only the conversation can commit it. As long as nobody has, no ticket of that game lands. In a
  ticket's copy QA is refused it (C5): the builder's next save would take it in, and QA would judge its own code.
  An agent that is none of the studio's six counts as the builder from the moment it writes in a ticket's copy or
  names a ticket to `tools/ticket.py` or `tools/worktree.py`. Before that it is held only to what holds for all.
  `save` signs all that has changed in the copy for whoever asks. So what a builder's program left in a test can come
  in as QA's work: `save` lists such files, and QA has to look at them. While both are at work in one copy it
  signs for each only what is its own. A test is QA's then when a call of QA's has written it, as far as the hooks
  can read a call (`hooks/emit_event.py`). Any other is refused to both: to the builder as ever, and to QA until it
  has looked at it and says so by name. Code that a program of QA's own writes there nobody sees.
  What lies outside the studio, its games and their tickets' copies is nobody's: the builder may write there, also in
  a copy of the game that it made to try something.
- **C11**: nothing is refused: a heavy piece lands, and the ticket that mends it comes after. How fast a game is, nobody
  knows before it has run on a computer with a graphics card. How many draws and triangles a laptop can take is reckoned
  and not measured: `catalog/pulse.json` says so for each number. What the recording that is measured never comes to, such
  as a place without a walk, is not seen.
- **C12**: a ticket that its builder has left in `blocked` goes to `review` without another builder only when nothing
  but tests has changed since that builder's last save and every check has passed on the copy as it stands, in Godot too
  (`tools/ticket.py`). It goes by the log for that, and QA's yes runs every check once more.
- **C12**: a builder belongs to the first ticket whose copy it writes in or that it names to a tool, for as long as
  it lives. Every role but the builder can move a ticket to `done` with `tools/ticket.py`, and can write by hand in a
  ticket's file. That you gave it up no agent writes there (`hooks/protect_tests.py`), but one could take it out by hand.
- **C7, C8, C9** do not say that a game is fun, nor that it looks right. C8 starts the game without a window: it
  proves that the game runs, takes keys and saves a bug bundle. The unit tests run in the same program
  as the rules they test. C7 knows the usual ways to bend that program, not every way.
- **C7, C8, C9 in a ticket's copy**, run by hand, take a build or an import of the last run again when nothing that it was made of
  has changed. That answer is for the agent at work. Nothing of an earlier build counts for what lets a ticket into the game:
  `verify`, `land` and the checks on GitHub begin from nothing, and so does every check of the game itself.
- **C8** starts Godot only with `--godot`. Without that option the run looks at the rules alone and can still end in
  PASS. Its line then says `not started in Godot`. With the option, and without Godot on this computer, the run ends in
  INCOMPLETE. A red test of the rules does not keep Godot from starting: the check fails, and its line says both. Nobody
  sees a colour without a window, so the line also counts the tests of the boot test that `leave out what only a window
  shows`. C8 finds nearly all code that makes Godot's names; the head of `tools/godot_names.py` says what it
  cannot see.
- **C14** counts calls and minutes, not money. The calls are those of the builder alone, also those that failed or were
  refused. The minutes are each agent's own, and never yours or those of the conversation with you. Between two calls ten
  minutes count at most, so a night in which the computer slept stops nobody, and nothing counts between the end of an
  agent and the moment when the conversation goes on with it. C14 is asked before an edit and a command:
  an agent that only reads is not stopped, nor is a command that runs already. Both are counted on this machine: on
  another one they begin at 0. After a limit ten calls more go through, for saving the work and handing it back. The
  builder goes on when you have given the ticket as many calls again, with a click where the studio asks about it, or in
  the conversation (`python tools/ticket.py more-steps`): this counts for the one ticket and can be said again. The number
  for all of them stands in `studio.json`. After the clock a fresh agent goes on, with a clock of its own. A studio that
  works by itself has no limit but the one of your plan, until you hold it or end it.
  It also goes on when the count cannot be read. But a guard whose own file is broken stops every edit and every
  command, whoever asks, until it is mended (`README.md` says how).
- **C16** keeps what was decided. The second file is not in git: which tool was called when is gone with
  the machine. In the cloud a line that was not committed and pushed is gone too.
  Whoever gets past the guards can write a line into either file, also one that says that you approved, or that QA said yes.
  What a command said is not kept, because it can hold a password.
- **C19, C25, C27, C28** take the word of whoever gives the command, and so does C12 when you give a ticket up or take it
  up again. The conversation you talk to writes down what you said and is not stopped: it is told never to guess a yes, and
  never to say QA's yes itself (`verify`, C12, counts there as yours). The dashboard answers only this computer and refuses a
  request that comes from another page, but it cannot
  tell an agent's shell command from the person's click. The shell guard and the tools stop the agents they can see. A
  click counts only for what the page showed: when somebody changed it in between, it is refused.
- **C3, C19** while the studio works by itself: about its own programs, limits, settings and files it asks you nothing.
  `tools/question.py` refuses a question that names them, one whose yes would not go through at that moment, and a second one
  about a piece when the last answer came to nothing and nothing is new since. It goes by the words, so a question that
  says the same in others still comes. What is put aside for such a reason stands on the page until the studio is newer
  (`python tools/studio_events.py fault`). Whether that one mends it, only the next try shows.
- **C19** while the studio works by itself: the conversation reads your answer and acts on it, and no tool sees whether it has
  understood you. That nobody is there stands in `.studio/run.json`. The guards stop whoever wants to change that file, but not
  a script that was written before. What you type into that conversation counts as your word, as in any other. A question that
  Claude Code itself shows in its window you can answer only there. The page says so, and after about two minutes the answer is
  no. In another mode than "Auto" that happens three times, and the next question waits until you come.
- **C21** plays again what the rules of the game did. A fault in the picture or in the keys leaves no trace in a
  tape; there the picture and the log of the bundle have to do. A bundle lies only on the computer where F9
  was pressed. Git leaves it out, because its log can name folders of that computer.
- **C24** says who may write a scene, not whether it is right. When one was written past the guards, C8 `--godot` finds
  it only if it is broken. A script that `edit` runs can write anywhere on the computer; only what it changes in the
  game is looked at. An edit that the `deny` list stops leaves no line in the log. That list knows only the studio's own folder: for a
  game that lies somewhere else the hooks stand alone.
- **C25, C28** do not say whether a request was a good idea, or a part good enough. The conversation and a person
  can write a request or a game's map by hand. C25 reports a request that was approved in that way, or changed after
  you had approved it. C28 takes a mark as it stands.
- **C27** does not judge an experiment's answer. The table comes from a scripted player and holds averages.
  Which variant is better, you say after playing.
- **C28** does not mend a game when `catalog/game-map.json` changes. `python tools/game_map.py affected` lists the
  games that still name a part that is gone.

## How to turn a control on

Say to Claude, for example: "Turn C15 on, as `CONTROLS.md` says." It then does this:

1. Read its row: it says what is there already.
2. If it has a file (C6 `.claude/agents/reviewer.md`, C20 `templates/docs/kill-criteria.md`), make a tool ask for it, so that the
   step cannot be left out. `tools/worktree.py land` is the place for what a ticket must have.
3. If it needs code (C2, C10, C11, C13, C15, C17, C18, C22, C23), add a hook or a check in `tools/checks.py`, with the
   number of the control and the principle in the head of the file. Prefer that to a sentence in a prompt (P3).
   C4 also needs a place that no agent can read. Another folder on the same computer is not one: agents run as you.
4. Write a test in `tests/` that shows it stopping what it should stop, and letting through the rest.
5. Change its row here from off to ON, name the test, and write down what it cannot do.
6. Add an entry to `PLAYBOOK.md`: what made you do it and what changed (P7).
