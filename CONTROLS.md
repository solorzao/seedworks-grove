# Controls

Each control holds one rule of the studio and implements a principle from `PRINCIPLES.md`. The
numbers are those of Seedworks Studio, so a number means the same rule in both.

A control is ON when something runs without anyone remembering it (a hook, a tool, a check), or, for
the decisions of a person, when the step is part of the normal way of working; and when a test shows it.
Off means that it is designed and not active. The last column then says what should make you switch it on.

What a control that is ON cannot do stands below the table. Read that part too.

| ID | Name | Principle | What enforces it here | Status | Shown by; or, for one that is off: turn it on when |
|----|------|-----------|-----------------------|--------|------|
| C1 | Ticket contract | P1 | `tools/ticket.py move` lets a ticket into no stage but `backlog` and `blocked` while Acceptance criteria or Out of scope is empty. `tools/worktree.py create` makes no copy for a ticket in `backlog`, and `land` lets none in that has lost one of the two | ON | `tests/test_a_tickets.py`, `tests/test_a_worktree.py` |
| C2 | Traceability commit -> ticket -> spec | P1 | Half of it is here: `tools/worktree.py save` ends every commit with the lines `Studio-Ticket:` and `Studio-Role:`, and a ticket names its `spec_ref`. Nothing refuses a commit without them | off | You cannot answer "why does this code exist?" for a recent change. |
| C3 | Spec change control | P1 | The builder may not write the game's `docs/`, `requests/`, `experiments/`, any `game.json`, `studio.json`, `tuning.json` or `game-map.json`, what agents are told (any `.claude/`, `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.mcp.json`), or the studio's own `hooks/`, `tools/`, `catalog/`, `templates/`, `dashboard/` and `log/`. `hooks/protect_tests.py` holds that for the edit tools, `hooks/shell_guard.py` for shell commands, `tools/worktree.py save` and `land` for what really changed. `tools/request.py`, `tools/experiment.py`, `tools/game_map.py` and `tools/ticket.py` refuse the builder the commands that write such files | ON | `tests/test_a_protect.py`, `tests/test_j_hook_failclosed.py`, `tests/test_k_hook_experiments.py`, `tests/test_l_hook_map.py`, `tests/test_n_shell_guard.py`, `tests/test_a_worktree.py` |
| C4 | Holdout scenarios in a separate private repo | P2 | nothing yet; a second repository of tests that the builder never sees | off | Builder-passing tests keep missing bugs that a person finds. |
| C5 | Test protection | P2 | As for C3, for `tests/`, `SimTests/` and `Assets/Tests/`, and in any folder for a file that says how the tests are built (`*.csproj`, `*.props`, `*.targets`, `*.rsp`, `*.user`, `global.json`, `nuget.config`). `tools/checks.py` and `tools/experiment.py` build `SimTests` from its own project file alone, in a new folder each time | ON | `tests/test_a_protect.py`, `tests/test_n_shell_guard.py`, `tests/test_a_worktree.py`, `tests/test_c_checks.py` |
| C6 | Fresh-context review | P2 | `.claude/agents/reviewer.md`, a step of `/build` for every ticket. No tool refuses a ticket that had no review | off | A bug escapes that a second reader of the change would have caught. |
| C7 | Static gate | P3 | `python tools/checks.py <game> --controls C7`: builds the rules and their tests with warnings as errors, reads `Assets/Sim` for what the rules must not use, `game.json` against `tools/game_schema.py`, and that against Godot's own project (`tools/project_facts.py`) | ON | `tests/test_c_checks.py`, `tests/test_f_project_facts.py` |
| C8 | Boot smoke | P3 | `python tools/checks.py <game> --controls C8 --godot`: the unit tests of the rules, 600 steps of play, then the game itself in Godot without a window (`tools/godot_run.py`, `Assets/Tests/BootTest.cs`), and no code that makes Godot's names while it runs (`tools/godot_names.py`). Each part passes only when it says how much it ran | ON | `tests/test_c_checks.py`, `tests/test_godot.py`, `tests/test_godot_names.py` |
| C9 | Determinism check | P3 | `python tools/checks.py <game> --controls C9`: every recorded game in `tests/tapes/` is played twice, in two programs, and must end in the state that `tests/expected.json` names | ON | `tests/test_c_checks.py` |
| C10 | Scripted playthrough | P3 | nothing yet; a tape that plays a whole level and checks how it ends | off | You have a level or loop long enough that testing by hand is a chore. |
| C11 | Performance budget | P3 | nothing yet; limits for the time of a frame and a step | off | The picture stutters during playtests, or the steps get slow. |
| C12 | Worktree isolation | P4 | One ticket, one copy, one branch, one way back: `tools/worktree.py`. `create` makes no copy in a session without guards. The builder writes only in its ticket's copy, and nothing in a `.git` (`hooks/protect_tests.py`), moves a ticket only to `building`, `review` and `blocked` (`tools/ticket.py`), and may not push, merge or change branches (`hooks/shell_guard.py`). No agent may push with force, or write the line `Studio-Role:` that says whose work a commit is. `land` lets in only what QA, the reviewer or the person said yes to, after every check has passed on exactly that, and never does it for the builder | ON | `tests/test_a_worktree.py`, `tests/test_a_protect.py`, `tests/test_a_who.py`, `tests/test_n_shell_guard.py` |
| C13 | Scoped permissions per role | P4 | `.claude/settings.json` says what may run without a question and what nobody may edit, the same for every role. Nothing sets it per role | off | An agent touches files or runs commands outside its role. |
| C14 | Budgets / circuit breakers | P4 | `hooks/budget_guard.py` stops the builder after `budgets.tool_calls_per_ticket` calls for one ticket (`studio.json`; 150 when that cannot be read). Saving the work and moving the ticket to `blocked` still go through. The builder cannot edit the number or the log it is counted from (C3, C16) | ON | `tests/test_a_budget.py`, `tests/test_j_hook_failclosed.py` |
| C15 | Diff size limit | P4 | nothing yet; a landing refused when a ticket changes more than N lines | off | Tickets come back too large to review in one sitting. |
| C16 | Event log | P5 | `hooks/emit_event.py` and the tools write it, `tools/studio_events.py` reads it. `log/events.jsonl` keeps what was decided and is in git; `.studio/trace.jsonl` holds what can be measured again and is not. `.studio/kept.jsonl` holds the first once more, so that no git command takes a decision away. Nobody edits any of them, in any role: `hooks/protect_tests.py`, `hooks/shell_guard.py` | ON | `tests/test_b_events.py`, `tests/test_a_emit.py`, `tests/test_d_fallback_append.py`, `tests/test_a_protect.py` |
| C17 | Evidence packs | P5 | nothing yet; a bundle per ticket with checks, results and pictures | off | A gate brief cannot be checked against the log alone. |
| C18 | Reproducible builds / pinned engine | P5 | Half of it is here: C7 fails when the version of Godot is not the same in the three places that name it, and C8 `--godot` when another Godot is started. The version of .NET is not pinned, and no two builds are compared | off | A build differs between machines, or after an update of .NET. |
| C19 | Four human gates | P6 | `/gate` and the `producer` write the brief; the person decides, in the conversation or on the dashboard (`POST /api/gate`). `hooks/shell_guard.py` and `tools/studio_events.py` stop every agent that tries to record a decision | ON | `tests/test_n_shell_guard.py`, `tests/test_b_events.py`, `tests/test_b_server.py`, `tests/test_m_dashboard.py` |
| C20 | Kill criteria written at concept gate | P6 | `templates/docs/kill-criteria.md` lies in every new game; nothing asks whether it was filled in | off | You catch yourself continuing a game out of habit. |
| C21 | Bug-to-regression | P7 | F9 in the game saves a bug bundle that plays the bug again. `/bug` and `.claude/agents/qa.md`: first a test that fails because of it, then the fix. C8 `--godot` makes such a bundle, plays its tape again and fails when it ends in another state | ON | `Assets/Tests/BootTest.cs` in the game, `tests/test_godot.py` |
| C22 | Escape review | P7 | nothing yet; for each bug found after a gate, note which control should have caught it | off | The first bug escapes past a gate. |
| C23 | Factory metrics | P7 | nothing yet; how often something was blocked, escaped or done twice, from the log | off | You have two or more finished games' worth of events. |
| C24 | Scene safety | P3 | Nobody, in any role, writes by hand what only Godot writes: `project.godot`, `project.binary`, `*.tscn`, `*.scn`, `*.tres`, `*.res`, `*.import`, `*.uid`, `export_presets.cfg`, `override.cfg` and anything in `.godot/`. `hooks/protect_tests.py`, `hooks/shell_guard.py` and the `deny` list in `.claude/settings.json`. They change through `python tools/godot_run.py edit <game> <script.gd>`. C8 `--godot` lets Godot save each once more and fails when something else comes out | ON | `tests/test_a_protect.py`, `tests/test_n_settings.py`, `tests/test_n_shell_guard.py`, `tests/test_godot.py` |
| C25 | Request contract | P1 | `tools/request.py`, `tools/request_schema.py`, `catalog/godot/`; `python tools/checks.py <game> --controls C25`: every catalog topic and every request is valid, an approved request lists its tickets, each promised outcome stands in a ticket, and a ticket names only an approved request that lists it. Only the person's yes leads to `approve`: in the conversation (`.claude/skills/refine-request/`) or on the dashboard (`POST /api/request`). `hooks/shell_guard.py` and the tool stop every agent | ON | `tests/test_i_c25.py`, `tests/test_e_catalog.py`, `tests/test_h_request_tool.py`, `tests/test_n_shell_guard.py` |
| C27 | Experiment contract | P6 | `tools/experiment.py`, `tools/experiment_schema.py`; `python tools/checks.py <game> --controls C27`: every experiment is valid and within the limits in `studio.json`, its plan and its table are the ones the tool wrote, a decided one and its ticket agree, and `Assets/tuning.json` and the sample tape hold exactly what was applied last. Only the person's yes leads to `approve`, `decide` and `abandon` (`.claude/skills/run-experiment/`). `hooks/shell_guard.py` and the tool stop every agent | ON | `tests/test_k_c27.py`, `tests/test_k_experiment_tool.py`, `tests/test_k_experiment_schema.py`, `tests/test_n_shell_guard.py` |
| C28 | Map contract | P6 | `tools/game_map.py`, `tools/map_schema.py`, `catalog/game-map.json`; `python tools/checks.py <game> --controls C28`: the map is valid, a game marks only parts the map has, gives a reason for every "not needed", and calls no part done while work on it is open. Only the person's own words lead to `mark`, `done` and `reopen` (`.claude/skills/walk-the-map/`). `hooks/shell_guard.py` and the tool stop every agent | ON | `tests/test_l_c28.py`, `tests/test_l_map_tool.py`, `tests/test_l_map_schema.py`, `tests/test_l_part_labels.py`, `tests/test_n_shell_guard.py` |

C26 is not in the table. The number is kept for work plans per ticket, which are not built.

## What the controls that are ON cannot do

### The guards as a whole

C3, C5, C12, C14, C16, C19, C24, C25, C27 and C28 lean on hooks, and a hook has to run.

- Claude Code starts the hooks from `.claude/settings.json` when it was started in this folder. In the cloud
  it does so only in a session with this one repository. With a second repository, or when one is added
  later, no hook runs, and nobody says so.
- What holds then: `tools/worktree.py` makes no copy, so no ticket can be built. It believes nobody who says
  yes to one, and lands none. A tool that writes down a decision of yours refuses everybody, because it cannot
  tell who asks. Decide in a session with this one repository, on the dashboard, or in a terminal outside
  Claude Code. The checks run as always.
  Everything else in this table that names a hook is a written rule in that session.
  The tools go by a mark that the shell guard renews at every command, and believe it for ten minutes. For so
  long they may not notice a second repository that is added later.
- When a hook cannot start, for example because Python is missing, the call is blocked (`onFailure` in
  `.claude/settings.json`). An old version of Claude Code does not know that word and lets the call through.
- They see what an agent does. A person at the keyboard, in an editor or another terminal, is not
  covered by them, nor is a command that you type into Claude Code with `!` in front.
- `STUDIO_ROLE` is a word in the environment that the guards trust, not a proof of who somebody is. When
  it names no role, the session is held to the builder's rules.

### The shell guard

`hooks/shell_guard.py` reads a command before it runs. It is made against habit and haste, not against
somebody who sets out to deceive.

- It knows the usual ways to write a file, and looks into a line of Python or another language when the code
  stands in the command itself. It does not see what a program does that lies in a file: a script that
  was written first and started afterwards, or a build that writes.
- A command that it cannot read is stopped for the builder, and for any agent when it names one of the
  studio's tools. Everybody else gets through.
- For the builder that gap is closed later: `tools/worktree.py save` and `land` look at what has really
  changed. For Godot's own files (C24) it is C8 `--godot` that looks, for every role. It passes over what it
  cannot compare: `*.scn` and `*.res`, `export_presets.cfg`, `override.cfg`, and a folder `addons/`.

### One by one

- **C1** sees that the two sections hold text. Whether the text is any good, QA and the person see.
- **C3, C5, C12** hold the builder. The other roles are asked, in their own files, not to leave their field.
  An agent that is none of the studio's six counts as the builder from the moment it writes in a ticket's copy or
  names a ticket to `tools/ticket.py` or `tools/worktree.py`. Before that it is held only to what holds for all.
  `save` signs all that has changed in the copy for whoever asks. So a test that a builder's program changed can
  come in as QA's work: `save` lists such files, and QA has to look at them.
  A folder that belongs neither to the studio nor to a game is nobody's: the builder may write there.
- **C12**: a builder belongs to the first ticket whose copy it writes in or that it names to a tool, for as long as
  it lives. Every role but the builder can move a ticket to `done` with `tools/ticket.py`. The game itself changes
  only through `land`.
- **C7, C8, C9** do not say that a game is fun, nor that it looks right. C8 starts the game without a window: it
  proves that the game runs, takes keys and saves a bug bundle. The unit tests run in the same program
  as the rules they test. C7 knows the usual ways to bend that program, not every way.
- **C8** needs `GODOT_BIN` for its second half. Without it the run ends in INCOMPLETE, never in PASS. It finds
  nearly all code that makes Godot's names; the head of `tools/godot_names.py` says what it cannot see.
- **C14** counts calls, not money or time. It stops the builder, and a session that was started with
  `STUDIO_TICKET`; nobody else. The count lies on this machine: on another one it begins at 0, unless the ticket
  had used up its calls already. That is kept in the log, and only a higher number in `studio.json` lets the
  builder go on.
- **C16** keeps what was decided. The second file is not in git: which tool was called when is gone with
  the machine. So is the second copy of the first: in the cloud a line that was not committed and pushed is gone.
  Whoever gets past the guards can write a line into either file, also one that says that QA said yes.
  When a line cannot be written, `tools/ticket.py` and `save` say so, and `verify` stops; every other tool goes on
  without a word.
  A password in a command is cut out when a word such as `password` or `token` stands before it, and
  otherwise not.
- **C19, C25, C27, C28** take the word of whoever gives the command. The conversation you talk to writes down what
  you said and is not stopped: it is told never to guess a yes, and never to say QA's yes itself (C12: `verify`
  typed there counts as yours). The dashboard answers only this computer and refuses a request that comes
  from another page, but it cannot
  tell an agent's shell command from the person's click. The shell guard and the tools stop the agents they can see. A
  click counts only for what the page showed: when somebody changed it in between, it is refused.
- **C21** plays again what the rules of the game did. A fault in the picture or in the keys leaves no trace in a
  tape; there the picture and the log of the bundle have to do. A bundle lies on the computer where F9
  was pressed until somebody commits it, and its log can name folders of that computer.
- **C24** says who wrote a scene, not whether it is right. A script that `edit` runs can write anywhere on the
  computer; only what it changes in the game is looked at.
- **C25, C28** hold records to each other. They do not say whether a request was a good idea, or a part good
  enough. Nor do they ask who said yes: every role but the builder can write in the files of `requests/` and in
  `game-map.json`, and there the word `approved` or a mark counts, whoever put it. (C27 notices when a plan is no
  longer the one that was approved.) A ticket's `part:` line can be edited by hand too.
- **C27** does not judge an experiment's answer. The table comes from a scripted player and holds averages.
  Which variant is better, you say after playing.
- **C28** does not mend a game when `catalog/game-map.json` changes. `python tools/game_map.py affected` lists the
  games that still name a part that is gone.

## How to turn a control on

1. Read its row: it says what is there already.
2. If it has a file (C6 `.claude/agents/reviewer.md`, C20 `templates/docs/kill-criteria.md`), make a tool ask for it, so that the
   step cannot be left out. `tools/worktree.py land` is the place for what a ticket must have.
3. If it needs code (C2, C10, C11, C13, C15, C17, C18, C22, C23), add a hook or a check in `tools/checks.py`, with the
   number of the control and the principle in the head of the file. Prefer that to a sentence in a prompt (P3).
   C4 also needs a place that no agent can read. Another folder on the same computer is not one: agents run as you.
4. Write a test in `tests/` that shows it stopping what it should stop, and letting through the rest.
5. Change its row here from off to ON, name the test, and write down what it cannot do.
6. Add an entry to `PLAYBOOK.md`: what made you do it and what changed (P7).
