"""From what the person says about a model to new versions of it, and into the game: the half of tools/models.py that writes.

Controls: C1 (the ticket says what is wanted), C12 (it is made in a copy of its own), C3 and C19 (which version goes into the game is the person's word
alone), C16 (event log: model.begun, model.kept, model.taken, model.named).
Principles: P4 (small reversible steps), P5 (every version stays), P6 (the person decides).

  python tools/models.py begin <game> hanne --wish W-1a2b3c                 the first round, or the next one, for what they said about hanne
  python tools/models.py begin <game> hanne --answer Q-1a2b3c [--from 1b]   the next round, for the words in their answer
  python tools/models.py keep  <copy> hanne a --says "a smaller hat, pushed back" [--from 1a]
  python tools/models.py ask   <game> hanne [1a 2b]                         shows them on the page: those of the newest round, or these
  python tools/models.py take  <game> hanne/1a --answer Q-1a2b3c            only where a click did not do it
  python tools/models.py versions <game> [hanne]                            what there is, and what each says

`begin` makes the ticket (kind `look`) with their words, the spots they marked and where the code of the model stands, commits it, makes its copy, moves it to
building and tells the person that it has begun. A next round goes on in the same copy. Two models have two tickets, and neither waits for the other.

A version is a commit on the ticket's branch that holds all in which it differs from the game, and behind it one that takes it back again. So no
later version loses it, it goes wherever the branch goes (tools/carry.py), and it lands with the ticket as history that changes nothing. After `keep` the
copy is again as this round began: like the game, or like the version that they liked best. `--from` begins the next one at another version.

The person's click on a version is `take-model hanne/1a` of a question (tools/question.py). It lays that version into the copy and moves the ticket to review.
Words beside the click, or in its place, are the next round. A version can be taken when its ticket is over too: then it gets a new ticket, and is
laid onto the game as it is now. Where that does not go, the ticket stays in building, and the builder makes that version once more.

All of this stands in the event log. The pictures and version.json in .studio/models/<id>/<version>/ are for the page, and are made anew at any time.
"""
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import ticket as ticket_tool  # noqa: E402
import worktree as wt  # noqa: E402

COMMANDS = ("begin", "keep", "ask", "take", "versions")
FOLDER = ".studio/models"  # of the game's own folder
MODEL = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
VERSION = re.compile(r"(%s)/([0-9]{1,3}[a-z])" % MODEL.pattern)
MOST_SAYS = 200
STAYS = "as-it-is"  # the choice that leaves the model as it is
ONCE_MORE = "Your game has changed since this one was made, so it cannot go in as it is. The studio makes it once more, and it may look a little different. Then it goes into your game."
ORDER = ("first", "second", "third", "fourth", "fifth")


class Refused(wt.Stop):
    """Nothing was changed; str() says why, in a sentence."""


# --------------------------------------------------------------------------- what the log says
def _about(slug, events=None):
    """The events about the models of this game, since a game was last begun under its name."""
    found = []
    for e in fc.read_log(tool_calls=False, quietly=True)[0] if events is None else events:
        if e.get("project") == slug:
            if e.get("type") == "project.created":
                found = []
            elif e.get("type") in ("model.begun", "model.kept") or e.get("type") == "model.taken" and e.get("actor") == "human":  # nobody else takes one
                found.append(e)
    return found


def of(slug, events=None):
    """{model: {"ticket": the newest, "round", "from": what the next version begins at, "versions": [{"version", "says", "from", "commit", "ticket"}],
    "taken": the one that they took last, "laid": whether it lies in the copy, "said": their words of the newest round,
    "took": [(version, ticket)], all that they ever took}}."""
    found = {}
    for e in _about(slug, events):
        data = wt.data_of(e)
        one = found.setdefault(str(data.get("model")), {"ticket": "", "round": 0, "from": "", "versions": [], "taken": "", "laid": False, "said": "", "took": []})
        if e["type"] == "model.begun":
            one.update(ticket=e.get("ticket"), round=data.get("round", 1), said=data.get("said", ""), taken="", laid=False, **{"from": data.get("from", "")})
        elif e["type"] == "model.kept":
            one["versions"].append({k: data.get(k, "") for k in ("version", "says", "from", "commit")})
            one["versions"][-1]["ticket"] = e.get("ticket")
            one["from"] = data.get("next", "")
        else:
            one.update(ticket=e.get("ticket"), taken=data.get("version", ""), laid=bool(data.get("laid")))
            one["took"].append((one["taken"], one["ticket"]))
    return found


def version_of(slug, name):
    """What the log says of "hanne/1a", or None."""
    fits = VERSION.fullmatch(name) if isinstance(name, str) else None
    return next((one for one in (of(slug).get(fits[1]) or {"versions": []})["versions"] if one["version"] == fits[2]), None) if fits else None


def newest(one):
    """The versions of the newest round, the first first."""
    return sorted((v for v in one["versions"] if int(v["version"][:-1]) == one["round"]), key=lambda v: v["version"])


def in_the_game(game, one):
    """The version that the game has: the one that was taken last of those whose ticket is done, else ""."""
    def landed(tid):
        with contextlib.suppress(OSError):
            meta = records.split_front_matter(records.read_text(Path(game) / "tickets" / ("%s.md" % tid)))[0]
            return bool(meta) and meta.get("stage") == "done" and not ticket_tool.given_up(meta)
        return False
    return next((version for version, tid in reversed(one["took"] if one else ()) if version and tid and landed(tid)), "")


MOST_NAME = 40


def named(slug, events=None):
    """{model: the name that the person has given it}, since a game was last begun under this name."""
    found = {}
    for e in fc.read_log(tool_calls=False, quietly=True)[0] if events is None else events:
        if e.get("project") == slug and e.get("type") == "project.created":
            found = {}
        elif e.get("project") == slug and e.get("type") == "model.named" and e.get("actor") == "human":
            found[wt.data_of(e).get("model")] = wt.data_of(e).get("name")
    return {model: name for model, name in found.items() if isinstance(model, str) and isinstance(name, str) and name}


def name_it(game, model, name):
    """The person calls a model so from now on, and "" takes their name for it back. Raises Refused and wt.Blocked."""
    slug, name = wt.slug_of(Path(game).resolve()), records.one_line(name)
    refused = fc.not_the_person("A name for %s" % model)
    if refused:
        fc.emit("control.blocked", "C19 human gates (P6): " + refused, project=slug, actor=fc.current_role(), control="C19", status="blocked")
        raise wt.Blocked("C19", "C19 human gates (P6): " + refused)
    if not _listed(game, model):
        raise Refused("this is not there any more. Look at what the game is made of once more")
    if len(name) > MOST_NAME:
        raise Refused("a name has at most %d characters" % MOST_NAME)
    if name != named(slug).get(model, ""):
        was = name_of(game, model)
        question._written(fc.emit("model.named", "%s is called %s" % (was, name) if name else "%s has the name again that the game gives it" % was, project=slug, actor="human", control="C19",
                                  data={"model": model, "name": name}))


def taken_by(slug, qid):
    """The versions that were taken with the answer to this question."""
    return {"%s/%s" % (wt.data_of(e).get("model"), wt.data_of(e).get("version")) for e in _about(slug) if e["type"] == "model.taken" and wt.data_of(e).get("answer") == qid}


def once_more(slug, qid):
    """What becomes of a version that they took with this answer and that does not fit onto the game any more, in words for them, else ""."""
    found = next((wt.data_of(e) for e in _about(slug) if e["type"] == "model.taken" and wt.data_of(e).get("answer") == qid and not wt.data_of(e).get("laid")), None)
    return found and ONCE_MORE or ""


def name_of(game, model):
    """What the person knows it by."""
    return str(named(wt.slug_of(Path(game).resolve())).get(model) or _listed(game, model).get("name") or model.replace("-", " ").capitalize())


def _listed(game, model):
    """What tools/models.py `list` has found out about a model, {} without that."""
    made = records.read_json(Path(game) / FOLDER / "models.json")[0]
    return next((m for m in (made.get("models") if isinstance(made, dict) else None) or [] if isinstance(m, dict) and m.get("id") == model), {})


def brief(text, most=120):
    text = records.one_line(text)
    return text if len(text) <= most else text[:most - 3].rsplit(" ", 1)[0] + "..."


# --------------------------------------------------------------------------- a round begins
def _only_the_conversation(what):
    if fc.current_role() != "human":
        raise Refused("only the conversation that runs the studio %s, and here the role %r asks" % (what, fc.current_role()))


def _clicked(asked):
    """The version that the choice shows which they clicked, for each field, "" where it shows none."""
    return [question._chosen(f, asked["answers"].get(f["id"], {}), "model") for f in asked["fields"]]


def _words(slug, model, wid, qid, begins):
    """(their words, the version to begin at, the spots that they marked, what the ticket says of where the words stand)."""
    events = fc.read_log(tool_calls=False, quietly=True)[0]
    if qid:
        asked = question.read(events).get(qid)
        if not asked or asked["project"] != slug or asked["state"] != question.ANSWERED:
            raise Refused("%s is no question of this game with an answer that is still to be acted on" % qid)
        chosen = [VERSION.fullmatch(one) for one in _clicked(asked)]
        liked = next((c[2] for c in chosen if c and c[1] == model), "")
        words = "\n".join(filter(None, (one["words"].strip() for one in asked["answers"].values())))
        if not words:
            raise Refused("they wrote nothing in %s, so there is nothing to go on from" % qid)
        return words, begins or liked, [], qid
    said = next((e for e in events if e.get("type") == "wish.made" and wt.data_of(e).get("wish") == wid and e.get("project") == slug and e.get("actor") == "human"), None)
    data = wt.data_of(said) if said else {}
    if data.get("kind") == "picture":  # they pointed at it on a picture of the game
        return data["text"].strip(), begins, [], wid
    about = re.fullmatch(r"model (%s)(?:/([0-9]{1,3}[a-z]))?" % MODEL.pattern, str(data.get("about", "")))
    if not about or about[1] != model:
        raise Refused("%s is no wish of this game about %s" % (wid, model))
    return data["text"].strip(), begins or about[2] or "", data.get("pins") if isinstance(data.get("pins"), list) else [], wid


def _told(game, model, words, pins, source, round_):
    """Their words as the ticket has them. Each line is a quotation, so none of theirs can be a heading."""
    lines = ["- [ ] Round %d: what they said is answered (%s):" % (round_, source)] + ["  > " + line for line in words.splitlines()]
    for n, pin in enumerate(pins, 1):
        if isinstance(pin, dict) and str(pin.get("says", "")).strip():
            lines.append("  > Pin %d: %s" % (n, records.one_line(str(pin["says"]))))
    seen = [path for path in (Path(game) / FOLDER / model / "notes").glob(source + ".*")] or [path for path in (Path(game) / ".studio" / "pointed").glob(source + ".*")]
    return lines + (["  What they saw, with their pins on it: %s" % fc.typed(seen[0], fc.studio_root())] if seen else [])


def _one_of(game, model):
    """For the ticket, when one line of the game makes several different ones: which of them it is. Nothing in the code calls it by its id."""
    its, top = _listed(game, model), Path(game) / FOLDER
    made = records.read_json(top / "models.json")[0]
    all_ = [m for m in made["models"] if isinstance(m, dict) and (its.get("like") or model) in (m.get("id"), m.get("like"))] if its else []
    if len(all_) < 2:
        return []
    seen = next((top / model / name for name in ("turn.webp", "poses.webp") if (top / model / name).is_file()), None)
    return ["That line makes %d different ones, and this is number %d of them, in the order in which the game makes them%s. Only this one changes: the others stay as they are." % (
        all_[0].get("kinds") or len(all_), all_.index(its) + 1, ", as `%s` shows it" % fc.typed(seen, fc.studio_root()) if seen else "")]


def _new_ticket(game, model, wanted):
    name, where = name_of(game, model), _listed(game, model).get("from")
    return ticket_tool.new_ticket(game, "New versions of %s" % name, kind=ticket_tool.LOOK_KIND, acceptance=[
        *wanted, "- [ ] What goes into the game is the version that the person took, as they saw it", "",
        "The model is `%s`. %s" % (model, "Its code stands at %s." % where if where else "Nobody has noted where its code stands: look for its name in Assets/Game."),
        *_one_of(game, model),
        "Each version begins at the game as it is, or at the one that they liked best, and is kept with `python tools/models.py keep`."],
        out_of_scope=["- All that is not how it looks or sounds: only Assets/Game and Assets/Art change, and a landing refuses the rest. No rule, no test", "- Every other model"])


def _commit(place, tid, says):
    paths = [one for one in (wt.ticket_file(place, tid), wt.log_in(place)) if one and one in wt.changes(place.top)]
    if paths:
        wt.git(place.top, "add", "--sparse", "--", *paths)
        wt.git(place.top, "commit", "-q", "--cleanup=whitespace", "-F", "-", "--", *paths, given="%s: %s, %s\n\nStudio-Ticket: %s\n" % (place.slug, tid, says, tid))


@contextlib.contextmanager
def _quietly():
    """What the tools in here print is for those who call them one by one. When something goes wrong all of it is said."""
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            yield
    except BaseException:
        sys.stderr.write(said.getvalue())
        raise


def _moved(game, tid, stage):
    if ticket_tool.stage_now(game, tid) != stage and ticket_tool.move_ticket(game, tid, stage):
        raise Refused("%s could not be moved to %s" % (tid, stage))


def _open(game, one):
    """The stage of the ticket of a model when it is not over, else ""."""
    with contextlib.suppress(OSError):
        meta = records.split_front_matter(records.read_text(Path(game) / "tickets" / ("%s.md" % one["ticket"])))[0] if one and one["ticket"] else {}
        return "" if not meta or ticket_tool.given_up(meta) or meta.get("stage") == "done" else meta.get("stage", "")
    return ""


def begin(game, model, wid=None, qid=None, begins=""):
    """Begin a round. Returns (the ticket, the game in its copy, the round, the version that it begins at). Raises wt.Stop."""
    _only_the_conversation("begins new versions")
    place, slug = wt.find_place(game), wt.slug_of(Path(game).resolve())
    words, begins, pins, source = _words(slug, model, wid, qid, begins)
    one = of(slug).get(model)
    if begins and not version_of(slug, "%s/%s" % (model, begins)):
        raise Refused("there is no version %s of %s" % (begins, model))
    stage, again = _open(place.game, one), bool(one and one["said"] == source)
    if stage in wt.MAY_LAND:
        raise Refused("%s is on its way into the game with what they took last. When it has landed, this will do" % one["ticket"])
    round_ = one["round"] if again else (one or {"round": 0})["round"] + 1
    with _quietly():
        if again:  # it was cut off
            tid = one["ticket"]
        else:
            wanted = _told(place.game, model, words, pins, source, round_)
            if stage:
                tid = one["ticket"]
                file = place.game / "tickets" / (tid + ".md")
                with records.locked(file):
                    records.write_atomic(file, ticket_tool.fill_section(records.read_text(file), "Acceptance criteria", wanted).encode("utf-8"), own_temp=True)
            else:
                tid = _new_ticket(place.game, model, wanted)
            wt.note(place._replace(role="system"), tid, "model.begun", "%s, round %d: %s" % (name_of(game, model), round_, brief(words)), model=model, round=round_, said=source, **{"from": begins})
        if ticket_tool.stage_now(place.game, tid) == "backlog":
            _moved(place.game, tid, "ready")
        _commit(place, tid, "round %d of %s" % (round_, model))
        copy = _copy(place, tid)
        _lay(place, copy, model, begins)
        _moved(place.game, tid, "building")
        name = name_of(game, model)
        if qid and not again:
            question.close(qid, "New versions of %s are being made from what you wrote. You see them here in a few minutes." % name)
        elif wid and not again:
            import wish  # here: it needs question.py, which needs this file
            wish.take(wid, "New versions of %s are being made. You see them here in a few minutes, and nothing in your game changes until you take one." % name)
        for q in question.everything().values():
            if q["state"] == question.OPEN and q["project"] == slug and "%s %s" % (slug, tid) in q["about"]:
                question.close(q["id"], "You have said more since then, and newer versions are being made.", take_back=True)
    return tid, copy.game, round_, begins


# --------------------------------------------------------------------------- what lies in the copy
def _builders(place):
    """The place as the builder has it. A version is the builder's work, whoever lays it in: so the reviewer and qa look at it, and nobody counts as its judge
    who has only clicked."""
    return place._replace(role="builder", why="")


def _copy(place, tid):
    """The copy of the ticket with the game as it is now and nothing else in it. What somebody had not saved there is kept aside."""
    copy = wt.copy_for(place, tid)
    if not copy.folder.is_dir():
        wt.create(place, tid)
    _clean(place, wt.open_copy(place, tid))
    _as_begun(place, copy)
    if not wt.holds(place.top, wt.commit_of(copy.folder, "HEAD"), wt.main_tip(place)):
        wt.update(place, tid)
    return wt.open_copy(place, tid)


def _as_begun(place, copy):
    """Take back on the ticket's branch what a version has left there: one that was taken and sent back, or a `keep` that was cut off between its two
    commits. Each version is all its difference from the game, so none may lie under the next. Returns whether there was something."""
    head = wt.commit_of(copy.folder, "HEAD")
    game = wt.tree_of(copy.folder, wt.begun_at(place, head, wt.main_tip(place)))
    if wt.tree_of(copy.folder, head) == game:
        return False
    wt.git(copy.folder, "read-tree", "--reset", "-u", game)
    wt.save(_builders(place), copy.ticket, ["The copy is as the game is"])
    return True


def _clean(place, copy, known=None):
    """Make the copy as it was saved last. known: the tree that it has when nobody has written in it since the studio laid it there."""
    if wt.changes(copy.folder):
        if known is None or wt._all_taken(copy) != known:
            wt.kept_aside(place, copy, "What was not saved as a version")
            wt._all_taken(copy)
        wt.git(copy.folder, "reset", "-q", "--hard")


def _lay(place, copy, model, version):
    """Lay a version onto what is saved in the copy, and leave it unsaved there. "" is the game as it is. Returns whether that went."""
    if not version:
        return True
    commit = version_of(place.slug, "%s/%s" % (model, version))["commit"]
    if not wt.commit_of(place.top, commit):
        return False  # it was made on another computer, and has not come from there
    if not wt.git(copy.folder, "cherry-pick", "--no-commit", commit, fine=None).code:
        return True
    wt.git(copy.folder, "reset", "-q", "--hard")
    there = in_the_game(place.game, of(place.slug).get(model))  # each version is all in which it differs from the game without any: so the one that is in there goes out first
    for way in (["revert", "--no-commit", version_of(place.slug, "%s/%s" % (model, there))["commit"]], ["cherry-pick", "--no-commit", commit]) if there and there != version else ():
        if wt.git(copy.folder, *way, fine=None).code:
            wt.git(copy.folder, "reset", "-q", "--hard")
            return False
    wt.git(copy.folder, "revert", "--quit", fine=None)  # else git waits for the end of it
    return bool(there) and there != version


def _seen_already(models, copy_game, model):
    """What `show` has made of this model in the copy, when nothing that could make it look different was written since. Else None."""
    said = models.read(copy_game)
    made = [path.stat().st_mtime for path in (Path(copy_game) / FOLDER / model).glob("*.*") if path.suffix in (".webp", ".wav")]
    written = [path.stat().st_mtime for one in ticket_tool.LOOKS for path in (Path(copy_game) / one).rglob("*") if path.is_file()]
    return said if said and made and min(made) > max(written, default=0) and said.get("of") == models.print_of(Path(copy_game)) else None


def _pictures(copy_game, model, into):
    """The pictures of a model as it is in this copy, into a folder. Returns (what models.json says of them, a sentence when there are none). Raises wt.Stop
    when the game does not begin with it: nobody is shown a version that does not run."""
    import godot_run  # here, as the next one: only this needs them
    try:
        import models
    except ImportError:
        models = None
    if not models or not fc.godot_bin():
        return {}, "There are no pictures of it: %s." % ("there is no Godot on this computer" if models else "this studio cannot make them yet")
    lines = []
    with tempfile.TemporaryDirectory() as folder:
        try:
            said = _seen_already(models, copy_game, model)
            if said:  # the builder has looked at it as it is now, and nothing is drawn twice
                folder = Path(copy_game) / FOLDER
            else:
                said = models.make(copy_game, [model], folder, report=lines.append)
        except godot_run.Problem as e:
            raise Refused("it was not kept, for the game has to run to be drawn with it, and here: %s. What you wrote is still in the copy\n%s" % (e, getattr(e, "said", "")[-2000:]))
        one = next((m for m in said["models"] if m["id"] == model), None)
        if one is None:
            raise Refused("the game has no %s any more with this, so it was not kept. The names come from its code: leave that of this one as it is" % model)
        if not any(one.get(key) for key in ("turn", "poses", "sound")):
            raise Refused("no picture of it was made, and nobody can choose what they do not see. It was not kept, and the copy is as you left it: try it once more.\n%s" % "\n".join(lines[-3:]))
        for path in (Path(folder) / model).glob("*"):
            shutil.copyfile(str(path), str(into / path.name))
        seen = {key: one[key] for key in ("turn", "poses", "sound", "size") if one.get(key)}
        return seen, ""


def keep(copy_game, model, letter, says, begins=""):
    """Keep what the copy holds as a version. Returns ("1a", a sentence about its pictures or ""). Raises wt.Stop."""
    game, tid = fc.own_game(copy_game), fc.copy_of(str(Path(copy_game).resolve()))[1]
    if not game or not tid:
        raise Refused("%s is no ticket's copy of a game" % fc.typed(copy_game))
    place = _builders(wt.find_place(game))
    one, says = of(place.slug).get(model), records.one_line(says)
    if not one or one["ticket"] != tid:
        raise Refused("%s is not about %s. Change no other model, and keep this one under its own name" % (tid, model))
    if ticket_tool.stage_now(game, tid) != "building" or one["taken"]:
        raise Refused("the person has taken a version already, or %s is not being built" % tid)
    if not re.fullmatch("[a-z]", letter):
        raise Refused("a version has one small letter: a, b or c")
    if not says or len(says) > MOST_SAYS:
        raise Refused("--says tells the person in one short sentence what is different, in at most %d characters" % MOST_SAYS)
    version = "%d%s" % (one["round"], letter)
    begins = begins or one["from"]
    if version_of(place.slug, "%s/%s" % (model, version)):
        raise Refused("%s/%s is kept already. Take the next letter" % (model, version))
    if begins and begins != version and not version_of(place.slug, "%s/%s" % (model, begins)):
        raise Refused("there is no version %s of %s" % (begins, model))
    copy, ticket = wt.open_copy(place, tid), wt.ticket_file(place, tid)
    wt.git(copy.folder, "checkout", "-q", "HEAD", "--", ticket)  # its words are the same in every version
    tree = wt._all_taken(copy)
    with _quietly():
        if _as_begun(place, copy):
            wt.git(copy.folder, "read-tree", "--reset", "-u", tree)
    old = wt.commit_of(copy.folder, "HEAD")
    for v in [None, *one["versions"]]:
        if tree == wt.tree_of(copy.folder, old) if v is None else tree == wt.tree_of(place.top, v["commit"]):
            raise Refused("the copy is the same as %s, so there is nothing new to keep" % ("the game" if v is None else "%s/%s" % (model, v["version"])))
    wrong = wt.judge(place, copy, "builder", old, tree)
    if wrong:
        raise Refused("%s/%s was not kept:\n%s" % (model, version, wt.told_off(place, wrong)))
    into = game / FOLDER / model / version
    shutil.rmtree(str(into), ignore_errors=True)
    into.mkdir(parents=True)
    try:
        seen, lacks = _pictures(copy.game, model, into)
        with _quietly():
            wt.save(place, tid, ["%s/%s: %s" % (model, version, says)])
            commit = wt.commit_of(copy.folder, "HEAD")
            wt.git(copy.folder, "read-tree", "--reset", "-u", old)
            wt.save(place, tid, ["%s/%s is kept, and the copy is as it was" % (model, version)])
    except BaseException:
        shutil.rmtree(str(into), ignore_errors=True)
        raise
    data = {"version": version, "says": says, "from": one["from"], "ticket": tid, **seen}
    records.write_atomic(into / "version.json", (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    wt.note(place, tid, "model.kept", "%s/%s: %s" % (model, version, says), model=model, version=version, says=says, commit=commit, next=begins, **{"from": one["from"]})
    _lay(place, copy, model, begins)
    return version, lacks


# --------------------------------------------------------------------------- the person chooses
def ask(game, model, some=()):
    """Show versions to the person: those of the newest round, or these. Returns the question's id. Raises wt.Stop or question.Refused."""
    place = wt.find_place(game)
    one, name = of(place.slug).get(model), name_of(game, model)
    there = in_the_game(place.game, one)
    shown = [v for v in one["versions"] if v["version"] in some] if one and some else [v for v in newest(one) if v["version"] != there] if one else []
    if there and (there in some or not shown):
        raise Refused("%s/%s is in the game already, so nobody has to choose it" % (model, there))
    if not shown or len(shown) < len(set(some)):
        raise Refused("there is no such version of %s yet" % model)
    goes_on = _open(place.game, one)
    if goes_on in wt.MAY_LAND:
        raise Refused("%s is on its way into the game with the one that they took" % one["ticket"])
    new = "new " if goes_on else ""  # one that was made earlier is none
    choices = [{"id": "v" + v["version"], "label": "The %s" % ORDER[n] if len(shown) > 1 else "The %sone" % (new or "other "), "means": v["says"][:1].upper() + v["says"][1:], "model": "%s/%s" % (model, v["version"]),
                "decides": ["take-model %s/%s" % (model, v["version"])], "outcome": "%s goes into your game like this, as soon as it is checked." % name} for n, v in enumerate(shown[:5])]
    leaves = {"id": STAYS, "label": "Leave it as it is now", "means": "The new versions are kept" if len(shown) > 1 else "The new version is kept", "outcome": "%s stays as before. The new versions are kept, and you can take one later." % name}
    if goes_on:
        leaves["decides"] = ["give-up " + one["ticket"]]
    return question.ask(place.slug, {
        "title": "Which one shall it be: %s" % name, "about": ["%s %s" % (place.slug, one["ticket"])] if goes_on else [],
        "text": "%s from what you said. Nothing of it is in your game yet." % ("Here is a %sversion, made" % new if len(shown) == 1 else "Here are %s %sversions, made" % ({2: "two", 3: "three"}.get(len(shown), len(shown)), new)),
        "fields": [{"id": "version", "label": "Which one do you like best?", "choices": [*choices, leaves], "words": "may",
                    "help": "Shall something still be different? Click the one that comes closest and write what. Then there are newer versions of it first, and nothing goes into your game yet."}],
        "then": "They wrote something, so nothing was taken. What they want to be different is the next round, from the version that they clicked:  python tools/models.py begin %s %s "
                "--answer <this question>   (--from and a version when their words name another one). When their words ask for nothing:  python tools/models.py take %s <the version> "
                "--answer <this question>, and close it." % (place.shown, model, place.shown)}, place.game)


def take(game, name, qid=None):
    """Lay the version that the person took into the copy of its ticket, which then goes on as every other. Returns (the ticket, whether it is laid). Raises wt.Stop."""
    place = wt.find_place(game)
    refused = fc.not_the_person("To take %s" % name, qid, place.slug, name)
    if refused:
        raise wt.Blocked("C19", "C19 human gates (P6): " + refused)
    clicked = qid and [one for one in _clicked(question.everything()[qid]) if one]
    if clicked and name not in clicked:
        raise wt.Blocked("C19", "C19 human gates (P6): in %s the person clicked %s, and not %s" % (qid, clicked[0], name))
    it = version_of(place.slug, name)
    if it is None:
        raise Refused("there is no version %s" % name)
    model, version = name.split("/")
    one = of(place.slug)[model]
    stage, tid = _open(place.game, one), one["ticket"]
    if stage in wt.MAY_LAND:
        raise Refused("%s is on its way into the game already, with %s" % (model, one["taken"]))
    with _quietly():
        if not stage:
            tid = _new_ticket(place.game, model, ["- [ ] The person took %s, which was made earlier: %s" % (name, it["says"])])
            _moved(place.game, tid, "ready")
            _commit(place, tid, name)
        copy = wt.copy_for(place, tid)
        if copy.folder.is_dir():  # what `keep` has laid there for the next version is nobody's work
            _clean(place, wt.open_copy(place, tid), _as_laid(place, copy, model, one["from"]))
        copy = _copy(place, tid)
        before = wt.commit_of(copy.folder, "HEAD")
        laid = _lay(place, copy, model, version)
        if laid and not wt.changes(copy.folder):
            raise Refused("the game has %s already" % name)
        if laid:
            file = copy.game / "tickets" / (tid + ".md")
            records.write_atomic(file, ticket_tool.fill_section(records.read_text(file), "Evidence", [
                "The person took %s: %s" % (name, it["says"]), "It is laid in as it was kept (%s). Nothing but how it looks changed, so no test was written first." % it["commit"][:12]]).encode("utf-8"))
            _moved(place.game, tid, "building")
            wt.save(_builders(place), tid, ["%s is the one that the person took" % name])
        _moved(place.game, tid, "review" if laid else "building")
        wt.note(place, tid, "model.taken", "%s: %s" % (name, it["says"]), model=model, version=version, answer=qid or "",
                laid=wt.commit_of(copy.folder, "HEAD") if laid else "", on=before)
        if qid is None:
            _commit(place, tid, "%s was taken" % name)
    return tid, laid


def _as_laid(place, copy, model, version):
    """The tree of the copy when nothing was written in it since this version was laid there."""
    commit = version and (version_of(place.slug, "%s/%s" % (model, version)) or {}).get("commit")
    return wt.tree_of(place.top, commit) if commit and wt.commit_of(place.top, commit) else None


def given_up(game, tid):
    """The person leaves the model as it is: the copy goes, and the branch stays with every version on it."""
    place = wt.find_place(game)
    if wt.is_look(place, tid) and wt.copy_for(place, tid).folder.is_dir():
        with _quietly():
            wt.remove(place, tid)


def landed(game, tid):
    """The version that they took is in the game: its pictures are those of the game now, without a new start of it. One that the builder had to make once
    more may look different, so its pictures are made by the next `show`."""
    for model, one in of(wt.slug_of(Path(game).resolve())).items():
        if one["ticket"] != tid or not one["taken"] or not one["laid"]:
            continue
        top = Path(game) / FOLDER
        about = records.read_json(top / model / one["taken"] / "version.json")[0]
        with contextlib.suppress(records.Busy), records.locked(top / "models.json", 1):
            whole = records.read_json(top / "models.json")[0]
            there = next((m for m in whole["models"] if isinstance(m, dict) and m.get("id") == model), None) if isinstance(whole, dict) and isinstance(whole.get("models"), list) else None
            if there is None or not isinstance(about, dict) or not any(about.get(key) for key in ("turn", "poses", "sound")):
                continue
            for path in (top / model / one["taken"]).iterdir():
                if path.suffix in (".webp", ".wav"):
                    records.write_atomic(top / model / path.name, path.read_bytes())
            there.update({key: about[key] for key in ("turn", "poses", "sound", "size") if about.get(key)}, print="%s-%s" % (tid, one["taken"]))
            records.write_atomic(top / "models.json", (json.dumps(whole, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


# --------------------------------------------------------------------------- the commands
def told(game, model=None):
    """What there is, in lines."""
    found = of(wt.slug_of(Path(game).resolve()))
    lines = []
    for name, one in found.items():
        if model in (None, name):
            lines.append("%s  %s, round %d, %s" % (name, name_of(game, name), one["round"], one["ticket"]))
            lines += ["  %s  %s%s%s" % (v["version"], v["says"], ", from %s" % v["from"] if v["from"] else "", "  (taken)" if v["version"] == one["taken"] else "")
                      for v in one["versions"]]
    return lines


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="models.py", description="New versions of a model (C12, C19)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in COMMANDS:
        s = sub.add_parser(name)
        s.add_argument("game", help="the game in the ticket's copy" if name == "keep" else "the game's own folder")
        s.add_argument("model", **({"nargs": "?"} if name == "versions" else {}))
        if name in ("begin", "take"):
            which = s if name == "take" else s.add_mutually_exclusive_group(required=True)
            which.add_argument("--answer", metavar="Q-1a2b3c")
        if name == "begin":
            which.add_argument("--wish", metavar="W-1a2b3c")
        if name == "keep":
            s.add_argument("letter")
            s.add_argument("--says", required=True, help="what is different, in one sentence for the person")
        if name in ("begin", "keep"):
            s.add_argument("--from", dest="begins", default="", metavar="1a", help="begin at this version, and not at the game as it is")
        if name == "ask":
            s.add_argument("some", nargs="*", metavar="1a")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "begin":
            tid, copy, round_, begins = begin(a.game, a.model, a.wish, a.answer, a.begins)
            print("%s, round %d of %s. The game in the copy, %s:  %s\nNow the builder agent, in the background, with both folders, the ticket and \"New versions of a model\" in its page." % (
                tid, round_, a.model, "as version %s has it" % begins if begins else "as it is", wt.as_typed(copy)))
        elif a.cmd == "keep":
            version, lacks = keep(a.game, a.model, a.letter, a.says, a.begins)
            print("%s/%s is kept. The copy is as the next one begins.%s" % (a.model, version, "\n" + lacks if lacks else ""))
        elif a.cmd == "ask":
            print("%s: asked. It stands on the dashboard now." % ask(a.game, a.model, a.some))
        elif a.cmd == "take":
            tid, laid = take(a.game, a.model, a.answer)
            print("%s: %s" % (tid, "it lies in the copy, and the ticket is in review." if laid else "the game has changed since, and it does not fit onto that. The builder makes it once more."))
        else:
            print("\n".join(told(a.game, a.model)) or "There is no version yet.")
    except (wt.Stop, question.Refused, records.Busy, OSError) as e:
        if isinstance(e, wt.Blocked):
            return wt.ended(e, "models.py " + a.cmd, wt.find_place(a.game))
        print("STOP %s" % e, file=sys.stderr)
        return 1
    return 0
