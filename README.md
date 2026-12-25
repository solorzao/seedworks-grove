# Seedworks Grove

A studio of Claude Code agents that builds small games for the desktop, with Godot and C#. You bring
the idea and you decide. The agents write the rules, the code and the tests, and programs that nobody
can talk round check their work. It is the sibling of Seedworks Studio, which does the same with Unity.

You do not have to know how to program. When a word is new to you, ask Claude.

## Where it stands

The studio is not finished.

**Here:** a small Pong that runs in Godot 4.8.0 and is the start of every new game; the checks; the guards
that keep the agents to the rules; tickets, six agents and the four gates; requests, experiments and
the map of what a game needs; the dashboard.

**Not here yet:** a game that was built with it from the idea to the end. A finished program to give to
somebody else: today you play a game from this folder. The last look of the dashboard: three drafts of
the page wait for your choice. And nobody has played on Windows yet. The studio was built on Linux. After a
change GitHub runs its tests and the checks of Pong on a Windows machine, without a window. At the first run
Pong passed them all, and 339 of 340 tests passed. The tab Actions of the repository says how the last run went.

## What you need

- [Claude Code](https://claude.com/claude-code)
- git 2.38 or newer
- Python 3.11 or newer, as `python`
- the .NET 10 SDK
- Godot 4.8.0, the **.NET** build. Unpack it anywhere and keep the folder together

## Start on your own computer

In PowerShell:

```powershell
git clone <address of this repository>
cd seedworks-grove
$env:GODOT_BIN = "C:\Godot\Godot_v4.8-stable_mono_win64\Godot_v4.8-stable_mono_win64_console.exe"
setx GODOT_BIN $env:GODOT_BIN
claude
```

`GODOT_BIN` is the path of Godot on your computer. Take the file whose name ends in `_console.exe`.
Next time the second and the last line are enough. Always start `claude` in this folder: the guards only
run there. Claude Code asks once whether you trust the folder. Say yes, or the studio's settings do not count.

To see that everything is in place:

```powershell
python tools/checks.py templates/godot-game --godot
```

The last line must say `RESULT: PASS`. INCOMPLETE means that something is missing, and the lines above it say what.

## Start in the cloud

Start a session with **this one repository and no other**, and do not add one later. If a second one is
listed, take it out first.

Why: the guards are small programs in this repository. Claude Code runs them before an agent changes a
file, and in the cloud it does so only for a session's one repository. With a second one they stay away
without a word, and nothing would keep an agent from changing its own tests. When a session begins like
that, the studio notices, builds nothing and writes down no decision. When you add one later, it notices a few
minutes late.

The machine in the cloud needs .NET 10, Godot and `GODOT_BIN` as well; the setup script of the environment that
you choose has to install them. It has no screen: the agents build and test there, and you play on your own
computer. Say "I want to play", and Claude gives you the lines to type there.

## How a game comes to be

You talk to Claude in plain words, or type one of the commands. **Bold** is where you decide. Nobody else may:
a guard stops an agent that tries.

| Step | What happens |
|------|--------------|
| `/new-game` | makes `games/<name>` with a playable Pong in it, and a map of what a small game needs |
| Your idea | you say what the game is, in your own words (`docs/concept.md`). Write it yourself, or type `/map`: Claude asks you and puts in what you said, word for word. The designer asks questions and writes none of it for you |
| `/gate concept` | asks which parts of the map your game needs, then shows you a short brief. **You say: approve, reject or stop** |
| Plan | the tech lead turns the design into numbered rules and small tickets |
| `/build` | takes a ticket from beginning to end: QA writes tests that fail, the builder makes them pass, a reviewer reads the change, QA looks again, every check runs, and only then the game changes. You are not asked in between |
| `/playtest` | **you play** and say what felt good, bad or confusing |
| `/gate slice` | the first piece that can be played from start to end. **You decide** |
| `/request the ball looks like a sticker` | asks a few plain questions, says what could be done and what it costs. **You say yes or no** |
| `/experiment rallies end too fast` | plays a few sets of numbers against each other. You play up to three. **You pick one, or none** |
| `/map` | shows what is there, what is missing and one good next step. **You say what is done** |
| `/bug` | plays a bug of yours again and turns it into a test before anybody mends it. Type it on the computer where you pressed F9: the report lies there |
| `/gate milestone`, `/gate release` | **You decide** once more |

## Play

```powershell
python tools/godot_run.py play games/<name>
```

It builds the newest state and opens the window. For the small Pong write `templates/godot-game` in place of `games/<name>`.
W and S or the arrow keys move the left paddle. F3 shows a line with the inner workings, F4 is slow motion,
F9 reports a bug: write one line, press Enter, and the game keeps what it takes to play the bug again.

## Look at the state

```powershell
python dashboard/server.py                                          # prints the address of the dashboard
python tools/demo_studio.py --out C:\temp\demo-studio               # a pretend studio, to look around first
python tools/game_map.py show --project-dir games/<name>            # what the game has and what it lacks
python tools/checks.py games/<name> --godot                         # is the game sound? (C7, C8, C9, C25, C27, C28)
```

The dashboard shows your games, what waits for you, and one next step. You can say yes or no there too. In the
cloud ask Claude instead: "where does the game stand?"

## Where things are

| What | Where |
|------|-------|
| What each rule of the studio is, what holds it and what it cannot do | `CONTROLS.md` |
| The seven principles behind them | `PRINCIPLES.md` |
| What went wrong once and what holds it now | `PLAYBOOK.md` |
| Every file, the event log, the life of a ticket | `docs/layout.md` |
| What differs from Seedworks Studio, and the faults of Godot we stay clear of | `docs/engine-seams.md` |
| The parts that a small game needs | `catalog/game-map.json`, and your answers in `<game>/game-map.json` |

No check knows whether a game is fun. You do.
