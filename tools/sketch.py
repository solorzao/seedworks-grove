"""A first sketch of a game: something to play a quarter of an hour after the idea, before there is a plan.

Controls: C1 (its ticket says what is wanted), C12 (it is made in a copy of its own, and never lands), C16 (event log).
Principles: P4 (small steps), P5 (evidence: it is seen and measured before anybody plays it), P6 (the person decides with it in their hands).

A sketch is a small game that is whole from its beginning to its end and looks like the picture that the person has clicked. It only
shows what the game is to be: it has no tests, and the real game is built anew, piece by piece.

`of(game_dir)` is the sketch of a game, the newest ticket of this kind in stage `done` whose copy is there:
{"ticket": "T-0001", "copy": Path to the game in the copy, "done": when, as the log has it, or ""}, or None.
`making(game_dir)` is the one that is being made: {"ticket": "T-0001", "stage": "building", "since": when its ticket was written, or ""}, or None.

Python stdlib only.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402
import ticket as ticket_tool  # noqa: E402

BEGUN = ("building", "review", "qa")


def _tickets(game_dir):
    """[(id, front matter)] of a game's tickets, the newest first. One that cannot be read is passed over."""
    found = []
    for path in (Path(game_dir) / "tickets").glob("T-*.md"):
        if records.is_ticket_id(path.stem):
            try:
                found.append((path.stem, records.split_front_matter(records.read_text(path))[0]))
            except OSError:
                pass
    return sorted(found, key=lambda one: -int(one[0][2:]))


def _sketches(game_dir):
    return [(tid, meta.get("stage", "").strip().lower()) for tid, meta in _tickets(game_dir) if meta.get("kind") == ticket_tool.SKETCH_KIND]


def _when(game_dir, tid, kind, to=None):
    """When the last event of this kind about a ticket happened, as text, or ""."""
    return next((event.get("ts") or "" for event in reversed(ticket_tool._told(game_dir)) if event.get("ticket") == tid and event.get("type") == kind
                 and (to is None or (event.get("data") or {}).get("to") == to)), "")


def copy_of(game_dir, tid):
    """The game in the copy of a ticket, or None when there is no copy."""
    game = Path(game_dir).resolve()
    copy = game.parent / ".worktrees" / ("%s-%s" % (ticket_tool.slug_of(game), tid))
    for deep in range(len(game.parts)):  # the game lies in it as it does in its repository: games/pong, or at the top
        inside = copy.joinpath(*game.parts[len(game.parts) - deep:])
        if (inside / "game.json").is_file():
            return inside
    return None


def of(game_dir):
    for tid, stage in _sketches(game_dir):
        copy = copy_of(game_dir, tid) if stage == "done" else None
        if copy:
            return {"ticket": tid, "copy": copy, "done": _when(game_dir, tid, "ticket.moved", "done")}
    return None


def making(game_dir):
    return next(({"ticket": tid, "stage": stage, "since": _when(game_dir, tid, "ticket.created")}
                 for tid, stage in _sketches(game_dir) if stage in ("ready", *BEGUN)), None)
