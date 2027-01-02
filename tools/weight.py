"""What a game may take of a computer, whether it has become heavier or too heavy, and the ticket that makes it lighter.

Controls: C11 (performance budget), C19 (what it shall run on is the person's to say). Principles: P3 (a number, not an impression), P6.

  python tools/weight.py show <game>                                 what it may take, and what of it is beyond that
  python tools/weight.py mend <game>                                 write the ticket for what is too heavy, with all that is known
  python tools/weight.py runs-on <game> laptop [--answer Q-0a1b2c]   the person's word: laptop, computer or gaming

catalog/pulse.json says what a game may take and why it is that much. The record of its measurings is .studio/pulse.jsonl in its folder
(tools/pulse.py writes it, docs/plans/2027-01-01-how-a-game-runs.md names what is in a line).

    heavier(record)           [{"what", "before", "now", "piece", "at", "where", "tick"}]   since the measuring before
    too_heavy(record, kind)   the same, and "may": what a game for this kind of computer may take

Nobody is called because of noise. So a number counts as its nature allows:
  STEADY    the same on every computer: one measuring is enough. Two are only held against each other when the studio played both, for it plays
            the same each time, and a person goes where they like.
  ITS_OWN   the same on one computer: twice in a row there.
  TIMES     twice in a row on one computer, with a real graphics card, while that computer did nothing else.
  GROWTH    what it needs more of with every minute one plays (tools/growth.py). Once is enough when the studio has played the same recording over and over.
            A person may build a town meanwhile: so there it has to be seen twice in a row, and things count for nothing.

Python stdlib only.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import game_schema  # noqa: E402
import growth  # noqa: E402
import records  # noqa: E402

LIMITS = Path(__file__).resolve().parent.parent / "catalog" / "pulse.json"
RECORD = ".studio/pulse.jsonl"
KINDS, USUAL = game_schema.COMPUTERS, "computer"
STEADY, ITS_OWN, TIMES = ("draws", "triangles", "disk"), ("memory", "graphics", "garbage"), ("cpu_ms", "gpu_ms", "rules_ms", "fps")
GROWTH = ("grows", "piles")  # MB of memory, and nodes
HEAVIER = 1.5  # by half, and by as much as "matters" in catalog/pulse.json says
AGAIN = 1.25  # so much more than after the last mending, before the same number becomes a ticket once more
TWICE = 2
ENOUGH = 0.9  # a screen with 60 pictures a second shows 59.9, and a game that goes along with it is not too slow
SAYS = {"draws": "%s things drawn one by one in a picture", "triangles": "%s triangles in a picture", "disk": "%s MB on the disk", "memory": "%s MB of memory",
        "graphics": "%s MB of the graphics card's memory", "garbage": "%s KB thrown away each second", "cpu_ms": "%s ms of the processor for a picture",
        "gpu_ms": "%s ms of the graphics card for a picture", "rules_ms": "%s ms for the rules", "fps": "%s pictures a second",
        "grows": "%s MB more memory with every minute one plays", "piles": "%s nodes more with every minute one plays"}


class Refused(Exception):
    """Nothing was changed; str() says why, in a sentence."""


class NotThePerson(Refused):
    """The same, because nobody can say that it is the person who asks (C19)."""


def limits():
    return json.loads(LIMITS.read_text(encoding="utf-8"))


def kind_of(game_dir):
    """What the game shall run well on, as the person has said it, else an ordinary computer."""
    game = records.read_json(Path(game_dir) / "game.json")[0]
    kind = game.get("for") if isinstance(game, dict) else None
    return kind if kind in KINDS else USUAL


def record(game_dir):
    """The measurings of a game, the oldest first. A line that cannot be read is none."""
    try:
        lines = (Path(game_dir) / RECORD).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            one = json.loads(line)
        except (ValueError, RecursionError):
            continue
        out += [one] if isinstance(one, dict) else []
    return out


# ---------------------------------------------------------------- what the numbers say

def _value(line, what):
    """The number of a measuring, or None when it says nothing about the game."""
    if what in TIMES and (line.get("busy") or not line.get("real_card")):
        return None
    value = line.get(what)
    if what in GROWTH:
        its = line.get("grows") if isinstance(line.get("grows"), dict) and line["grows"].get("minutes") else {}
        value = its.get("memory") if what == "grows" else growth.piled(its) if line.get("by") == "studio" else None
    if what == "disk" and isinstance(value, dict):  # the finished program is what the person gives away; without one the game's folder
        value = value.get("program", value.get("game"))
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def matter(what, line):
    """How much more of it has to be there before that matters. Programs for two systems differ by more than a game's own files ever should."""
    return limits()["matters"]["files" if what == "disk" and "program" not in (line.get("disk") or {}) else what]


def _same_disk(one, other):
    """A finished program is never held against a folder."""
    return ("program" in (one.get("disk") or {})) == ("program" in (other.get("disk") or {}))


def _in_a_row(lines, what):
    """The measurings that can be held against the newest one: all for what is the same everywhere, else those of its computer."""
    some = [line for line in lines if _value(line, what) is not None]
    return some if what in STEADY else [line for line in some if all(line.get(k) == some[-1].get(k) for k in ("computer", "card"))]


def grows(line, kind):
    """Does this measuring show that the game needs more with every minute than it may? None when it says nothing of that."""
    may, its = limits()["for"][kind]["takes"], [(what, _value(line, what)) for what in GROWTH]
    return any(now is not None and now > may[what] for what, now in its) if its[0][1] is not None else None


def _growing(lines, what, may):
    """[the measuring that shows that it needs more with every minute than it may], or []. The studio plays the very same round over and over: so its newest look is enough. A
    person may have built a town meanwhile: so it has to be their last two plays on one computer, and of a game that the studio has looked at no newer piece of."""
    known = [line for line in lines if _value(line, what) is not None]
    looked, plays, looks = next((line for line in reversed(known) if line.get("by") == "studio"), None), [], set()
    for line in reversed(known):
        if line.get("by") == "studio":
            looks.add(line.get("piece"))
        elif looks - {line.get("piece")}:
            break
        elif not plays or all(line.get(k) == plays[0].get(k) for k in ("computer", "card")):
            plays.append(line)
    its = looked if looked and _value(looked, what) > may else plays[0] if len(plays) >= TWICE and all(_value(line, what) > may for line in plays[:TWICE]) else None
    if not its:
        return []
    before = next((line for line in reversed(known[:known.index(its)]) if line.get("by") == its["by"] and _value(line, what) <= may), {})
    return [dict(_found(what, {"at": its.get("at")}, _value(before, what) if before else None, _value(its, what)), may=may, by=its["by"], grows=its["grows"], since=before.get("piece") or "")]


def _found(what, line, before, now):
    worst = line.get("worst") if isinstance(line.get("worst"), dict) else {}
    return {"what": what, "before": before, "now": now, "piece": line.get("piece") or "", "at": line.get("at") or "",
            "where": worst.get("where") or "", "tick": worst.get("tick")}


def heavier(lines):
    """What has grown by half or more, and by enough to matter, since the measuring before."""
    known, out, mine = limits()["matters"], [], [line for line in lines if line.get("by") == "studio"]
    for what in (*STEADY, *ITS_OWN, *TIMES):
        row, need = _in_a_row(mine, what), 1 if what in STEADY else TWICE
        if what not in known or len(row) <= need or row[-1] is not mine[-1] or what == "disk" and not _same_disk(row[-2], row[-1]):
            continue
        before, since = _value(row[-need - 1], what), [_value(line, what) for line in row[-need:]]
        if all(now >= HEAVIER * before and now - before >= matter(what, row[-1]) for now in since):
            out.append(_found(what, row[-need], before, since[-1]))
    return out


def too_heavy(lines, kind=USUAL):
    """What is beyond what a game for this kind of computer may take. A person who stood in a quiet corner makes no game lighter: what is the
    same everywhere counts from the studio's newest measuring on, and the most of it."""
    may, out = limits()["for"][kind]["takes"], []
    for what in (*STEADY, *ITS_OWN, *TIMES):
        row = _in_a_row(lines, what)
        beyond = [line for line in row if (_value(line, what) < ENOUGH * may[what] if what == "fps" else _value(line, what) > may[what])]
        if what in STEADY:
            last = max((n for n, line in enumerate(row) if line.get("by") == "studio"), default=max(len(row) - 1, 0))
            most = max((line for line in row[last:] if line in beyond), key=lambda line: _value(line, what), default=None)
        else:
            most = row[-1] if len(row) >= TWICE and all(line in beyond for line in row[-TWICE:]) else None
        if most is None:
            continue
        at = row.index(most)
        while at and row[at - 1] in beyond:  # the piece that brought it, and not the one that was measured last
            at -= 1
        out.append(dict(_found(what, most, _value(row[at - 1], what) if at else None, _value(most, what)), piece=row[at].get("piece") or "", may=may[what]))
    return out + [one for what in GROWTH for one in _growing(lines, what, may[what])]


def number(value):
    return format(round(value), ",") if value >= 10 else "%g" % round(value, 1)


def _where(one):
    return "".join([' at "%s"' % records.one_line(str(one["where"])) if one["where"] else "", ", tick %s" % one["tick"] if one["tick"] is not None else "",
                    ", since %s" % one["piece"] if one["piece"] else ""])


def in_words(game_dir):
    """The lines of `show`, for an agent: what the game may take, what is beyond that, and what has become heavier."""
    lines, kind = record(game_dir), kind_of(game_dir)
    out = ["It shall run on %s." % limits()["for"][kind]["name"]]
    out += ["TOO HEAVY: %s%s, and it may take %s." % (SAYS[one["what"]] % number(one["now"]), _where(one), number(one["may"])) for one in too_heavy(lines, kind)]
    out += ["HEAVIER: %s, before it %s%s." % (SAYS[one["what"]] % number(one["now"]), number(one["before"]), _where(one)) for one in heavier(lines)]
    return out + ([] if len(out) > 1 else ["Nothing is too heavy, and nothing has become heavier." if lines else "It was not measured yet."])


def look(game_dir):
    """After a measuring of the studio's: write down what has become heavier, once. tools/pulse.py calls it when its line stands in the record."""
    found = heavier(record(game_dir))
    if found:
        fc.emit("pulse.heavier", "Heavier than before: %s" % ", ".join("%s (%s before)" % (SAYS[one["what"]] % number(one["now"]), number(one["before"])) for one in found),
                project=fc.game_slug(game_dir) or "studio", actor="system", control="C11", data={"piece": found[0]["piece"], "numbers": found})
    return found


# ---------------------------------------------------------------- the ticket that makes it lighter

def _mendings(slug):
    """[(when, the ticket, its numbers)] of the tickets that were written for what was too heavy, the oldest first."""
    return [(e.get("ts") or "", e.get("ticket"), e["data"].get("numbers") or {}) for e in fc.read_log(tool_calls=False, quietly=True)[0]
            if e.get("type") == "pulse.mending" and e.get("project") == slug and isinstance(e.get("data"), dict)]


def due(game_dir):
    """What is too heavy and has no ticket yet. What was mended once, or given up, comes again only when it has grown anew by a quarter since:
    the same thing is not begun again and again."""
    found = too_heavy(record(game_dir), kind_of(game_dir)) if record(game_dir) else []
    if not found:
        return []
    import ticket  # here: it imports much, and the list of what is next asks for every game
    of, out = _mendings(fc.game_slug(game_dir)), []
    for one in found:
        when, tid = next(((when, tid) for when, tid, numbers in reversed(of) if one["what"] in numbers), ("", ""))
        if tid:
            file = Path(game_dir) / "tickets" / (tid + ".md")
            meta = records.split_front_matter(records.read_text(file))[0] if file.is_file() else {"given_up": "yes"}
            if meta.get("stage") != "done" and not ticket.given_up(meta):
                continue
            row = [line for line in record(game_dir) if one["what"] not in GROWTH or line.get("by") == one["by"]]  # what a person's play shows the studio's look may never have shown
            since = [_value(line, one["what"]) for line in _in_a_row(row, one["what"]) if (line.get("at") or "") > _ended(game_dir, tid, when)]
            if not since or (one["now"] * AGAIN > max(since) if one["what"] == "fps" else one["now"] < AGAIN * min(since)):
                continue
        out.append(one)
    return out


def _ended(game_dir, tid, when):
    return max((e.get("ts") or "" for e in fc.read_log(tool_calls=False, quietly=True)[0] if e.get("type") == "ticket.moved" and e.get("ticket") == tid
                and e.get("project") == fc.game_slug(game_dir)), default=when)


def _where_it_grows(one):
    """What is known of a growth, for who mends it."""
    its = one["grows"]
    how = ("the same recording %s times over, %s minutes of play" % (its.get("rounds"), number(its["minutes"])) if one["by"] == "studio" else
           "a person played for %s minutes, and it was so twice. Where `take --grows` does not show it, it comes from something that they do and the stand-in does not" % number(its["minutes"]))
    return " ".join(["Seen in %s." % how, "It did not grow yet with %s." % one["since"] if one["since"] else "", growth.where_to_look(its)]).replace("  ", " ")


def mend(game_dir):
    """Write the ticket for what is too heavy, ready to be built, and return its id. Raises Refused."""
    import ticket
    found, may = due(game_dir), limits()["for"][kind_of(game_dir)]["name"]
    if not found:
        raise Refused("nothing of this game is too heavy that has no ticket yet")
    while len(found) > 1 and not ticket.fits("## Acceptance criteria\n" + "\n".join(_wanted(found)[1])):
        found = found[:-1]  # one ticket promises only so much (C1). What is left gets one of its own
    title, wanted = _wanted(found)
    tid = ticket.new_ticket(game_dir, title, acceptance=wanted, out_of_scope=[
        "- New things to see or to do, and a change of the rules.",
        "- Making the game poorer. Where that is the only way left, this ticket goes to `blocked`, and the person is asked with both pictures which they want."])
    fc.emit("pulse.mending", "%s: make the game lighter, for it takes more than %s has" % (tid, may), project=fc.game_slug(game_dir) or "studio",
            actor=fc.current_role(), ticket=tid, control="C11", data={"numbers": {one["what"]: one["now"] for one in found}})
    if ticket.move_ticket(game_dir, tid, "ready"):
        raise Refused("%s is written, and could not be moved to ready" % tid)
    return tid


def _wanted(found):
    """(the title of the ticket for these numbers, its Acceptance criteria)."""
    place = next((one["where"] for one in found if one["where"]), "")
    short = ["at least" if one["what"] == "fps" else "at most" for one in found]
    wanted = ["%s, %s %s (it was %s%s%s)" % (SAYS[one["what"]] % "N", much, number(one["may"]), number(one["now"]), _where(one),
                                            "" if one["before"] is None else ", and %s before that" % number(one["before"])) for one, much in zip(found, short)]
    grows = next((one for one in found if one["what"] in GROWTH), None)
    title = "Make the game lighter%s" % (": it needs more with every minute" if grows and not place else " at %s" % records.one_line(str(place)) if place else "")
    return title, [
        "- [ ] The cause stands in the Evidence, as a number: what was counted or left out to find it, and what came of it. Look first, change then.%s" % (
            " " + _where_it_grows(grows) if grows else ""),
        *("- [ ] `python tools/pulse.py take%s: %s" % (" --grows` in the copy" if one["what"] in GROWTH else "` in the copy, twice", line) for one, line in zip(found, wanted)),
        "- [ ] Pictures of the same moments from before and after, side by side: nothing that the person has asked for or chosen is missing or poorer."]


# ---------------------------------------------------------------- what the person says

def runs_on(game_dir, kind, answer=None):
    """What the game shall run well on, by the person's click or their answer. Returns whether it is another one now. Raises Refused."""
    if kind not in KINDS:
        raise Refused("a game runs on one of these: %s" % ", ".join(KINDS))
    file, slug = Path(game_dir) / "game.json", fc.game_slug(game_dir) or "studio"
    why = fc.not_the_person("What a game shall run on", answer, slug, kind)
    if why:
        fc.emit("control.blocked", "C19 human gates (P6): " + why, project=slug, actor=fc.current_role(), control="C19", status="blocked", data={"for": kind})
        raise NotThePerson(why)
    with records.locked(file):
        old = file.read_bytes()
        game = records.read_json(file)[0]
        if not isinstance(game, dict):
            raise Refused("the game's game.json cannot be read, so nothing was changed")
        if game.get("for") == kind:
            return False
        was = kind_of(game_dir)
        records.write_atomic(file, (json.dumps(dict(game, **{"for": kind}), indent=2) + "\n").encode("utf-8"))
        why = fc.not_written(fc.emit("pulse.for", "This game shall run well on %s" % limits()["for"][kind]["name"], project=slug, actor="human", control="C19",
                                     data=dict({"for": kind, "was": was}, **({"answer": answer} if answer else {}))))
        if why:
            records.write_atomic(file, old)
            raise Refused("Nothing was changed, because it could not be written down that it was you: %s." % why)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="What a game may take of a computer (C11)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("show", "mend", "runs-on"):
        one = sub.add_parser(name)
        one.add_argument("game")
    one.add_argument("kind", choices=KINDS)
    one.add_argument("--answer", metavar="Q-ID", help="the question on the dashboard in whose answer the person has said it")
    args = ap.parse_args(argv)
    if not (Path(args.game) / "game.json").is_file():
        sys.stderr.write("STOP %s is not the folder of a game (no game.json)\n" % args.game)
        return 1
    try:
        if args.cmd == "show":
            print("\n".join(in_words(args.game)))
        elif args.cmd == "mend":
            tid = mend(args.game)
            print("%s is written and ready. Commit tickets/%s.md with log/events.jsonl, then build it." % (tid, tid))
        else:
            print("It is written down." if runs_on(args.game, args.kind, args.answer) else "It was so already.")
        return 0
    except NotThePerson as e:
        sys.stderr.write("BLOCKED [C19] %s\n" % e)
    except (Refused, records.Busy, OSError) as e:
        sys.stderr.write("STOP %s\n" % e)
    return 1


if __name__ == "__main__":
    sys.exit(main())
