---
description: Replay a bug bundle and route it to QA for a failing regression test (C21; P7, P2)
argument-hint: <path to bugs/<bundle-id>>
---
Handle bug bundle: $ARGUMENTS.

F9 in the game writes a bundle, and `python tools/godot_run.py play` names the new ones when the window closes. They lie in the game's own folder under `bugs/`, on the computer where the game was played, and git leaves them out (`log.txt` can name folders of that computer). So a session in the cloud does not have them: there, ask the human to start Claude Code in the studio's folder on their own computer and to type this command.

1. Check the bundle has `tape.json`, `meta.json`, `state.json`, `log.txt`. Read `meta.json` and the player's note, and look at `screenshot.png` if there is one.
2. Emit: `python tools/studio_events.py emit --type bug.reported --actor human --project <slug> --summary "<bundle-id>: <note>" --data '{"bundle":"<bundle-id>"}'`. The line is written for the Bash tool; in Windows PowerShell 5.1 put a backslash in front of each inner quote: `--data '{\"bundle\":\"<bundle-id>\"}'`. Quote the note for the shell you are in, so that every sign in it arrives unchanged.
3. From the game dir run `dotnet run --project SimTests -- --replay=bugs/<bundle-id>/tape.json` and capture `STATE_HASH` and `TICKS`. Compare them with `stateHash` and `tick` in `meta.json`. The same: the replay ends exactly where the person was when they pressed F9. Not the same: the game's rules have changed since (`gitCommit` in `meta.json` says which state of the game was played), or the replay itself is broken. Report whether it reproduces. A tape holds what the rules of the game did. A fault in the picture or the keys shows only in the note, in `screenshot.png` and in `log.txt`, also when the replay is the same.
4. Make the ticket: `python tools/ticket.py new --project-dir <game> --title "Fix <bundle-id>: <what is wrong>"`. Below its title write the human's note, word for word. In Acceptance criteria write what has to be true once it is fixed, and that a test which replays the bundle's tape holds it (for a fault in the picture or the keys, a boot test); in Out of scope what stays as it is. Move it to ready, and commit it with `log/events.jsonl`: a ticket's copy is made from what is committed.
5. `/build <game> T-####`, with the path of the bundle. There the `qa` agent first takes the tape over into the ticket's copy and writes a test that fails because of the bug, and confirms that it fails for the right reason; only then does the builder begin (C21). The failing test stays in the copy until the fix is there, so the game itself is never red.
6. If it does not reproduce, say so, keep the bundle, and ask the human for more detail. Do not fix anything yet.
