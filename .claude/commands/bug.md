---
description: Replay a bug bundle and route it to QA for a failing regression test (C21; P7, P2)
argument-hint: <path to bugs/<bundle-id>>
---
Handle bug bundle: $ARGUMENTS.

1. Check the bundle has `tape.json`, `meta.json`, `state.json`, `log.txt`. Read `meta.json` and the player's note.
2. Emit: `python tools/studio_events.py emit --type bug.reported --actor human --project <slug> --summary "<bundle-id>: <note>" --data '{"bundle":"<bundle-id>"}'`.
3. From the game dir run `dotnet run --project SimTests -- --replay=<bundle>/tape.json` and capture `STATE_HASH` and `TICKS`. Compare with `state.json` if it holds a hash. Report whether it reproduces.
4. Hand to the `qa` subagent: it must write a failing replay test under `tests/` and confirm it fails for the right reason before any fix (C21). Only then create a builder ticket with `python tools/ticket.py new --project-dir <game> --title "Fix <bundle-id>"`, with the failing test named in Acceptance criteria.
5. If it does not reproduce, say so, keep the bundle, and ask the human for more detail. Do not fix anything yet.
