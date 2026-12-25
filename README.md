# Seedworks Grove

A studio of Claude Code agents that builds small games for the desktop, with Godot and C#. You bring
the idea and you decide. The agents write the rules, the code and the tests, and programs that nobody
can talk round check their work. It is the sibling of Seedworks Studio, which does the same with Unity.

You do not have to know how to program. When a word is new to you, ask Claude.

## Where it stands

Everything that was planned is built. No person has made a game with it yet.

**Here:** a small Pong that runs in Godot 4.8.0 and is the start of every new game; the checks; the guards
that keep the agents to the rules; tickets, six agents and the four gates, at which you decide whether a
game goes on; requests, experiments and the map of what a game needs; the dashboard.

**Tried:** a frog that crosses a river on logs, from the idea to the second gate, with a wish, an experiment and a
bug on the way. Claude took the person's place in that, so nobody knows yet whether it is any fun, and it was
thrown away.

**Not here yet:** a finished program to give to somebody else: today you play a game from this folder. And no
person has played on Windows yet. The studio was built on Linux. After a change GitHub runs its tests and the
checks of Pong on Windows machines, and has one draw a picture of the game. The tab Actions of the repository says
how the last run went.

## What you need

Five programs:

| Program | What it is for | Where it is | See that it is there |
|---------|----------------|-------------|----------------------|
| Claude Code | the agents work in it | [claude.com](https://claude.com/claude-code) | `claude --version` says 2.1.358 or more |
| git | keeps every state of the studio and of your games | [git-scm.com](https://git-scm.com/downloads/win) | `git --version` says 2.38 or more |
| Python | runs the tools and the guards of the studio | [python.org](https://www.python.org/downloads/). When the installer offers "Add python.exe to PATH", tick it | `python --version` says 3.11 or more |
| the .NET 10 SDK | builds the code of a game | [microsoft.com](https://dotnet.microsoft.com/download/dotnet/10.0). Take the SDK, not the runtime | `dotnet --version` says a number that begins with 10 |
| Godot 4.8.0, the .NET build | runs a game | [this file](https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_mono_win64.zip). Unpack it to `C:\Godot` and keep the folder together | step 3 below says so |

It has to be exactly this Godot: with a newer one the checks say FAIL.

Such lines are typed in PowerShell. Press the Windows key, type `PowerShell`, press Enter. Copy a line into the
window that opens, and press Enter.

## Start on your own computer

**1. Once on a computer.** Put in your own name and e-mail address: git writes them into every state that it keeps,
and without them it keeps none. The third line says where Godot is. If yours is somewhere else, change it, and take
the file whose name ends in `_console.exe`.

```powershell
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
setx GODOT_BIN "C:\Godot\Godot_v4.8-stable_mono_win64\Godot_v4.8-stable_mono_win64_console.exe"
```

Then close the window and open a new one. Only a new one knows where Godot is.

**2. Get the studio.** The page of this repository on GitHub has a green button, Code, with an address behind it.
Type `git clone`, a blank and that address. Then go into the folder:

```powershell
cd seedworks-grove
```

**3. See that everything is in place:**

```powershell
python tools/checks.py templates/godot-game --godot
```

It prints nothing until it has finished. That can take some minutes, above all the first time, when .NET fetches what it
needs. The last line must say `RESULT: PASS`. INCOMPLETE means that a program is missing, FAIL that something is not as
it should be. The lines above it say what.

**4. Start Claude Code**, in this folder and only here, not in the folder of a game: the guards run nowhere else.

```powershell
claude
```

The first time it asks a few questions. When it wants to know whether you trust this folder, choose yes with the arrow
keys; with no it ends. Then look at the line at the bottom: `auto mode on` or `accept edits on` has to stand there. With
`manual mode on` Claude Code asks you before every file that an agent writes, and `/build` cannot run through by itself.
Shift and Tab together go on to the next mode.

The next time open PowerShell, type `cd seedworks-grove`, then `claude`.

**When every change is refused**, with the words: blocking because onFailure is "block", a guard cannot start: its file is
broken, or Python is missing. Claude cannot mend that, for the guards stop it too. Type this line into Claude Code yourself,
with the `!` in front. It puts the studio's own programs back to the state that was saved last. In the cloud begin a new
session instead.

```
! git checkout -- hooks tools
```

## Start in the cloud

At [claude.ai/code](https://claude.ai/code) Claude Code works on a computer that is not yours, and that is thrown away
afterwards.

**1. Once.** That computer begins empty. In the settings of the environment that you choose for the session, paste the
whole text of [`tools/cloud_setup.sh`](tools/cloud_setup.sh) as the setup script, and give it this variable. The
sessions that you start from then on have .NET and Godot.

```
GODOT_BIN=/opt/godot/Godot_v4.8-stable_mono_linux_x86_64/Godot_v4.8-stable_mono_linux.x86_64
```

**2. Start the session with this one repository and no other**, and do not add one later. The guards are small
programs in this repository. Claude Code runs them before an agent changes a file, and in the cloud only for a
session's one repository. With a second one they stay away without a word. The studio notices, builds nothing and
writes down no decision; when you add one later, it notices a few minutes late.

**3. Bring the work home.** What was not pushed, that is sent to GitHub, is lost with that computer. Say yes when
Claude asks whether to push it to `main`. The next session in the cloud goes on from there. So does your own computer,
once you have typed this in the studio's folder there:

```powershell
git switch -m main
git pull --autostash --no-rebase --no-edit
```

When git stops at one of the two, start Claude Code in that folder and tell it what git said. A ticket that is only half
built comes along. The other way round it is the same: the cloud sees what you did at home once it is pushed.

There is no screen in the cloud. Say "I want to play", and Claude gives you the lines that fetch the work to your own
computer and open the game there.

## How a game comes to be

You talk to Claude in plain words, or type one of the commands. **Bold** is where you decide. Nobody else may:
a guard stops an agent that tries.

| Step | What happens |
|------|--------------|
| `/new-game Frog Hop` | makes a folder in `games/` with a playable Pong in it, and a map of what a small game needs. Say behind the name what your game is, and Claude writes that down too |
| Your idea | you say it in your own words. Claude suggests which parts of the map your game needs, for your yes, asks you a few questions, all in one message if you like, and puts in what you said, word for word. It lies in three files in `games/<name>/docs/`: `concept.md` says what the game is, `design.md` how it plays, `kill-criteria.md` what would make you stop. The designer asks questions and writes none of it for you |
| `/gate concept` | shows you a short brief of what the game is to be. **You say: approve, reject (not done yet) or kill (the game stops, and nothing is deleted)** |
| The plan | Claude offers it once you have approved the concept. The tech lead turns the design into numbered rules, and those into tickets: small pieces of work. **You read them and say yes, or what to change** |
| `/build games/<name>` | takes every ticket that is ready from beginning to end, or one, with `T-0001` behind it. QA, the agent for the tests, writes tests that fail, the builder makes them pass, a reviewer reads the change, QA looks again, every check runs, and only then the game changes. You are not asked in between |
| `/playtest games/<name>` | **you play** and say what felt good, bad or confusing |
| `/gate slice` | the first piece that can be played from start to end. **You decide** as before |
| `/request the ball looks like a sticker` | asks a few plain questions, says what could be done and what it costs. **You say yes or no** |
| `/experiment rallies end too fast` | suggests a few sets of numbers to try. **You say yes to that.** A program plays the game with each of them, and you play the few that are left. **You pick one, or none** |
| `/map` | shows what is there, what is missing and one good next step. **You say what is done** |
| `/bug <folder>` | plays a bug of yours again and turns it into a test before anybody mends it. The folder is the one that was named when you closed the game. Type it on the computer where you pressed F9: the report lies only there |
| `/gate milestone`, `/gate release` | **you decide** twice more |

## Play

```powershell
python tools/godot_run.py play games/my-game
```

Put the name of your game in the place of `my-game`. It builds the newest state and opens the window. In the small Pong
W and S or the arrow keys move the left paddle. F3 shows and hides the small line at the top left, which is for us.
F4 is slow motion, F9 reports a bug: write one line, press Enter, and the game keeps what it takes to play the bug
again. When you close the game, the line `New bug report:` names the folder.

## Look at the state

Claude Code fills its window. Type these in a second one, in the same folder:

```powershell
python tools/demo_studio.py --out C:/temp/demo-studio               # a pretend studio, to look around first
python tools/game_map.py show --project-dir games/my-game           # what the game has and what it lacks
python tools/checks.py games/my-game --godot                        # is the game sound? (C7, C8, C9, C25, C27, C28)
```

The dashboard is a page that shows what waits for you, one thing at a time, and beside it how your games stand. You can
say yes or no there too:

```powershell
python dashboard/server.py
```

It prints the address of the page and goes on running, so this window takes no more lines until you press Ctrl and C. When
git has fetched a newer studio, do that and start it again. The page reminds you. In the cloud ask Claude instead: "where
does the game stand?"

## Where things are

| What | Where |
|------|-------|
| What each rule of the studio is, such as C7, what holds it and what it cannot do | `CONTROLS.md` |
| The seven principles behind them | `PRINCIPLES.md` |
| What each agent does | `.claude/agents/` |
| What went wrong once and what holds it now | `PLAYBOOK.md` |
| Every file, the event log, the life of a ticket | `docs/layout.md` |
| What differs from Seedworks Studio, and the faults of Godot we stay clear of | `docs/engine-seams.md` |
| The parts that a small game needs | `catalog/game-map.json`, and your answers in `<game>/game-map.json` |

No check knows whether a game is fun. You do.
