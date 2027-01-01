"""Show a game's map, suggest the next part, and record the person's marks.

Controls: C28 map contract (the rules are tools/map_schema.py; this tool asks that module),
C3 spec change control (the builder role may not mark a part), C16 event log (map.created,
map.marked, map.done, map.reopened).
Principles: P6 humans judge what machines can't (only the person marks a part), P3 enforce.

  python tools/game_map.py show   --project-dir <game> [<part>]
  python tools/game_map.py next   --project-dir <game>
  python tools/game_map.py brief  --project-dir <game> --gate <concept|slice|milestone|release>
  python tools/game_map.py mark   --project-dir <game> <part> needed [--reason "..."]
  python tools/game_map.py mark   --project-dir <game> <part> not-needed --reason "..."
  python tools/game_map.py mark   --project-dir <game> <part> later [--reason "..."]
  python tools/game_map.py done   --project-dir <game> <part> [<part> ...] [--stage <stage>]      (all of them, or none)
  python tools/game_map.py reopen --project-dir <game> <part>
  python tools/game_map.py check  --project-dir <game>
  python tools/game_map.py affected

The person's yes at the gate of the second and the third stage says "good enough" of each part whose work is finished too. `brief` ends
with that sentence, the card on the dashboard shows it, and the click runs `done` for these parts (carried, dashboard/server.py).

`mark`, `done` and `reopen` take --answer <Q-id>: the question about this part that the person has answered on the dashboard. A studio
that works by itself needs it (tools/running.py), and the event names the question.

The parts are the studio's, catalog/game-map.json. What this game decided about each part is
<game>/game-map.json. A part's state is worked out each time from that file and from the
requests and tickets labelled with the part (map_schema.rows); it is never stored.

`mark`, `done` and `reopen` write the game's file and are the person's own word. Each one reads
the file, changes one part and writes the whole file back, so each holds the file's lock
(records.locked) from its read to its write: marks run at the same time all land, one after
the other. One that cannot have the lock in LOCK_WAIT seconds stops and writes nothing; one whose
lock file cannot be opened at all stops at once with the system's error. Only the person's own
sentence marks a part, and the tool holds to that before any file is touched
(factory_common.not_the_person): under C28 it refuses every agent, and everybody in a session of
Claude Code where the studio's guards do not run, because nobody can tell an agent from the
person there. With STUDIO_ROLE=builder (or a STUDIO_ROLE that names no role) the three are refused
under C3. In a ticket's copy of the game (games/.worktrees/...) they stop: the copy has a map of
its own, which goes when the copy goes. `show`, `next`, `brief`, `check` and `affected` only read,
and are open to every role and in a copy.

A `mark` with a reason prints the reason back as it was recorded, because a shell can take signs
out of a sentence without a word.

`show` also reads the event log for the gate.decided events of this game (the record /gate
writes) and prints `gate decision recorded: <decision>` under the title of each stage that has
one, so nobody is told again to decide a stage they have already decided. Only a decision of the
person's counts, as in tools/studio_events.py state.

What every new game has of a part from its first day stands in the map too (map_schema.brought). `show`, `next` and `brief`
say it for a game that has the file which proves it, and leave out the questions that are answered with it.

A request or a ticket file that nobody can read may hold open work on any part. `show`, `next`,
`brief` and `affected` name each such file, `check` reports it, and `done` is refused until it can
be read.

`affected` is for the person who has just removed or renamed a part of the studio's map (and
raised its version). It lists, for every game in studio.json, each part id the game still
names, in its game-map.json or on a request or ticket, that the studio map no longer has. A
game whose game-map.json cannot be read is listed too, as not checked. When studio.json itself
is missing, cannot be read or has no "projects" list, no game was checked: that is a STOP and
exit 1, never a clean answer.
Nothing rewrites a game: each one is mended by hand, on the person's word.

Nothing here raises on a missing, unreadable or malformed file: every refusal is a message on
stderr and exit 1, and a refusal writes nothing.

Python stdlib only.
"""
import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import map_schema  # noqa: E402
import records  # noqa: E402
import ticket  # noqa: E402

CHOICES = {"needed": "yes", "not-needed": "no", "later": "later"}  # the command's word: the file's
SAID = {"yes": "needed", "no": "not needed", "later": "decide later"}
NOTHING_LEFT = "Every part is done or not needed. Nothing to suggest."
GATE_DECISIONS = ("approve", "reject", "kill")  # the words /gate records (.claude/skills/gate/SKILL.md)
LOCK_WAIT = records.LOCK_WAIT  # seconds mark, done and reopen wait for another one to finish


# --------------------------------------------------------------------------- shared helpers
def _stop(message):
    sys.stderr.write("STOP %s\n" % message)
    return 1


def _is_game_dir(project_dir, named=True):
    """True for the folder of a game, else False after a STOP line.

    named: its game.json has to say what the game is called, because the event log knows a game by that name
    alone. Without it a mark would be logged for a game called "studio", and no decision at a gate would be found.
    """
    try:
        is_dir = Path(project_dir).is_dir()
        ok = is_dir and (Path(project_dir) / "game.json").is_file()
    except (OSError, ValueError):
        is_dir = ok = False
    if not is_dir:
        _stop("%s is not a directory, so it cannot be a game" % (project_dir,))
    elif not ok:
        _stop("%s is not a game folder (no game.json)" % (project_dir,))
    elif named:
        path = Path(project_dir) / "game.json"
        value, _, error = records.read_json(path)
        slug = value.get("slug") if isinstance(value, dict) else None
        if error is not None or not isinstance(slug, str) or not slug.strip():
            _stop("%s cannot be used: %s" % (path, map_schema.unusable(path, error) if error is not None
                                             else 'it has no "slug", the short name of the game'))
            return False
    return ok


def _in_a_copy(project_dir):
    """True, after a STOP line, in a ticket's copy of the game: a mark made there would go when the copy goes."""
    wrong = ticket.folder_problem(project_dir)
    if wrong:
        _stop(wrong.replace("and a ticket is kept", "and the game map is kept"))
    return wrong is not None


def _refuse(project_dir, part, message):
    """A C28 refusal: control.blocked, a BLOCKED line on stderr, exit code 1."""
    msg = "C28 map contract (P6): %s" % message
    fc.emit("control.blocked", msg, project=ticket.slug_of(project_dir), actor=fc.current_role(),
            control="C28", status="blocked", data={"part": part})
    sys.stderr.write("BLOCKED [C28] %s\n" % msg)
    return 1


def _builder(project_dir, what):
    """True, after a C3 refusal, when the builder role tries a command that writes."""
    if fc.current_role() != "builder":
        return False
    what = "game_map.py %s" % what
    msg = ("C3 spec change control (P1): role 'builder' may not edit game-map.json (%s). Only the person "
           "marks a part of the map; ask the human." % what)
    fc.emit("control.blocked", msg, project=ticket.slug_of(project_dir), actor="builder", control="C3",
            status="blocked", data={"command": what})
    note = getattr(fc, "role_note", None)  # the unknown-role wording, when factory_common has it
    sys.stderr.write("BLOCKED [C3] %s%s\n" % (msg, note() if note else ""))
    return True


def _not_the_person(project_dir, part, answer=None):
    """True, after a C28 refusal, when this mark cannot be recorded as the person's own (P6)."""
    why = fc.not_the_person("The mark on %s" % part, answer, ticket.slug_of(project_dir), part)
    if why:
        _refuse(project_dir, part, "%s A part of the map is marked in the conversation, in a terminal of the person's "
                "own, or with --answer Q-... when they have answered a question about it on the dashboard." % why)
    return why is not None


def _load(project_dir):
    """What every command starts with: (studio map, game file or None), or None after saying why."""
    if not _is_game_dir(project_dir):
        return None
    studio, problems = map_schema.read_map()
    if studio is None:
        for problem in problems:
            _stop("the studio's game map cannot be used: %s" % problem)
        return None
    game, problems = map_schema.read_game_map(project_dir, studio)
    if problems:
        for problem in problems:
            _stop("this game's map cannot be used: %s" % problem)
        return None
    return studio, game


def _rows(project_dir, studio, game):
    """(map_schema.rows for this game, one row per part in map order; the files map_schema.read_work cannot read)."""
    requests, tickets, unread = map_schema.read_work(project_dir)
    return map_schema.rows(studio, game, requests, tickets), unread


def _unread_lines(unread):
    """What to print wherever the map is shown while a request or a ticket cannot be read; [] when all can."""
    lines = ["- %s: %s" % found for found in unread]
    return ["Work may be missing here, because this cannot be read:"] + lines if lines else []


def _named(row):
    return "%s (%s)" % (row["title"], row["id"])


def _find(all_rows, part):
    for row in all_rows:
        if row["id"] == part:
            return row
    _stop("%r is not a part of the game map. `show` lists the parts." % (part,))
    return None


def _not_a_stage(stage):
    return _stop("%r is not a stage. The stages are: %s." % (stage, ", ".join(map_schema.STAGES)))


# --------------------------------------------------------------------------- show, next, brief
# The states in which open labelled work is named beside the state: "in progress", which is
# that work, and the three the person's mark decides whatever work there is. Without the ids a
# request or ticket labelled before anyone marked the part needed, or after it was marked done,
# would be nowhere on the map.
_NAMES_OPEN_WORK = (map_schema.IN_PROGRESS, map_schema.DECIDE_LATER, map_schema.NOT_NEEDED, map_schema.DONE)


def _open_shown(row):
    """"; open: T-0001, R-0001" for a row whose open work is named beside its state, else ""."""
    return "; open: %s" % ", ".join(row["open"]) if row["open"] and row["state"] in _NAMES_OPEN_WORK else ""


def _state_shown(row):
    shown = row["state"]
    if row["state"] == map_schema.NOT_NEEDED:
        shown = "%s (%s)" % (shown, records.one_line(row["reason"]))
    return shown + _open_shown(row)


def _detail(project_dir, studio, row, unread, first_line, reason=None):
    part = map_schema.part_by_id(studio, row["id"])
    stage = next(s for s in studio["stages"] if s["id"] == part["stage"])
    lines = [first_line, "Stage: %s" % stage["title"], "State: %s" % _state_shown(row)]
    if reason:
        lines.append("Reason: %s" % reason)
    lines += _unread_lines(unread)
    lines += ["", "What it is: %s" % part["what"], "Why it matters: %s" % part["why"],
              "Enough for now: %s" % part["enough"], "Often not needed when: %s" % part["often_not_needed_when"]]
    if part.get("answered_in"):
        lines.append("Where the answer goes: %s" % part["answered_in"])
    if part["guides"]:
        lines.append("Guides: %s" % ", ".join(part["guides"]))
    there = map_schema.has_already(part, project_dir)
    lines += ["In the game already: %s" % there] if there else []
    asked = map_schema.questions(part, project_dir)
    lines += ["", "Starter questions:"] if asked else []
    lines += ["%d. %s" % (n, q) for n, q in enumerate(asked, 1)]
    return "\n".join(lines)


def _there(project_dir, studio):
    """[(part, what this game has of it from its first day, in words)], in map order."""
    return [(part, has) for part in studio["parts"] for has in [map_schema.has_already(part, project_dir)] if has]


def _gate_decisions(project_dir):
    """The last gate decision recorded for each stage of this game: {stage id: decision}.

    Read from the event log: the gate.decided events /gate records, the same ones
    tools/studio_events.py state reads. A stage with no such event is not in the result. As
    there, only what the person decided counts, and a game that was made again under its old
    name starts from nothing.
    """
    slug = ticket.slug_of(project_dir)
    found = {}
    for event in fc.read_events_raw():
        data = event.get("data")
        if event.get("type") == "project.created" and event.get("project") == slug:
            found = {}
        if event.get("type") != "gate.decided" or event.get("project") != slug or not isinstance(data, dict):
            continue
        if event.get("actor") != "human":
            continue
        gate, decision = data.get("gate"), data.get("decision")
        if isinstance(gate, str) and gate in map_schema.STAGES and decision in GATE_DECISIONS:
            found[gate] = decision
    return found


def show(project_dir, part=None):
    """Print the whole map, or one part in full. Returns 0, or 1 when it cannot."""
    found = _load(project_dir)
    if found is None:
        return 1
    studio, game = found
    all_rows, unread = _rows(project_dir, studio, game)
    if part is not None:
        row = _find(all_rows, part)
        if row is None:
            return 1
        print(_detail(project_dir, studio, row, unread, "Part: %s" % _named(row)))
        return 0
    pick = map_schema.next_part(all_rows)
    decided = _gate_decisions(project_dir)
    print("Game map for %s" % ticket.slug_of(project_dir))
    if game is None:
        print("This game has no game-map.json yet. The first mark creates it.")
    for stage in studio["stages"]:
        print("")
        print(stage["title"])
        if stage["id"] in decided:
            print("  gate decision recorded: %s" % decided[stage["id"]])
        for row in all_rows:
            if row["stage"] != stage["id"]:
                continue
            print("  %s %-19s  %s%s" % ("->" if row is pick else "  ", row["state"], _named(row), _open_shown(row)))
    there = _there(project_dir, studio)
    if there:
        print("\nIn the game already, as in every new one. Nobody is asked for it, and no ticket builds it:")
        print("\n".join("- %s: %s" % (part["id"], has) for part, has in there))
    print("")
    if unread:
        print("\n".join(_unread_lines(unread) + [""]))
    if pick is None:
        print(NOTHING_LEFT)
    else:
        print("Suggested next: %s" % _named(pick))
        print(map_schema.WHY_NEXT[pick["state"]])
    return 0


def next_part(project_dir):
    """Print the one suggested part in full. Returns 0, or 1 when the map cannot be read."""
    found = _load(project_dir)
    if found is None:
        return 1
    studio, game = found
    all_rows, unread = _rows(project_dir, studio, game)
    pick = map_schema.next_part(all_rows)
    if pick is None:
        print("\n".join([NOTHING_LEFT] + _unread_lines(unread)))
        return 0
    print(_detail(project_dir, studio, pick, unread, "Suggested next: %s" % _named(pick), map_schema.WHY_NEXT[pick["state"]]))
    return 0


def brief(project_dir, gate):
    """Print the lines a gate brief includes for this gate. Returns 0, or 1 when it cannot."""
    found = _load(project_dir)
    if found is None:
        return 1
    studio, game = found
    order = list(map_schema.STAGES)
    if gate not in order:
        return _not_a_stage(gate)
    if game is None:  # an older game: the brief says so and lists nothing
        print("no game map")
        return 0
    at = order.index(gate)

    def line(row):
        if row["state"] == map_schema.DONE and row["done"]["stage"] in order[:at]:
            shown = "confirmed at %s%s; still right?" % (row["done"]["stage"], _open_shown(row))
        elif row["state"] == map_schema.IN_PROGRESS:
            shown = "%s (open: %s)" % (row["state"], ", ".join(row["open"]))
        else:
            shown = _state_shown(row)  # "not needed (<reason on one line>)", else the state word; then open work
        return "- %s: %s" % (row["title"], shown)

    all_rows, unread = _rows(project_dir, studio, game)
    print("Parts for the %s gate" % gate)
    for row in all_rows:
        if row["stage"] == gate:
            print(line(row))
    there = _there(project_dir, studio)
    mine = [has for part, has in there if part["stage"] == gate]
    if mine:
        print("In the game already, as in every new one, and there to be tried")
        print("\n".join("- %s" % has for has in mine))
    earlier = [row for row in all_rows if row["stage"] in order[:at]
               and (row["state"] != map_schema.NOT_NEEDED or row["open"])]  # not needed, yet work is open: shown
    if earlier:
        print("From earlier stages")
        for row in earlier:
            print(line(row))
    for said in _unread_lines(unread):
        print(said)
    print("Waits for a later stage%s: %s" % (", but for what is in the game already" if there else "", studio["stages"][at]["leaves_out"]))
    print("You can say yes although something here is not finished.")
    yes = [] if unread else _carried(project_dir, all_rows, gate)
    if yes:
        print("%s %s." % (map_schema.with_your_yes(yes), "; ".join(row["title"] for row in yes)))
    return 0


def _carried(project_dir, found, gate, events=None):
    """map_schema.carried, but for the parts that they have said something about since the last piece of work came into the game: a "not yet" of
    theirs is not turned into "good enough" by a yes to the stage. tools/whats_next.py does not ask about these again either (new_since)."""
    found = map_schema.carried(found, gate)
    if not found:
        return []
    import question  # here, and not above: only a stage that ends needs it
    slug, events = ticket.slug_of(project_dir), fc.read_log(tool_calls=False, quietly=True)[0] if events is None else events
    played = {tid for tid, text in map_schema.read_work(project_dir)[1].items()
              if not isinstance(text, OSError) and records.split_front_matter(text)[0].get("kind") == "playtest"}  # to have played is nothing new
    fresh = max((e.get("ts") or "" for e in events if e.get("project") == slug and (e.get("type") == "experiment.applied" or e.get("type") == "ticket.moved"
                 and isinstance(e.get("data"), dict) and e["data"].get("to") == "done" and e.get("ticket") not in played)), default="")
    told = {records.one_line(about) for q in question.read(events).values() if q["answered"] > fresh for about in q["about"]}
    return [row for row in found if "%s %s" % (slug, row["id"]) not in told]


def carried(project_dir, gate, events=None):
    """The rows that the person's yes at this gate makes done. None while a file cannot be read: it may hold open work on any part."""
    studio = map_schema.read_map()[0]
    game, problems = map_schema.read_game_map(project_dir, studio) if studio else (None, [])
    if game is None or problems:
        return []
    found, unread = _rows(project_dir, studio, game)
    return [] if unread else _carried(project_dir, found, gate, events)


# --------------------------------------------------------------------------- mark, done, reopen
def _change(project_dir, part, what, change, answer=None):
    """Run one of mark, done and reopen: what the three share. Returns the exit code.

    In this order: the folder is a game (a folder that is no game has no roles); the builder
    is refused under C3, and under C28 whoever cannot be the person; the folder is the game's own
    and no ticket's copy, all before any file is touched; then, holding the file's lock from the
    read to the write, both maps are read, the part is found, and change(studio map, game file
    or None, the part's row, the files nobody can read) does the rest. what names the command for
    the C3 refusal, and answer the question on the dashboard in whose answer the person has said it.
    """
    if (not _is_game_dir(project_dir) or _builder(project_dir, what) or _not_the_person(project_dir, part, answer)
            or _in_a_copy(project_dir)):
        return 1
    try:
        with records.locked(map_schema.game_map_path(project_dir), LOCK_WAIT):
            found = _load(project_dir)
            if found is None:
                return 1
            studio, game = found
            all_rows, unread = _rows(project_dir, studio, game)
            row = _find(all_rows, part)
            return 1 if row is None else change(studio, game, row, unread)
    except records.Busy as e:
        return _stop("%s was not changed: %s" % (part, e))


def _entry(row, **changed):
    """The game-file entry of a row, with these keys changed."""
    return dict({"needed": row["needed"], "reason": row["reason"], "done": row["done"]}, **changed)


def created(project_dir, game_file, slug=None):
    """Emit map.created for a game's new game-map.json (tools/new_game.py calls this too)."""
    slug = slug or ticket.slug_of(project_dir)
    count = len(game_file["parts"])
    fc.emit("map.created", "game map created for %s (%d part%s, version %s)" % (
        slug, count, "" if count == 1 else "s", game_file["map_version"]),
        project=slug, actor=fc.current_role(), data={"map_version": game_file["map_version"], "parts": count})


def _sweep(project_dir):
    """Take away the temp files a killed command left beside the game's file (game-map.json.<pid>.tmp).

    Only for the holder of the file's lock: no other command can be in the middle of a write,
    so every such file is a leftover. Never raises; one that cannot be removed stays.
    """
    path = map_schema.game_map_path(project_dir)
    left = re.compile(re.escape(path.name) + r"\.[0-9]+\.tmp", re.I)
    try:
        names = [name for name in os.listdir(str(path.parent)) if left.fullmatch(name)]
    except OSError:
        return
    for name in names:
        try:
            os.unlink(str(path.with_name(name)))
        except OSError:
            pass


def _save(project_dir, studio, game, entries):
    """Write the game's file with the entries {part: entry} changed. True when written; else a STOP line.

    The file is written whole and brought up to the studio's map first (map_schema.synced): a
    part the game's file lacked joins as "decide later". A game with no file gets one, and
    map.created says so. The caller holds the file's lock, so leftover temp files go first.
    """
    data = map_schema.new_game_map(studio) if game is None else map_schema.synced(game, studio)[0]
    data["parts"].update(entries)
    _sweep(project_dir)
    try:
        map_schema.write_game_map(project_dir, data)
    except OSError as e:
        _stop("%s was not changed: cannot write %s: %s" % (", ".join(entries), map_schema.MAP_FILE, e))
        return False
    if game is None:
        created(project_dir, data)
    return True


def _emit(project_dir, kind, summary, data, answer=None):
    """Log what the file now says. The file is what counts: a log that cannot be written is said and stops nothing."""
    data = dict(data, answer=answer) if answer else data
    event = fc.emit(kind, summary, project=ticket.slug_of(project_dir), actor=fc.current_role(), data=data)
    why = fc.not_written(event)
    if why:
        sys.stderr.write("NOTE %s: this counts, but it is not in the event log: %s\n" % (data["part"], why))


def mark(project_dir, part, choice, reason=None, answer=None):
    """Record whether the game needs a part. Returns 0, or 1 when refused."""
    def change(studio, game, row, _unread):
        needed = CHOICES[choice]
        said = reason.strip() if isinstance(reason, str) else ""
        if needed == "no" and not said:
            return _stop("--reason must say why the game does not need it")
        try:  # the reason goes into the event whatever the choice, and an event that cannot be written is dropped
            said.encode("utf-8")
        except UnicodeEncodeError as e:  # half a character (a lone surrogate) off the command line
            return _stop("%s was not changed: --reason holds text that cannot be saved as UTF-8: %s" % (part, e))
        kept = said if needed == "no" else ""  # the file keeps a reason only for "no" (D4)
        if row["needed"] == needed and row["reason"] == kept:
            print("%s: no change" % part)
            return 0
        if row["done"] and needed != "yes":  # nothing clears a done mark but reopen
            return _refuse(project_dir, part, "%s is marked done for the %s stage; reopen it before changing "
                           "whether the game needs it" % (part, row["done"]["stage"]))
        if not _save(project_dir, studio, game, {part: _entry(row, needed=needed, reason=kept)}):
            return 1
        word = SAID[needed]
        _emit(project_dir, "map.marked", "%s: %s%s" % (part, word, ": " + records.one_line(said) if said else ""),
              {"part": part, "needed": needed, "reason": said}, answer)
        print("%s: %s" % (part, word))
        if said:  # what the shell left of the person's words
            print("reason: %s" % records.one_line(said))
        return 0

    return _change(project_dir, part, "mark %s %s" % (part, choice), change, answer)


def _next_seq(game):
    """The seq the next done mark gets: 1 more than the highest in the game's file; 1 for the first."""
    seqs = [e["done"]["seq"] for e in (game["parts"].values() if game else []) if e["done"]]
    return max(seqs + [0]) + 1


def done(project_dir, parts, stage=None, answer=None):
    """Record the person's word that a part, or each of several, is done for a stage. Returns 0, or 1 when refused: then none of them is."""
    parts = [parts] if isinstance(parts, str) else list(dict.fromkeys(parts))

    def change(studio, game, _row, unread):
        all_rows = _rows(project_dir, studio, game)[0]
        order, marks, said = list(map_schema.STAGES), {}, []
        for part in parts:
            row = _find(all_rows, part)
            if row is None:
                return 1
            own = row["stage"]
            # a plain `done <part>` (no --stage) never moves a later stage's mark back
            for_stage = own if stage is None else stage
            if for_stage not in order:
                return _not_a_stage(for_stage)
            if order.index(for_stage) < order.index(own):
                return _refuse(project_dir, part, "%s belongs to the %s stage, so it cannot be done for the %s stage"
                               % (part, own, for_stage))
            if row["needed"] != "yes":
                return _refuse(project_dir, part, "%s is not marked as needed (it is \"%s\"); mark it needed first"
                               % (part, SAID[row["needed"]]))
            if row["open"]:
                return _refuse(project_dir, part, "%s still has open work (%s); finish it or close it first"
                               % (part, ", ".join(row["open"])))
            if unread:
                return _refuse(project_dir, part, "%s cannot be marked done now: there may be open work on it in what "
                               "cannot be read (%s); put that right first, `check` says what is wrong"
                               % (part, ", ".join(name for name, _ in unread)))
            if row["done"] and stage is None and order.index(row["done"]["stage"]) > order.index(for_stage):
                for_stage = row["done"]["stage"]  # confirmed for a later stage already: that mark stands
            if row["done"] and row["done"]["stage"] == for_stage:
                said.append((part, "%s: already done for the %s stage" % (part, for_stage), False))
                continue
            marks[part] = _entry(row, done={"stage": for_stage, "seq": _next_seq(game) + len(marks)})
            said.append((part, "%s: done for the %s stage" % (part, for_stage), not row["finished"] and own != order[0] and not (
                # first-stage parts are answered by documents
                map_schema.brought(map_schema.part_by_id(studio, part), project_dir) or {}).get("whole")))
        if marks and not _save(project_dir, studio, game, marks):
            return 1
        for part, line, unlabelled in said:
            if part in marks:
                _emit(project_dir, "map.done", line, {"part": part, "stage": marks[part]["done"]["stage"]}, answer)
            print(line)
            if unlabelled:
                print("note: no finished work is labelled with this part")
        return 0

    for part in parts[1:]:  # each is the person's word: an answer on the dashboard has to be about every one of them
        if _not_the_person(project_dir, part, answer):
            return 1
    return _change(project_dir, parts[0], "done %s" % " ".join(parts), change, answer)


def reopen(project_dir, part, answer=None):
    """Clear a part's done mark, on the person's word. Returns 0, or 1 when refused."""
    def change(studio, game, row, _unread):
        if not row["done"]:
            return _stop("%s is not marked done, so there is nothing to reopen" % part)
        if not _save(project_dir, studio, game, {part: _entry(row, done=None)}):
            return 1
        _emit(project_dir, "map.reopened", "%s: reopened" % part, {"part": part}, answer)
        print("%s: reopened" % part)
        return 0

    return _change(project_dir, part, "reopen %s" % part, change, answer)


# --------------------------------------------------------------------------- check
def check(project_dir):
    """Report exactly what check C28 reports. Returns 1 when there is a problem."""
    if not _is_game_dir(project_dir, named=False):  # what the game is called is C7's to check
        return 1
    problems, detail = map_schema.contract_problems(project_dir)
    for problem in problems:
        print("PROBLEM %s" % problem)
    if problems:
        return 1
    print("game map ok (%s)" % detail)
    return 0


# --------------------------------------------------------------------------- affected
def _strays(game_dir, known):
    """What of one game cannot be read, and what it names that the studio map does not have.

    Two lists of lines without the game's name. Its game-map.json is read as it is, not
    validated: a file that names such a part is not valid, and that is the very thing to list.
    A file that is there but cannot be read, a game-map.json without a parts object too, gets a
    line saying it was not checked, so the game is named and not counted as clean. Then every
    label on a request or a ticket, whatever its status.
    """
    named, path = [], map_schema.game_map_path(game_dir)
    requests, tickets, unread = map_schema.read_work(game_dir)
    value, _, error = records.read_json(path)
    parts = value.get("parts") if error is None and isinstance(value, dict) else None
    if isinstance(parts, dict):
        named += ["%s names %r" % (map_schema.MAP_FILE, pid) for pid in parts if pid not in known]
    elif not isinstance(error, FileNotFoundError):  # there, and its parts cannot be known
        unread.insert(0, (map_schema.MAP_FILE, 'it is not a JSON object with a "parts" object' if error is None
                          else records.one_line(map_schema.unusable(path, error))))
    for record_id, label in map_schema.labels(requests, tickets):
        if label not in known:
            named.append("%s%s is labelled %r" % (record_id, ".json" if record_id in requests else "", label))
    return ["%s could not be read, so it was not checked: %s" % found for found in unread], named


def affected():
    """After a part was removed or renamed: the games of studio.json that still name it.

    Reads only: nothing is rewritten and no event is emitted. One line per file that cannot be
    read and per stray id, then one closing line. Returns 0, or 1 when the studio's map cannot
    be used or studio.json gives no list of games.
    """
    studio, problems = map_schema.read_map()
    if studio is None:
        for problem in problems:
            _stop("the studio's game map cannot be used: %s" % problem)
        return 1
    known = set(map_schema.part_ids(studio))
    value, _, error = records.read_json(fc.studio_root() / "studio.json")
    projects = value.get("projects") if error is None and isinstance(value, dict) else None
    if not isinstance(projects, list):  # no list of games is not a studio with no stray part
        why = ('has no "projects" list' if error is None else "is missing" if isinstance(error, FileNotFoundError)
               else ("cannot be read: %s" if isinstance(error, OSError) else "is not valid JSON: %s")
               % records.one_line(error))
        return _stop("the games could not be listed, so none was checked: studio.json %s" % why)
    looked = hit = unsure = 0
    for project in projects:
        if not isinstance(project, dict):
            continue
        slug, path = project.get("slug"), project.get("path")
        try:
            game_dir = fc.studio_root() / path  # a path that is already whole stays as it is
            is_game = (game_dir / "game.json").is_file()
        except (OSError, TypeError, ValueError):
            is_game = False
        if not is_game:
            print("%s: not looked at: %s is not a game folder" % (slug, path))
            continue
        unread, named = _strays(game_dir, known)
        for line in unread + named:
            print("%s: %s" % (slug, line))
        looked += 1
        hit += bool(named)
        unsure += bool(unread)
    said = "%d game%s looked at." % (looked, "" if looked == 1 else "s")
    if hit:
        said += (" %d name%s a part the studio map (version %s) does not have. Nothing mends a game for you: in each "
                 "one, delete or rename the entry in %s and correct the part on each record, by hand."
                 % (hit, "s" if hit == 1 else "", studio["version"], map_schema.MAP_FILE))
    else:
        said += " None names a part the studio map (version %s) does not have%s." % (
            studio["version"], ", as far as the files can be read" if unsure else "")
    print(said + (" Put right what could not be read, then run this again." if unsure else ""))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Game map tool (C28).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("--project-dir", required=True)
    s.add_argument("part", nargs="?", help="print this one part in full")
    for name in ("next", "check"):
        sub.add_parser(name).add_argument("--project-dir", required=True)
    b = sub.add_parser("brief")
    b.add_argument("--project-dir", required=True)
    b.add_argument("--gate", required=True)
    m = sub.add_parser("mark")
    m.add_argument("--project-dir", required=True)
    m.add_argument("part")
    m.add_argument("choice", choices=sorted(CHOICES))
    m.add_argument("--reason", help="the person's words; required for not-needed")
    d = sub.add_parser("done")
    d.add_argument("--project-dir", required=True)
    d.add_argument("part", nargs="+")
    d.add_argument("--stage", help="the stage it is confirmed for; default is the part's own stage")
    r = sub.add_parser("reopen")
    r.add_argument("--project-dir", required=True)
    r.add_argument("part")
    for one in (m, d, r):
        one.add_argument("--answer", metavar="Q-ID", help="the question on the dashboard in whose answer the person has said it")
    sub.add_parser("affected")  # takes no game: it reads every game of studio.json
    a = ap.parse_args(argv)
    if a.cmd == "affected":
        return affected()
    if a.cmd == "show":
        return show(a.project_dir, a.part)
    if a.cmd == "next":
        return next_part(a.project_dir)
    if a.cmd == "brief":
        return brief(a.project_dir, a.gate)
    if a.cmd == "mark":
        return mark(a.project_dir, a.part, a.choice, a.reason, a.answer)
    if a.cmd == "done":
        return done(a.project_dir, a.part, a.stage, a.answer)
    if a.cmd == "reopen":
        return reopen(a.project_dir, a.part, a.answer)
    return check(a.project_dir)


if __name__ == "__main__":
    sys.exit(main())
