---
description: Open the game in a window for a human playtest, as it is or with one variant of an experiment (C19; P6)
argument-hint: <game-dir> | <game-dir> experiment <E-0001> <variant>
---
Launch a playtest. Arguments: $ARGUMENTS.

Two forms: `<game-dir>`, and `<game-dir> experiment E-0001 a`, which plays one shortlisted variant of an experiment (step 3). In a session in the cloud there is no screen: go to "In the cloud" below. In a run (`/run-studio`) the page opens the window and asks how it was, and nothing of step 5 is left. The click writes their words into the Evidence and ends the ticket (`decides`). Only to a question without that, `done` takes `--answer <Q-id>` there.

1. Run the fast checks first: `python tools/checks.py <game-dir>`. Report failures and skips (`RESULT: INCOMPLETE` is not a pass); do not playtest a red build unless the human insists.

What the human sees on screen says which values are being played. Tell them, in these words, before they play:
- A small yellow tag in the top-right corner reads `variant E-0001/a`. It stays when F3 hides the debug line.
- No tag: the game is playing its usual values.
- The whole window dark red with large text: the game is not playing at all. Close it and say so.

2. Play: `python tools/godot_run.py play "<game-dir>"`. It builds a fresh copy of the game, opens the window, and ends when the human closes the window. So start it in the background, with the longest time limit there is (`run_in_background`, `timeout: 7200000`), and read what it prints while the window is open. Claude Code keeps to that limit only in a session that runs without anybody: with the human beside it the window stays until they close it. A line starting `PROBLEM:` before the window is there means that nothing was started: show it to the human and stop. Before anything is judged, read the line starting `tuning:`. For a plain playtest it carries no variant label: `tuning:  (defaults)`, or `tuning:  {...}` with the game's own values. `tuning: this game's tuning file cannot be used (not playing): ...` means the game's own values file is broken (the window is dark red): stop, and run `python tools/checks.py <game-dir>`, whose C27 line names the file.
3. experiment: play one variant without changing any of the game's files. Run `python tools/experiment.py play-file --project-dir "<game-dir>" E-0001 a`. It prints the absolute path of a file holding that variant's values (under the game's `.studio/play/`, outside version control), and behind `Play it:` the line that plays them. A line starting `BLOCKED` or `STOP` means the variant cannot be played yet (the experiment has not run, or the variant is not on its shortlist): say what the line says and stop; never write that file yourself. Then play as in step 2, in the background and with the same time limit, with that line: `python tools/godot_run.py play "<game-dir>" --tuning "<that path>" --variant E-0001/a`.
   - Before the human judges anything, read the line starting `tuning:`. `tuning: E-0001/a {...}` with the variant's values means the variant is on screen. `tuning: NOT E-0001/a (not playing): <reason>` means it is not: the game has stopped itself. Have the human close it, do what the reason asks for, and start again. A `tuning:` line with no label means the variant never reached the game: have it closed and start again. Do not ask the human to judge either run.
   - Tell the human the three things to look for (the list above, with this variant's label). The dark red window starts `THIS IS NOT THE VARIANT` when a variant was asked for, or `This game's tuning file cannot be used` for the game's own values file; either way they close it and tell you what the text says.
   - One window at a time: the human closes this one before another variant is started.
4. Tell the human the controls: F3 debug overlay, F4 slow-mo, F9 bug report (writes `bugs/<timestamp>/`); on a Mac, and on some other laptops, with fn held. Ask them to play for the length the gate brief says and report what felt good, bad or confusing. Record it: `python tools/studio_events.py emit --type note --actor human --project <slug> --summary "playtest notes: <short>"`. For an experiment playtest, start the summary with the label: `"playtest notes E-0001/a: <short>"`.
5. If they played for a ticket of kind `playtest`, write their words, unedited, into its Evidence section. When they say that each of its Acceptance criteria is met, `python tools/ticket.py move --project-dir <game-dir> T-#### done`; otherwise it stays where it is, and what they want changed is a new `/request`.
6. When the window closes, `play` names each new bundle of F9: suggest `/bug <bundle path>`. When something else has closed it, `play` names none: look in `<game-dir>/bugs/` for folders newer than the start (their names are the time, in UTC). A line starting `PROBLEM:` then says what went wrong inside the game meanwhile. Take it up, also when the human noticed nothing.
7. Commit what steps 4 and 5 have recorded: `git add log/events.jsonl`, with `<game-dir>/tickets/T-####.md` behind it when step 5 wrote there, then `git commit -m "<slug>: notes from playing"`.

## In the cloud
`CLAUDE_CODE_REMOTE` is `true` there. The human plays on their own computer, from the same state of the studio. Do step 1, commit everything, and when the human says yes to it: `python tools/carry.py push`. Give them the lines with the folder filled in, for PowerShell, in the studio's folder:
```powershell
python tools/carry.py fetch
python tools/godot_run.py play "games/<slug>"
```
When the first line stops, most often because both computers have changed the same thing, they delete nothing and do not start the game: they start Claude Code in that folder and tell it what the line said. When it says `can't open file`, the studio there is older than the one here: README.md has the line that gets what is new in it ("A place of your own"). For a variant, two lines take the place of the last one. The first writes the variant's file on their computer:
```powershell
python tools/experiment.py play-file --project-dir "games/<slug>" E-0001 a
python tools/godot_run.py play "games/<slug>" --tuning "games/<slug>/.studio/play/E-0001-a.json" --variant E-0001/a
```
That computer needs the studio, Python, the .NET SDK and Godot: README.md gets them there ("Get it running"), with the address of their own repository in the place of the one that it names: `git remote -v` shows it here. Or, without any of these lines: they start Claude Code in that folder and type `/playtest games/<slug>`. Tell them the three things to look for and the line starting `tuning:`, which they will see in their own window of PowerShell, and ask them to tell you what it says. What they tell you afterwards is recorded and committed here, as in steps 4, 5 and 7. A bundle of F9 lies on their computer and git leaves it out, so `/bug <bundle path>` is typed there too.
