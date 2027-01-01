# Playbook

Lessons learned while running the factory (P7). Add an entry when a failure, an escape or a
surprise teaches something that should change the factory or how it is used. Newest first.

What was learned in Seedworks Studio and holds here too stands in a part of its own at the end.

## Entry format

```
### YYYY-MM-DD short title
- Project / ticket: <slug>, <T-0000 or none>
- What happened: <facts, with event-log or file references>
- Why it got through: <which control was missing, off, or too weak>
- Change made: <code, control turned on, prompt change; or "none, because ...">
- Control(s) affected: <C#>
```

## Entries

### 2027-01-01 an agent asked the same question for more than an hour
- Project / ticket: a frog game of a trial, T-0028
- What happened: while QA judged the ticket, Godot itself crashed in two tests of the game, one minute apart. To find out how often that
  happens, QA wrote a program of its own that plays the game's tests again and again, and then sat waiting for its numbers. It still sat
  there when the trial was ended, 79 minutes after it had begun. The ticket waited, and all that stood behind it, and no number could
  have changed anything about the ticket.
- Why it got through: C14 counted the calls of the builder and nothing else. No agent was ever told how long it had been at work.
- Change made: every agent of the studio has a clock (`hooks/budget_guard.py`). After 45 minutes of work it is told to come to an end,
  after 90 only saving and handing back go through, and a fresh agent goes on. And a part of the boot test in which Godot crashed by
  itself is played once more by the tool, which says so, in place of an agent that wonders about it.
- Control(s) affected: C14, C8

### 2027-01-01 a crash is another one on every computer
- Project / ticket: studio, none
- What happened: a test crashed Godot on purpose and held word for word what our tool says then. Where it was written it was green each
  time. On GitHub's machines it was red four times in one evening: another exit code, other last words, a Godot that never ended, and one
  that crashed without a word.
- Why it got through: the test held two things in one, what the tool makes of a crash, and what a computer happens to do in one.
- Change made: the real crash is judged only by what the tool decides: played once more or not, green or red, and what was kept. Each way
  in which it can end is told to the tool by a pretended Godot, which is the same everywhere (`tests/test_godot.py`).
- Control(s) affected: C8

### 2026-12-31 the first thing to play came after half an hour, and then it was one corner
- Project / ticket: studio, none
- What happened: from the idea of a game to the first bit that could be played it took 27 to 36 minutes, and the person said yes to a
  plan that they could only read. Two trials showed that one agent makes a small game of an idea in twelve minutes, whole from its
  beginning to its end. What cost them most were pictures of it: a run of the game takes a minute or two, and twice they waited for
  one that never came. What helped most was a stand-in that played the rules without Godot, right at the beginning.
- Why it got through: every step was right in itself, plan, tests, code, review. Nobody had asked when somebody plays for the first time.
- Change made: right after the first answers the studio makes a sketch: a ticket of its own kind, in a copy of its own, without tests,
  which never lands (`tools/sketch.py`, `.claude/skills/build/sketch.md`). The plan is written from it and from what the person says
  about it, and the real game is built with tests as always. What was not seen yet: whether that makes the plan better.
- Control(s) affected: C12, C19

### 2026-12-27 every step looked right, and what came of them did not
- Project / ticket: studio, none
- What happened: after the two entries below, readers set out once more to change the tests past QA with nothing but git's
  ordinary commands, and found more than twenty further ways. An older state of the game was merged in after a newer one,
  so that git took back a test of today. A new file looked like a test that had moved, and git carried the change into it. QA
  saved a test on top of what a program had left there, and then the program made the file what it had been before.
- Why it got through: each commit was judged as a step from the one before. A step can look right in itself, and there
  is no end to the ways of putting steps together. Every mend had closed the ways that were known.
- Change made: `verify` and `land` judge the end. They work out what the ticket would bring into the game, and what it ought to:
  its history once more, with only those changes that their author may make, and of a file that ought to be something else
  only when the author had that in front of them too. Whatever else would land in the tests is refused, and nobody has to
  know how it came in. `tests/test_a_guard_ways.py` keeps the ways that were found, and honest work that looks like one of
  them. Two more tests go through random histories: `tests/test_a_guard_states.py` compares the end with a model of what is
  right, and `tests/test_a_guard_words.py` asks who has written each line.
- Control(s) affected: C5, C12

### 2026-12-27 what a merge leaves out, nobody has written
- Project / ticket: studio, none
- What happened: the check of a ticket's commits passed over those of which nothing had come along, so that the version of
  one computer could be left out as a whole. A reader made two merges by hand: the first took back a test that the main
  version had changed, the second hid the first, and the ticket got its yes. Three ways were older: a merge of three
  sides at once, a commit whose text held the sign at which a list is taken apart, and a change that git carried into a
  test, because the other side had moved the file to there.
- Why it got through: every commit was compared with what git makes of the sides before it, and that counted as nobody's
  work. The tests had one merge at a time.
- Change made: only what qa, the reviewer or the person has left out with a save is passed over. What git carries into a
  file that is not the builder's, somebody has to decide. git is asked without what somebody put in the place of a commit,
  and without hooks but for a save, which names what one has changed. `tests/test_a_guard_states.py` makes up histories by
  chance, with a model beside it that says what is right in each, and it found two more ways. After a change to the guard
  let it run for some minutes.
- Control(s) affected: C5, C12

### 2026-12-27 a mend can lose what the fault did not
- Project / ticket: studio, none
- What happened: after the mend of "what git puts aside for a moment" (below), words that no commit held were gone from
  their file when GitHub had given that file another name. Before the mend git had carried them along.
- Why it got through: the mend was tried against everything that the readers had found, and against nothing else. The reader
  who checked it brought files into random states instead: changed, renamed, deleted, replaced by a folder, half committed.
- Change made: `tools/carry.py fetch` compares what every file will be with what it has to be, and stops before it when git
  would not get there. Such a program is one of the tests now (`tests/test_a_carry_states.py`), and it can go on with new
  states as long as it is let: it found two more that git itself gets wrong. After a mend run it for some minutes, for a
  mend is as new as the fault was.
- Control(s) affected: C12

### 2026-12-26 a way out that is printed was never gone to its end
- Project / ticket: studio, none
- What happened: a ticket had gone on at home and in the cloud, and `tools/carry.py fetch` printed three ways to go on: with
  both, with the one, with the other. When another ticket had landed in the cloud meanwhile, as in every good night, two of
  them ended at a save that was refused. In a game with a repository of its own nothing would have refused it, and the
  landing would have taken the other ticket's work out of the game again.
- Why it got through: the tests ran each printed line, but in a studio where nothing else had happened. A small program found
  it: it lets two computers do random things, runs what is printed, and looks for every word that was written.
- Change made: one command for it, `tools/carry.py settle`, which brings in the newest main version first. The tests go each
  way up to the landing, with and without such a night.
- Control(s) affected: C12

### 2026-12-26 what git puts aside for a moment is lost when something happens in that moment
- Project / ticket: studio, none
- What happened: three readers tried to lose work between home and the cloud. `tools/carry.py fetch` had git put aside what
  no commit held while it wrote the files (`merge --autostash`). When the computer went off just then, another program had
  one of the files open, or a tool wrote an event, that work was out of its files, and the next fetch said that everything
  was there.
- Why it got through: in every test each command ran to its end, with nobody else at work.
- Change made: a file that only this computer has changed is not touched any more. One that both have changed holds both
  texts before git begins. What git is about to write is noted first, and the next command ends what was cut off. The
  tests cut a fetch off at eight points, write events meanwhile, and compare every file of the studio afterwards.
- Control(s) affected: C12

### 2026-12-26 a table of cases holds only what somebody thought of
- Project / ticket: studio, none
- What happened: two readers tried to get past the shell guard with ordinary commands, and 21 of their findings were
  right. After those were mended, a small program put expressions of `find` together at random, asked the real `find`, and
  compared. The guard misread 567 of 11,867, among them commands that delete. After the next mends it was 1 of 11,443.
  Then the same was done with whole commands, in a real Bash and a real zsh. Of 1,770 with a condition in them, such as
  `[ -n "$1" ] && to=$1`, the guard missed what 474 write, and now 53. Names taken from "the newest folder" it missed too.
- Why it got through: every row in the tables of the tests was a command that one of us had had in mind.
- Change made: the guard goes through find's tests as find itself does. `tests/test_n_shell_guard.py` puts 400 expressions
  together and asks the computer's own `find`, the same ones each time, on Linux and on a Mac. Where a real program can be
  asked, ask it, with more than you can think of.
- Control(s) affected: C3, C5, C12

### 2026-12-26 work on one computer does not know what the other one did
- Project / ticket: a throwaway studio, T-0005 to T-0009
- What happened: agents built through a night in a pretended cloud, with a person's evening at home before it and the
  morning after. A ticket that had gone on in the cloud was gone on with at home from its older state, and nothing said
  so. A clone in the cloud held the newest 50 commits only, so why a ticket was blocked could not be found there.
- Why it got through: every tool was tried on one computer, with the whole history.
- Change made: `tools/carry.py` carries the work through GitHub, tickets that are half built too, and says what it could
  not take along. `tools/worktree.py update` and `save` stop when the other computer is further, and `/build` says how a
  night goes.
- Control(s) affected: C12

### 2026-12-26 a game's test can fail because the computer was busy
- Project / ticket: `templates/godot-game`, none
- What happened: on GitHub's Mac the boot test of Pong failed in one of three runs. It let go of a key and looked at the
  paddle after a certain time. One frame had taken longer than that, so the game had not seen yet that the key was up.
- Why it got through: on the machine where it was written no frame takes that long, and there it had always passed.
- Change made: every wait in the boot test lasts three frames at least, however long they take. A test waits for what it
  wants to see, not for a time in which it ought to have happened.
- Control(s) affected: C8

### 2026-12-25 a document can say what the code never did
- Project / ticket: studio, none
- What happened: two reviewers held these documents against the code, sentence by sentence. More than a dozen
  sentences were false. One said that every tool refuses a decision when it cannot tell who asks; the tools for the
  map and for experiments wrote it down. Then ten false facts were put in on purpose, and the test noticed none.
- Why it got through: the test asked whether what a document names is there, not whether what it says about it is true.
- Change made: the sentences were mended or cut. `tests/test_n_documents.py` now asks the guards, the tools and the
  checks themselves about what matters most: who decides, who may write what, and what a PASS stands for. Before you
  write that something is always or never so, write the test.
- Control(s) affected: C8, C12, C14, C16, C19, C27, C28

### 2026-12-25 "saved" was said, and git had nothing
- Project / ticket: a throwaway studio, R-0001
- What happened: for the first time real agents took a wish from the person's words into a game. The person approved
  it, and the answer was "approved and saved". The request, its four tickets and the line in the log were in no
  commit. In the cloud they would have gone with the computer.
- Why it got through: the texts said how a decision is written down, and left it to the agent to think of git.
- Change made: what writes down a decision ends with a commit of exactly those files.
  `tests/test_n_words_of_agents.py` holds the commands to that.
- Control(s) affected: C16, C19, C25

### 2026-12-25 git can take a decision out of the log
- Project / ticket: studio, none
- What happened: tried in a scratch studio. A yes at a gate stood in `log/events.jsonl` and was not committed
  yet. After `git stash`, and after `git restore .`, it was gone, and nothing said so.
- Why it got through: the log is in git so that it outlives a machine in the cloud. What git keeps, it can also
  put back to an older state.
- Change made: every line of that log is written a second time, to `.studio/kept.jsonl`, which git leaves alone.
  Both are read as one, and what is missing in the first is put back (`tools/factory_common.py`).
  `hooks/shell_guard.py` stops the usual git commands that would throw lines of the log away, not every one.
- Control(s) affected: C16, C19, C25

### 2026-12-25 a guard that cannot start lets the write through
- Project / ticket: studio, none
- What happened: tried in Claude Code 2.1.358, in a throwaway folder. A hook was named whose program
  could not start, as on a computer without Python. The write went through, and nobody was told.
  Every guard of the studio would have been off there, while every text said that it was on.
- Why it got through: the file guard of Seedworks Studio blocks when something goes wrong inside it. That a
  guard does not even begin was never tried.
- Change made: every guard in `.claude/settings.json` carries `"onFailure": "block"`. With it the same
  try was blocked. An older Claude Code does not know the word and still lets the call through.
  `tests/test_n_settings.py` fails when a guard has no such line or names a file that is not there.
- Control(s) affected: C3, C5, C12, C14, C16, C19, C24

### 2026-12-25 the shell goes past a guard that watches the edit tools
- Project / ticket: studio, none
- What happened: agents often change a file with `sed -i`, `cat > file` or a line of Python, and their
  own program tells them to. The guard that keeps the builder out of the tests was asked only for the
  edit tools. It saw none of that.
- Why it got through: the rule was tied to a tool and not to the file. Seedworks Studio knew the gap and
  had it written down as open.
- Change made: `hooks/shell_guard.py` reads a command before it runs, finds the files it would write
  and asks the same rules about them. It knows the usual ways and not every way. So `tools/worktree.py save`
  and `land` look once more at what has really changed in a ticket's copy, and `verify` and `land` at what is not
  committed outside it. Rules in `.claude/settings.json` are a second net for the files of C24 and the log: tried,
  they stop `>>`, `sed -i`, `tee` and `cp`, and not a line of Python.
- Control(s) affected: C3, C5, C12, C16, C24

### 2026-12-25 in the cloud the guards can stay away without a word
- Project / ticket: studio, none
- What happened: in the cloud, Claude Code runs the hooks of a repository only when the session was
  started with that one repository and no other was added (its documentation). Seen in the session that
  built this piece: it held two repositories, one of them with hooks, and none of them ever ran.
  Seedworks Studio keeps every game in a repository of its own. Working on a game in the cloud would
  mean two repositories, and no guard at all.
- Why it got through: a guard that does not run cannot say so.
- Change made: games live in `games/` inside this repository. The shell guard leaves a mark for each session
  it runs in, and `tools/worktree.py create` makes no copy for a ticket when the mark is missing:
  no guards, no work. `README.md` says to choose this one repository and no other. The mark counts
  for 10 minutes, so a second repository that is added later is noticed too, a little late.
- Control(s) affected: C12, and through it C3, C5, C14, C16, C19, C24

### 2026-12-25 a text where Godot wants a name can freeze the game
- Project / ticket: `templates/godot-game`, none
- What happened: found in long runs of Pong, made because of an open report. With .NET forced to clean up its
  memory all the time, a copy of Pong that made Godot's names (`StringName`) in every frame froze in most runs, and
  Pong as it is in none. In ordinary play .NET cleans up rarely and we never saw it: a game would freeze once in a
  long while, and nobody could find out why. The numbers and the cause stand in `docs/engine-seams.md`,
  "Faults of Godot 4.8.0".
- Why it got through: C# makes such a name without saying so, for example in `GetNode("Score")`. It
  cannot be seen in the text, and a test of a few seconds passes.
- Change made: names are kept in `static readonly` fields, which are never cleaned up.
  `tools/godot_names.py` reads the built game and lists nearly every place that makes a name while the game
  runs; C8 with `--godot` fails on one.
- Control(s) affected: C8

### 2026-12-25 Godot's editor mode may crash on a C# project
- Project / ticket: `templates/godot-game`, none
- What happened: an open report about Godot 4.8.0 on Windows: the editor mode can crash when it finds a
  C# project. An import uses that mode, and so would every check. We never saw it, on Linux or on a Windows
  machine of GitHub's; `docs/engine-seams.md` has the numbers.
- Why it got through: it did not. It was read before the checks were built on it.
- Change made: `tools/godot_run.py` puts `Game.csproj` aside while Godot imports, and builds with `dotnet`.
  Opening the editor by hand on Windows can still meet it; the studio never does that.
- Control(s) affected: C8

## Brought along from Seedworks Studio

These happened there, on 2026-12-20 and 2026-12-24. The mends were copied with the code. Each entry says
what was learned and what holds it here; the story is in Seedworks Studio's own `PLAYBOOK.md`, under the
title in quotes. Lessons about Unity alone stayed there.

### A check that did not run is not a pass
- Learned: checks said PASS when dotnet or the engine was missing, when a list of tests was empty, and when a
  program ended early with exit code 0. A test even held the wrong behaviour in place.
- What holds it: the last line is PASS, INCOMPLETE or FAIL, and only PASS counts. C7, C8 and C9 go by what a run says of
  itself: how many tests passed, how many steps ran, and with `--godot` a results file with this run's own id.
  `tests/test_c_checks.py`, `tests/test_godot.py`.
- Story: "Checks that said PASS without having checked", and the entry above it about the review of that mend
- Control(s) affected: C7, C8, C9

### The tests can be swapped without touching the tests
- Learned: one file such as `Directory.Build.props` in a folder above the tests, or a build left over from
  before, made every check pass on a broken game. So did rules that end the program or print the
  expected result themselves.
- What holds it: `tools/checks.py` and `tools/experiment.py` build the tests from their own project file alone, in a new
  folder each time. C7 reads the rules for the known ways to bend the tests. The builder may not write
  build files in any folder (C5). `tests/test_c_checks.py`.
- Story: "a check that passed although no test had run"
- Control(s) affected: C5, C7, C8, C9, C27

### A guard must hold when the files it reads are broken
- Learned: the builder could write `[]` into `game.json`. The guard stumbled over it after it had said no, and
  its stumble counted as a yes.
- What holds it: `hooks/protect_tests.py` settles its answer first; whatever fails afterwards cannot take it back.
  The builder may not write `game.json` or `studio.json`. Names are read as Windows reads them. An error
  while a path is judged is a no for every agent. `tests/test_j_hook_failclosed.py` breaks every other tool and
  looks whether the file guard and the shell guard still hold.
- Story: "A malformed game.json switched the builder's guards off"
- Control(s) affected: C3, C5, C14, C16, C24

### A yes counts only for what was read
- Learned: a click on the dashboard approved whatever had changed in the seconds before it, and the second
  press of a double click approved a gate that nobody had seen.
- What holds it: every gate and request that waits comes with a fingerprint of what the page shows. The click brings it
  back, and is refused when something has changed since. A deciding button takes no click in its first
  second. `tests/test_m_dashboard.py`, `tests/test_m_page.py`, `tests/test_h_request_tool.py`.
- Story: "a yes that could count for something nobody had read"
- Control(s) affected: C19, C25

### A name used twice inherits what was approved for the first
- Learned: a second game under the short name of an older one took over its place in the list and its
  approved gates.
- What holds it: `tools/new_game.py` refuses a name that is taken. `project.created` begins a game's story anew,
  only that tool may write it, and it is written before the first file. `tests/test_a_new_game.py`, `tests/test_b_events.py`.
- Story: "a new game took another game's place, and its approvals"
- Control(s) affected: C19

### One place for the log, wherever a tool is started
- Learned: a check that was started in the game's own folder wrote to a log of its own. The dashboard never
  showed it, and the budget counted in the wrong file.
- What holds it: hooks and tools look for the studio's folder in the same way, and where there is none above them they take the
  studio they lie in. `tests/test_b_events.py`.
- Story: "a tool started elsewhere kept a log of its own"
- Control(s) affected: C14, C16

### Two commands at the same moment
- Learned: games vanished from the list, tickets overwrote each other, a yes and a no were both reported as
  done. A command that was cut off in the middle left files that looked like somebody else's change.
- What holds it: files are replaced in one step, new ones are made only while their name is free, and a command that
  changes a record holds its lock from the first read to the last write (`tools/records.py`). What was cut
  off is finished by the next run. `tests/test_a_tickets.py`, `tests/test_g_ticket_links.py`,
  `tests/test_h_request_tool.py`, `tests/test_k_experiment_tool.py`.
- Story: "two commands at the same moment could undo each other"
- Control(s) affected: C1, C14, C16, C25, C27

### A log that loses a line loses a decision
- Learned: on Windows two programs that write at the same moment overwrote each other's lines, and a line
  that was cut off took the next one with it.
- What holds it: `tools/factory_common.py` alone writes the log. It lets the system append in one step, and begins a new
  line when the last one has no end. `tests/test_b_events.py`, `tests/test_d_fallback_append.py`.
- Story: "Event log lost lines under concurrent writers on Windows", "two files that could lose what a person had decided or made"
- Control(s) affected: C16

### What is played must be what was asked for
- Learned: a variant that could not be loaded played the usual numbers under the variant's name. A build line
  that did not wait started the build from before. A person would have judged the wrong game.
- What holds it: when the numbers asked for cannot be used, the window is dark red and nothing plays.
  `python tools/godot_run.py play <game>` makes a fresh copy and builds it each time, and the line `tuning:` says what is
  being played before anybody judges. The boot test covers the refusals (C8 `--godot`).
- Story: "a variant that could not be loaded still showed its label; a path with a space split in two", "a build line that did not wait: the old build would have been played"
- Control(s) affected: C8, C19, C27

### Command lines in a text are code that nobody tests
- Learned: the lines in `/build` and the other commands were wrong for a folder with a blank in its name, and named a
  method that does not exist. No check runs them.
- What holds it: tests take every command out of the agents, commands, skills and documents and ask the tool whether
  it knows it. `tests/test_n_words_of_agents.py`, `tests/test_n_documents.py`.
- Story: the same two entries
- Control(s) affected: C19

### Nobody can ask for what they do not know is missing
- Learned: the studio built what it was asked for. Somebody who had never made a game could not see what a
  game still lacks.
- What holds it: the game map (`catalog/game-map.json`, `/map`): the parts a small game needs, the state of each, and
  one suggested next step. Only the person's own words mark a part (C28).
- Story: "a person new to games had no list of what a game needs"
- Control(s) affected: C3, C28
