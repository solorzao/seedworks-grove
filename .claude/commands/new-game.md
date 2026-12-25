---
description: Scaffold a new game repo from the Unity template (C1, C16; P1)
argument-hint: <slug> "<title>" <dest-dir>
---
Create a new game. Arguments: $ARGUMENTS (slug, title, destination directory). Ask for any that are missing.

1. Run `python tools/new_game.py <slug> --title "<title>" --dest <dest>`. Report warnings (for example an empty template, or that the event log already tells of a game with this short name: then what was approved for that older game does not count any more). If it says that the studio already has a game with that short name, nothing was made: tell the human which folder that game is in and ask for another short name. The same goes for builders' copies of an older game's tickets that it names. Never take a game out of `studio.json` yourself, and never delete or move such a folder unless the human says so.
2. In the new game dir run `git init`, `git add -A`, `git commit -m "Initial scaffold"` so worktrees (C12) can be created.
3. Run `python tools/checks.py <dest>/<slug>` and report the table and the RESULT line. `RESULT: INCOMPLETE` means a check was skipped (for example dotnet missing); report it as not verified, never as a pass. If the Unity-layer template has not been verified yet (see studio.json / PLAYBOOK.md), remind the human to run `/verify-template`.
4. Tell the human what they have. The game has a map, `game-map.json`: the studio's list of the parts a small game needs, every one still undecided. `/map` shows it and suggests where to start. If step 1 printed a warning that no game map was written, say that instead. The first parts are answered in writing, by the human, in their own words: `docs/concept.md`, `docs/kill-criteria.md`, and the design pillars and core loop in `docs/design.md`. Offer the `designer` agent to critique, not to write.
5. Do not start tickets. The concept gate (`/gate concept`) comes first; it begins by asking which parts of the map this game needs, one stage at a time. "Decide later" is a normal answer, and the human may stop at any point.
