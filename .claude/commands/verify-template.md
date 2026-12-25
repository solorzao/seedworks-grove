---
description: First-session check of templates/unity-game against a real Unity install (C7, C8, C18; P3, P5)
---
Verify the Unity template. The Unity layer in `templates/unity-game` last passed against the editor version in `studio.json` (`unity_editor_version`): it compiled, and its EditMode tests and headless PlayMode boot test passed. Nobody has played it in a window. Say that plainly to the human at the start; on a different Unity version expect compile errors.

Needs `UNITY_BIN` (Unity.exe) and `dotnet`. If either is missing, say which and stop.

1. Scaffold a throwaway game in a temp dir: `python tools/new_game.py verify-tmp --title "Verify" --dest $env:TEMP\verify-template`. (This adds a `verify-tmp` entry to studio.json; remove that entry at the end.)
2. Run the fast tier: `python tools/checks.py $env:TEMP\verify-template\verify-tmp`. Fix failures in `templates/unity-game` (not in the temp copy) and re-scaffold until C7, C8, C9 pass.
3. Open once in batchmode so Unity generates `ProjectSettings/`, `Packages/` and `.meta` files: `& $env:UNITY_BIN -batchmode -nographics -projectPath <temp game> -quit -logFile unity-open.log`. Read the log. Fix compile errors in `templates/unity-game` and repeat from step 1 until it opens cleanly.
4. Create the boot scene: `& $env:UNITY_BIN -batchmode -nographics -projectPath <temp game> -executeMethod Game.Editor.StudioSetup.CreateBootScene -quit -logFile -`. Fix errors the same way. If `Packages/manifest.json` lacks `com.unity.test-framework`, run `-executeMethod Game.Editor.StudioSetup.EnsurePackages` first so Unity adds it.
5. Run the Unity tier: `python tools/checks.py <temp game> --unity`. Fix until the last line is `RESULT: PASS` and the C8 detail shows a non-zero test count for both platforms (for example `unity EditMode 2/2; PlayMode 1/1`). `RESULT: INCOMPLETE` means a check was skipped; that is not a pass.
6. Copy back into `templates/unity-game`: `ProjectSettings/`, `Packages/manifest.json` (and `packages-lock.json`), `Assets/**/*.meta` (every file and folder under `Assets/` needs one; `tests/test_c_checks.py` checks this), `Assets/Scenes/Boot.unity` and its meta. Use file copy, not the Edit tool (C24 blocks hand edits; Unity generated these). Do not copy `Library/`, `Temp/`, `Logs/`, `UserSettings/`.
7. Read `ProjectSettings/ProjectVersion.txt` and record the editor version in `studio.json` as `"unity_editor_version"` (pins the engine, C18 stays off but the evidence is there).
8. Write a PLAYBOOK.md entry (format at the top of that file) listing every compile error found and fixed, and which control would have caught it earlier (P7).
9. Emit `python tools/studio_events.py emit --type check.run --actor system --project studio --control C8 --status pass --summary "template verified against Unity <version>"` only if every step above passed. Otherwise report what is still failing; never claim a pass you did not see.
10. Remove the `verify-tmp` entry from studio.json and delete the temp dir.
