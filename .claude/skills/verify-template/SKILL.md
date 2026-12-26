---
description: Prove templates/godot-game, which every new game begins as, with the Godot that is installed (C7, C8, C9, C18; P3, P5)
---
Verify the Godot template. `docs/engine-seams.md` says on which system `templates/godot-game` was last proved with the Godot in `studio.json` (`godot_version`), and with what result. Say that plainly to the human at the start, and that no check can tell how a game looks or plays.

Needs Godot and `dotnet`: `python tools/setup_computer.py` says whether they are there, and where Godot is. If either is missing, say which and stop.

Everything runs in a throwaway copy of the whole studio, so that the list of games, the log and the games stay as they are. `<temp>` is a new, empty folder outside the studio. What is proved is the last commit: if `git status --short` names files under `templates/`, `tools/` or `tests/`, commit them first, or say that they are not part of the proof.

1. `git clone -q . "<temp>/studio"`. Run the lines of steps 2 to 4 in `<temp>/studio`, and before them `python tools/setup_computer.py --godot "<where Godot is>"`: the copy does not know it yet. Leave this line out when the variable `GODOT_BIN` names it: the copy goes by that too.
2. A throwaway game: `python tools/new_game.py verify-tmp --title "Verify"`. No line may begin with `STILL TO DO`: that would mean that Godot could not write the game's title.
3. The checks: `python tools/checks.py games/verify-tmp --godot`, with ten minutes of time (`timeout: 600000`). The last line must be `RESULT: PASS`, and the C8 detail must show a non-zero number of boot tests (for example `godot 4.8.0: 15/15 boot tests`). `RESULT: INCOMPLETE` means a check was skipped; that is not a pass.
4. The tests: `python tests/side_by_side.py`. It can take more than the half hour after which Claude Code ends a command in the background: run it there with the longest time limit there is (`run_in_background`, `timeout: 7200000`). Its line with the numbers must end in `, 0 programs of tests failed`. Below it stands what was left out and why. Pass that on: a test that was left out is not a pass.
5. If anything fails, fix it in the studio's own `templates/godot-game` (not in the throwaway copy), commit, and begin again at step 1. What only Godot may write (C24) is never written by hand. For the title, the `.uid` and the `.import` files: `python tools/godot_run.py setup templates/godot-game`. A faulty scene, resource or other setting it leaves as it is, and says that there is nothing to do. That is mended with a script, as the template's `Assets/Editor/README.md` shows it: `python tools/godot_run.py edit templates/godot-game Assets/Editor/<name>.gd`. Then delete the script and run `python tools/godot_run.py sync templates/godot-game`, which takes its `.uid` away: every new game would get both. Write a PLAYBOOK.md entry (format at the top of that file) for every fault found and fixed, with the control that would have caught it earlier (P7).
6. Write into `docs/engine-seams.md` what was seen: the date, the system, the version of Godot, and the numbers of the tests.
7. Emit `python tools/studio_events.py emit --type check.run --actor system --project studio --control C8 --status pass --summary "template verified against Godot <version>"`, in the studio itself, only if every step above passed. Otherwise report what is still failing; never claim a pass you did not see.
8. Delete `<temp>`, and commit what steps 5 and 6 changed.

To move the studio to another version of Godot, first change it in every place that `docs/engine-seams.md` names ("Faults of Godot 4.8.0 and how we stay clear of them"); until then the checks refuse the new one. Then prove the template as above.
