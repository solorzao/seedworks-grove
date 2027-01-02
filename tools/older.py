"""What every new game has, for a game that began earlier.

Controls: C25 (it writes the request, and only the person's yes brings anything), C12 (what comes is laid into the ticket's copy and lands like
all work), C16 (request.created). Principles: P6 (humans decide), P4 (small reversible steps).

  python tools/older.py lacks --project-dir <game>   what the game has not, one line for each
  python tools/older.py ask   --project-dir <game>   write the request that offers it, for the person to say yes or no to on the page;
                                                     --again: they have said no before, and want it after all

OFFERS says what a game can get, and by which file one sees that a game has it. Whoever gives all new games one thing more adds a line there, and
every older game is asked once more. What the person was offered before, or what the game had and has thrown away, is not offered again.

After the yes tools/worktree.py lays it into the copy of the ticket (`lay`), as it does for the first ticket of a game that nothing was built for yet:
nobody is asked there, for such a game is only the template. For each file that templates/godot-game has for every game:
  not in the game                  it comes in, with its .uid. In another folder of the game: that one goes to its new place first
  as some older studio had it      the newest takes its place
  changed in the game              the two are brought together (git merge-file) from the older version that fits best. Places that both have
                                   changed stand there twice, with git's marks, and somebody who knows the game makes one of them
  GameFactory.cs, which names it   stays as the game has it, unless every game is asked for something there that this one does not say yet
  a test of every game, changed    the newest takes its place where both have changed it, and the ticket names it for qa
  nothing older like it            the game's own stays, and is named. So it is with every changed file where git has only the newest commits
  thrown away by the game          it stays away
Pong's own files (PONGS) come only into a game that is still Pong. project.godot and the scene are the same in every studio until now, so
Godot has nothing to write (C24). README.md is the game's own page, and stays.

Python stdlib only.
"""
import argparse
import collections
import functools
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import photos  # noqa: E402
import records  # noqa: E402

GIVES = "what every new game has"  # the choice of such a request, by which it is known
LOOKS = "Assets/Game/Kit/Style.cs"  # a game that has it can be drawn in every style, and nothing of a scene in docs/drafts is built into it (Game.csproj)
# file, a word in it that older ones lack, what the person reads, what has to be seen in the end
OFFERS = (  # the card on the page cuts a long list, so what they ask for most stands first
    (LOOKS, "", "a look of your choice (from pixel art to as real as it gets)",
     "the game looks as it did until you choose another look for it, and drawn in another one all of it changes, and every word is as easy to read"),
    ("Assets/Game/Frame.cs", "", "a pause with settings", "Escape opens the pause in the game's own colours, the game stands still, and it goes on from there"),
    ("Assets/Game/InputSource.cs", "Joy", "a gamepad", "a gamepad steers the game and opens the pause"),
    ("Assets/Game/Kit/Tune.cs", "", "a tune of its own", "a tune of the game's own plays, and the pause turns it down"),
    ("Assets/Game/Best.cs", "", "the best score that is kept",
     "the best score is there after the next start, also the one that was reached before (in a game without a score: how far somebody came)"),
    ("Assets/Game/Kept.cs", "", "a long game that goes on where you closed it",
     "a game that takes longer than a few minutes stands where it was closed, in the pause, and a short one begins anew as before"),
    ("Assets/Game/Trying.cs", "", "sliders for its numbers, to try out while you play",
     "the pause has the line Try other numbers, a slider begins a round with another number, and each number says in plain words what it does"),
    ("Assets/Game/Pulse.cs", "", "a small board that shows how it runs",
     "F1 shows at the left how many pictures a second the game shows and what it takes of the computer, and hides it again"),
)
# This one not for every game, only for one that looks as real as it gets already, once the person has had the photographs fetched (tools/photos.py)
WORN = ("Assets/Game/Kit/Photos.cs", "", "stone, wood and ground from photographs",
        "walls, roofs, wood, bark and ground wear photographs of real ones, in the colours of the game, and everything else looks as before")
TEMPLATE = "templates/godot-game"
PONG = "Assets/Sim/Pong/PongGame.cs"
PONGS = (PONG, "Assets/Game/PongView.cs", "Assets/Art/ball.svg", "Assets/Art/paddle.svg", "Assets/ABOUT.txt", "tests/")
ITS_OWN = ("README.md", "game.json", "project.godot", ".gdignore", "Boot.tscn", "Assets/Editor/")  # of the game, or only Godot's to write
# What held for every game stood in SPLIT once, and has files of its own now. A game that has those has in SPLIT only what is its own.
GENERAL, SPLIT = ("Assets/Tests/EveryGame.cs", "SimTests/EveryGame.cs"), ("Assets/Tests/BootTest.cs", "SimTests/Tests.cs", "SimTests/Measure.cs")
RUNS = "SimTests/Program.cs"  # nothing in it is a game's any more: what an older game had changed there belongs into Measure.cs
PLAYER = "SimTests/Measure.cs"
FACTORY = "Assets/Sim/GameFactory.cs"  # the one file that names the game. What a game has there is its own, as soon as it says all that is asked of it
KEPT = ("All", "Play", "EveryNumberChangesTheGame", "Counters", "StandIn", "Script")  # of what the template has in SPLIT, this is no test of Pong: a game needs it too
ROWS = re.compile(r'^ +(?:T|Test)\("')  # a line in a list of tests
NO_PIECE = ("tuning", "playtest", "sketch", "look")  # kinds of tickets that build nothing of the real game
# What a game's own lines may still say to the kit as it was once: a file, a word that it has since then, how such a line looks, and what the newest kit wants to hear
# there. The first does not build, the second stops the picture, and the third is seen in one look only: there every shape that is made like this is missing. Whoever
# changes the kit under the games that there are adds a line here, and nobody has to find it out again
ONCE = (
    ("Assets/Sim/Talk.cs", "struct Line", re.compile(r"\(\s*string\s+Who\s*,\s*string\s+Says\s*\)"),
     "a line of a talk is a `Talk.Line` now, so a list of them is a `List<Talk.Line>`"),
    ("Assets/Game/Kit/Ground.cs", "Follow is told parts", re.compile(r"\.\s*Follow\((?=[^;]*,[^;]*,)"),
     "`Follow` is told parts of the picture now and no metres: how tall she stands in it, such as 0.23, and how far from the top the horizon lies, such as 0.36. "
     "From 11 m behind she is 0.15 tall. A test that holds the camera to metres goes by the picture, too"),
    ("Assets/Game/Kit/Shapes.cs", "WithMade", re.compile(r"\bAddSurfaceFromArrays\((?![^;]*(?:Format|Flags|WithMade))[^;]*;"),
     "a shape that is made anew out of one of the kit is missing in the game as real as it gets, unless it says how its parts are written down: "
     "`AddSurfaceFromArrays(..., arrays, null, null, <the shape of the kit>.SurfaceGetFormat(0))`"),
)
ALIKE = 0.5  # as many of its lines an older version has to share with a file, or it is not what the file was made from


def _git(folder, *words, given=None):
    """What git said, as bytes, or b"" when it knows nothing of this. What is set inside a hook of git means another place."""
    program = shutil.which("git")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_") or k.upper().startswith("GIT_CONFIG")}
    try:
        said = subprocess.run([program, "-C", str(folder), *words], input=given, capture_output=True, env=env) if program else None
    except OSError:
        return b""
    return said.stdout if said and said.returncode == 0 else b""


def _text(path):
    data = path.read_bytes()
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")  # every picture of the form PNG begins with such an end of a line


def _id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _versions(root):
    """{name of a file: the ids of all that templates/ ever had under that name, the newest first}"""
    return _versions_at(root, _git(root, "rev-parse", "HEAD"))


@functools.lru_cache(maxsize=2)  # the dashboard asks every few seconds, and to read all that git knows takes one
def _versions_at(root, head):
    found = collections.defaultdict(dict)
    for line in _git(root, "log", "-m", "--format=", "--raw", "--no-abbrev", "--no-renames", "--", "templates").decode("utf-8", "replace").splitlines():
        told, _, path = line.partition("\t")
        new = told.split(" ")[3:4]
        if new and new[0].strip("0"):
            found[path.rsplit("/", 1)[-1]].setdefault(new[0])
    return {name: list(ids) for name, ids in found.items()}


def _base(root, ids, data):
    """The older version that fits best, the newest of several, or None when none is like the file."""
    def lines(text):
        return collections.Counter(line.strip() for line in text.split(b"\n") if len(line.strip()) > 2)
    mine, best, most = lines(data), None, None
    for one in ids:
        text = _git(root, "cat-file", "blob", one)
        its = lines(text)
        both = sum((mine & its).values())
        if both >= ALIKE * min(sum(mine.values()), sum(its.values())) and both:
            apart = sum(mine.values()) + sum(its.values()) - 2 * both
            if most is None or apart < most:
                best, most = text, apart
    return best


def _members(text):
    """(name or None, lines) of each piece of a class of ours, which stands 8 blanks in. A piece begins with the comment above it."""
    found, piece, name, inside = [], [], None, False
    for line in text.decode("utf-8", "surrogateescape").split("\n"):
        own = line.startswith("        ") and line[8:9] not in (" ", "")
        if not own and not inside:
            found.append((None, piece + [line]))
            piece = []
            continue
        piece.append(line)
        if own and line[8:10] not in ("//", "[]") and line[8] not in "[{}":
            name = (re.search(r"(\w+)\s*(?:\(|=|\{|;|$)", re.sub(r"<[^<>]*(?:<[^<>]*>[^<>]*)*>", "", line)) or [None, None])[1]
            inside = True
        if inside and own and (line[8] == "}" or re.search(r"(?:;|\})\s*(?://.*)?$", line)):
            found.append((name, piece))
            piece, name, inside = [], None, False
    return found + [(None, piece)]


def _joined(pieces):
    text = "\n".join(line for _, lines in pieces for line in lines)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"(\n    \{)\n{2,}", r"\1\n", text)).encode("utf-8", "surrogateescape")


def _once(pieces):
    """{name: lines} of the members whose name stands there once. The others are no more than lines."""
    count = collections.Counter(name for name, _ in pieces if name)
    return {name: lines for name, lines in pieces if count[name] == 1}


def _merged(mine, base, new, union=False):
    """What git makes of the three, and whether it found a place that both have changed. What is no text stays the game's, and counts as one."""
    if mine == new or any(b"\0" in one for one in (mine, base, new)):
        return mine, mine != new
    with tempfile.TemporaryDirectory() as folder:
        for name, data in (("mine", mine), ("base", base), ("new", new)):
            (Path(folder) / name).write_bytes(data)
        said = subprocess.run([shutil.which("git"), "merge-file", "-p", *(["--union"] if union else []), "-L", "this game", "-L", "before", "-L",
                               "every new game", "mine", "base", "new"], cwd=folder, capture_output=True)
    if said.returncode > 127 or said.returncode < 0:
        raise OSError(said.stderr.decode("utf-8", "replace").strip() or "git merge-file did not answer")
    return said.stdout, said.returncode > 0


# A type beside others in a file, with the comment above it
_TYPE = re.compile(rb"(?ms)^(?:    (?://|\[)[^\n]*\n)*    (?:\w+ )*(?:class|struct|enum|interface) (\w+)[^\n{;]*(?:\{[^\n]*\}\n|\n    \{\n.*?^    \}\n)\n?")


_TWICE = re.compile(rb"(?ms)^<{7} this game\n(.*?)^={7}\n(.*?)^>{7} every new game\n")


def _together(mine, base, new, its_own=False):
    """(the two as one, whether places stand there twice). What the game has added is put in again behind what stood above it, and a member that both
    have changed stands there twice as a whole. So nobody has to sort lines. its_own: what the game has changed is the game's, and stays alone."""
    known = {one[1] for text in (base, new) for one in _TYPE.finditer(text)}
    beside = [one[0] for one in _TYPE.finditer(mine) if one[1] not in known]  # whole types that the game has put beside the file's own
    for one in beside:
        mine = mine.replace(one, b"", 1)
    parts = [_members(text) for text in (mine, base, new)]
    here, was, there = map(_once, parts)
    names = [{name for name, _ in pieces} for pieces in parts]
    own = {name for name in here if name not in (names[2] if its_own else names[1] | names[2])}
    both = {name for name in here if name in there and here[name] != there[name] and (name in was or name not in names[1])
            and was.get(name) not in (here[name], there[name])}
    mine = _joined((name, there[name] if name in both and name in was else lines) for name, lines in parts[0]
                   if name not in own and (name not in both or name in was))
    base = _joined((name, there[name] if name in both else lines) for name, lines in parts[1] if not (its_own and name in own))
    said = _merged(mine, base, new, its_own)[0]

    def long(text):
        return {line.strip() for line in text.split(b"\n") if len(line.strip()) > 20}
    before = long(base)

    def easy(place):  # what one side has only put beside a change of the other one is no choice, and two comments do each other no harm
        one, other = place[1], place[2]
        alone = long(one or other)
        if not (one and other):
            return one or other if 2 * len(alone & before) <= len(alone) else place[0]
        return one + other if all(line.lstrip()[:2] == b"//" for line in (one + other).splitlines()) else place[0]
    text = _TWICE.sub(easy, said)

    def twice(name):
        if its_own:
            return here[name]
        if name in was:
            one, apart = _merged(*(_joined([(name, [*side[name], ""])]) for side in (here, was, there)))
            if not apart:
                return one.decode("utf-8", "surrogateescape").split("\n")[:-1]
        return ["<<<<<<< this game", *here[name], "=======", *there[name], ">>>>>>> every new game"]
    left = [(name, twice(name) if name in both else lines) for name, lines in _members(text)]
    last = next((at for at in reversed(range(len(left))) if left[at][0]), len(left) - 1)
    if its_own:  # what the game's own tests use, they go on using
        uses = [[line for _, lines in side for line in lines if re.match(r"using [\w. =]+;", line)] for side in (parts[0], left)]
        at, line = next(((at, line) for at, (_, lines) in enumerate(left) for line in lines if line.startswith("using ")), (0, None))
        more = [one for one in uses[0] if one not in uses[1]]
        left[at] = (None, [one for each in left[at][1] for one in ([*more, each] if each == line else [each])])
    above = None
    for name, lines in parts[0]:
        if name in own:
            at = next((at for at, (one, _) in enumerate(left) if one and one == above), last)
            left.insert(at + 1, (name, ([""] if lines[0].lstrip()[:1] == "/" or lines[1:] else []) + lines))
            last += 1
        above = name or above
    text = _joined(left)
    if beside:
        head, end, rest = text.rpartition(b"\n}")
        text = b"\n\n".join([head, *(one.rstrip() for one in beside)]) + end + rest
    return text, bool(re.search(rb"(?m)^<{7} ", text))


def _names(text):
    return {name for name, _ in _members(text) if name}


def _asked(text):
    """What a class of ours can be asked from outside: the lines with which its public members begin."""
    return set(re.findall(rb"(?m)^ {8}public [^\n]*", text))


def _without(text, names):
    """A file of tests without the members of these names, and without the lines of its list that name them."""
    left, called = [], re.compile(r"\b(?:%s)\b(?:\(\))?\)" % ("|".join(map(re.escape, names)) or "-"))
    for name, lines in _members(text):
        if name in names:
            while left and left[-1] == "":
                left.pop()
            continue
        left += [line for line in lines if not (ROWS.search(line) and called.search(line))]
    return "\n".join(left).encode("utf-8", "surrogateescape")


def _only_its_own(mine, base, new, every):
    """(the three versions of a file of SPLIT with nothing in them but what is the game's own, which of the general tests the game had changed).
    every: the members of EveryGame.cs. One that is hidden in there and that the game's own tests call stays with them, too."""
    was, here, there = _names(base), _names(mine), _names(new)
    gone, before = (was & set(every)) - there, None
    while gone != before:
        before, rest = gone, _without(mine, gone).decode("utf-8", "surrogateescape")
        gone = {name for name in gone if not (re.search(r"(?m)^        private (?!protected)", "\n".join(every[name])) and re.search(r"\b%s\b" % re.escape(name), rest))}
    then = {name: lines for name, lines in _members(base) if name}
    changed = sorted({name for name, lines in _members(mine) if name in gone and [x for x in lines if x] != [x for x in then[name] if x]})
    found = dict(re.findall(r"(?m)^ {12}(\w+) = (Only<\w+>\(\w+\));", "\n".join(line for name, lines in _members(mine) if name in gone for line in lines)))
    mine = _without(mine, gone).replace(b"Measure.Run(", b"Program.Measured(")  # where it stands now
    for name, where in found.items():  # the start of the game is a general thing now and knows no view of this one: the test looks for it itself
        mine = re.sub(rb"(?m)^(        private \w+ %s);" % name.encode(), rb"\1 => " + where.replace("(game)", "(CurrentScene)").encode() + b";", mine)
    for words in re.findall(rb"(?m)^        .* All =$", new):
        mine = re.sub(rb"(?m)^        .* All =$", lambda _: words, mine)
    return mine, _without(base, gone | (was - here)), _without(new, there - here - set(KEPT)), changed


def _called(game):
    """[(what Pong calls it, what this game does)]: its rules, their folder and its view."""
    said = []
    for file in sorted((game / "Assets/Sim").rglob("*.cs")):
        text = _text(file)
        rules = re.search(rb"class (\w+)\s*:[^\n{]*\bISimulation\b", text)
        where = re.search(rb"namespace (Game\.Sim\.\w+)", text)
        if rules and where:
            said = [(b"Game.Sim.Pong", where[1]), (b"PongGame", rules[1])]
    boot = game / "Assets/Game/Boot.cs"
    view = re.search(rb"new (\w+View)\(", _text(boot)) if boot.is_file() else None
    return said + ([(b"PongView", view[1])] if view else [])


def _thrown_away(game, name):
    """Had the game this file once? Then somebody took it out on purpose."""
    return bool(_git(game, "log", "-1", "--format=%H", "--diff-filter=D", "--no-renames", "--", name))


def is_pong(game):
    """Is nothing of the template's own game changed yet?"""
    versions, files = _versions(fc.studio_root()), [Path(game) / PONG, Path(game) / "Assets/Game/PongView.cs"]
    return all(file.is_file() and _id(_text(file)) in versions.get(file.name, ()) for file in files)


def lacks(game):
    """The lines of OFFERS that a game has not. One whose file the template lacks too, or that the game has thrown away, is none."""
    game, template, found = Path(game), fc.studio_root() / TEMPLATE, []
    for offer in OFFERS:
        name, word = offer[:2]
        new = template / name
        if not new.is_file() or word.encode() not in new.read_bytes():
            continue
        its = game / name
        if not (word.encode() in its.read_bytes() if its.is_file() else _thrown_away(game, name)):
            found.append(offer)
    if (template / WORN[0]).is_file() and photos.wanted_by(game) and not _thrown_away(game, photos.IN_A_GAME):
        found.append(WORN)
    return found


def is_offer(req):
    choice = req.get("choice") if isinstance(req, dict) else None
    return isinstance(choice, dict) and choice.get("technique") == GIVES


def on_its_way(requests, tickets):
    """The offer that has not become part of the game yet: ("waits", its id) for the person's yes, ("comes", the ticket that builds it), or ("", "").
    requests: {id: what is in it}. tickets: {id: (its stage, has the person given it up)}. What they have given up is over."""
    for rid, req in sorted(requests.items()):
        if is_offer(req) and req.get("status") == "draft":
            return "waits", rid
        for tid in (req.get("tickets") or []) if is_offer(req) and req.get("status") == "approved" else ():
            if tid in tickets and tickets[tid][0] != "done" and not tickets[tid][1]:
                return "comes", tid
    return "", ""


def how_far(game):
    """`on_its_way`, out of the files of a game."""
    import request_schema
    import ticket
    heads = {tid: ticket.split_front_matter(text)[0] for tid, text in request_schema.read_tickets(game).items() if isinstance(text, str)}
    return on_its_way(request_schema.load_all(game)[0], {tid: (head.get("stage"), ticket.given_up(head)) for tid, head in heads.items()})


def to_offer(game, again=False):
    """What to ask the person about now: nothing while they have not answered the last time, or its ticket is not done.
    again: they want after all what they have said no to."""
    import request_schema
    if how_far(game)[0]:
        return []
    offered = {rid: req for rid, req in request_schema.load_all(game)[0].items() if is_offer(req)}
    known = set() if again else {name for req in offered.values() for name in req.get("gives") or []}
    return [offer for offer in lacks(game) if offer[0] not in known]


def _listed(words):
    return ", ".join(words[:-1]) + " and " + words[-1] if words[1:] else words[0]


def ask(game, again=False):
    """Write the request. Every word of it stands here, and no agent's. Returns its id, or None."""
    import request
    offers = to_offer(game, again)
    if not offers:
        print("Nothing to ask: the game has it all, or the person was asked about it already. When they want it after all: --again")
        return None
    title = (records.read_json(Path(game) / "game.json")[0] or {}).get("title") or Path(game).name
    what = _listed([offer[2] for offer in offers])
    looks, worn = any(offer[0] == LOOKS for offer in offers), offers == [WORN]
    rid = request.new_request(game, "The studio has photographs of real stone, wood and ground now. Shall %s wear them? Its rules and its colours stay as they are." % title if worn else
                              "%s began before every game had these things: %s. Shall it get them? %s" % (
                                  title, what, "Its rules stay, and its look until you choose another." if looks else "The rules and the look stay as they are."))
    if rid is None:
        return None
    path = Path(game) / "requests" / (rid + ".json")
    draft = records.read_json(path)[0]
    seen = [offer[3] for offer in offers]
    half = -(-len(seen) // 2)
    draft.update({
        "goal": "%s gets %s%s" % (title, "" if worn else "what every new game has: ", what), "topic": "uncatalogued", "gives": [offer[0] for offer in offers],
        "answers": [{"question": "Who asks for this?", "answer": "The studio offers it. " + (
            "You have switched the photographs on, and this game looks as real as it gets" if worn else "Every new game begins with these things")}],
        "choice": {"technique": GIVES, "engine_name": "the same as in every new game", "cost": "none",
                   "reason": ("What is of stone, wood and earth in it is painted until now. " if worn else
                              "Every new game begins with these. The studio puts them into yours and fits them to its colours and keys. ") + "It costs you nothing but the time "
                             "that the studio works on it, and you can play on meanwhile"},
        "needs_yes": "nothing",
        "ruled_out": [{"technique": "other rules, or another look that nobody has chosen", "reason": "how the game plays stays as it is, and what is drawn waits for your choice"}
                      if looks else {"technique": "another look or other rules", "reason": "what is drawn and how the game plays stays as it is"},
                      {"technique": "pictures from anywhere else", "reason": "these are free for every game, also for one that you sell"} if worn else
                      {"technique": "a second pause, or a second file for the best score", "reason": "what the game has of its own becomes one with this"}],
        "done_when": [{"outcome": "; ".join(some), "check": "godot-test", "evidence": "the boot tests of every game and of this one, and a picture"}
                      for some in (seen[:half], seen[half:]) if some] + [
                     {"outcome": "the rules are the same: every recorded game ends as before", "check": "sim-test",
                      "evidence": "each of them is played again and ends with the same number as before, and none is recorded anew"}]})
    records.write_atomic(path, records.request_bytes(draft))
    print("%s offers %s. The page shows it. Commit %s and the log." % (rid, what, path.name))
    return rid


def _places(root, game, pong):
    """(path in the game, path in the template) of each file that every game has."""
    template, apart = root / TEMPLATE, all((game / name).is_file() for name in GENERAL)
    for path in sorted(p for p in template.rglob("*") if p.is_file()):
        name = path.relative_to(template).as_posix()
        if {"bin", "obj", ".godot", ".studio", "__pycache__"} & set(name.split("/")):
            continue
        if name == "Assets/Art/.gdignore":
            if (game / "Assets/Art").is_dir() and any((game / "Assets/Art").rglob("*.import")):  # Godot would lose the pictures it has there
                continue
        elif any(name == one or name.endswith("/" + one) or one.endswith("/") and name.startswith(one) for one in ITS_OWN):
            continue
        if not pong and any(name.startswith(one) for one in PONGS):
            continue
        if apart and name in SPLIT and not pong:
            continue
        yield name, path


def lay(game):
    """Put into a game what every new game has. Returns {"new", "newer", "together", "marks", "own": [path in the game]},
    as "tests" the general tests that the game had changed: EveryGame.cs has them now as every game has them, and as "once" the lines of the game's own that
    speak to the kit as it was (ONCE)."""
    game, root = Path(game), fc.studio_root()
    versions, pong, told = _versions(root), is_pong(game), {key: [] for key in ("new", "newer", "together", "marks", "own", "tests", "once")}
    called, once = _called(game), [one for one in ONCE if _has(root / TEMPLATE, *one[:2]) and not _has(game, *one[:2])]

    def put(name, data):
        (game / name).parent.mkdir(parents=True, exist_ok=True)
        records.write_atomic(game / name, data)
    for name, path in _places(root, game, pong):
        its, new, ids = game / name, _text(path), versions.get(path.name, [])
        if not its.exists() and name.startswith("Assets/Game/") and path.suffix == ".cs":  # a sketch had some of them in another folder, and so has a game that took them from there
            for other in sorted((game / "Assets/Game").rglob(path.name)):
                if not (root / TEMPLATE / other.relative_to(game)).exists() and _base(root, ids, _text(other)) is not None:
                    its.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(other, its)
                    if other.with_name(other.name + ".uid").is_file():
                        os.replace(other.with_name(other.name + ".uid"), its.with_name(its.name + ".uid"))
                    break
        if not its.exists():
            if not _thrown_away(game, name) and (path.suffix != ".uid" or (game / name[:-4]).is_file()):
                put(name, new)
                told["new"].append(name)
            continue
        mine = _text(its)
        if mine == new or path.suffix == ".uid":  # a file keeps the name that Godot knows it by
            continue
        if name == FACTORY and _id(mine) not in ids and _asked(new) <= _asked(mine):
            continue
        base = None if _id(mine) in ids else _base(root, ids, mine)
        if _id(mine) in ids or name == RUNS:
            put(name, new)
            told["newer"].append(name)
            its_own = [one for one, _ in _members(mine) if one and one not in _names(base or mine) | _names(new)]
            told["tests"] += ["`%s`: %s" % (name, ", ".join(its_own))] if its_own else []
            continue
        if base is None or any(b"\0" in one for one in (mine, new)):  # letters and pictures are not put together line by line
            told["own"].append(name)
            continue
        for pongs, its_name in called:
            base, new = base.replace(pongs, its_name), new.replace(pongs, its_name)
        old = mine
        if name in SPLIT:
            every = {"Run": []} if name == PLAYER else {one: lines for one, lines in _members(
                _text(root / TEMPLATE / name.rsplit("/", 1)[0] / "EveryGame.cs")) if one}
            old, base, new, changed = _only_its_own(mine, base, new, every)
            told["tests"] += ["`%s`: %s" % (name, ", ".join(changed))] if changed else []
        text, twice = _together(old, base, new, name in SPLIT)
        if twice and name in GENERAL:  # it holds for every game, so the newest is right, and nobody has to choose
            lost = {one for place in _TWICE.finditer(text) for one in _names(place[1])}
            text, twice = _TWICE.sub(rb"\2", text), False
            told["tests"].append("`%s`: %s" % (name, ", ".join(sorted(lost)) or "single lines"))
        if text != mine:
            put(name, text)
            told["marks" if twice else "together"].append(name)
    ours = {name for name, _ in _places(root, game, pong)} - set(SPLIT)
    told["once"] = _said_as_once(game, once, ours)
    return told


def _has(top, name, word):
    return (top / name).is_file() and word in _text(top / name).decode("utf-8", "replace")


def _said_as_once(game, once, ours):
    """["`file`, line 87: what the newest kit wants to hear there"] of the game's own files. once: the lines of ONCE that are news for this game; ours: the files that every
    game has, which say it right."""
    found = []
    for file in sorted(one for top in ("Assets", "SimTests") for one in (game / top).rglob("*.cs")):
        name = file.relative_to(game).as_posix()
        if name in ours or {"bin", "obj"} & set(name.split("/")):
            continue
        text = _text(file).decode("utf-8", "replace")
        for _, _, says, now in once:
            at = [str(text.count("\n", 0, one.start()) + 1) for one in says.finditer(text)]
            found += ["`%s`, line %s: %s" % (name, _listed(at), now)] if at else []
    return found


def comes_with(game, fields):
    """Does the copy of the ticket with these fields begin with what every new game has? The ticket of a request that the person has said yes to,
    or the first real piece of a game: nobody has to be asked about a game that is still the template's own. There one older file is enough:
    its sketch was made with the newest ones, and would not build on it."""
    import request_schema
    import ticket
    game, rid = Path(game), fields.get("request_ref", "")
    if rid:
        req = request_schema.load_all(game)[0].get(rid)
        if is_offer(req):
            return req.get("status") == "approved"
    return is_first(game, fields) and is_pong(game) and any(  # the second reads all that git knows, which takes seconds: the page asks this again and again
        path.suffix != ".uid" and not ((game / name).is_file() and _text(game / name) == _text(path)) for name, path in _places(fc.studio_root(), game, True))


def is_first(game, fields):
    """Is the ticket with these fields the first piece of the real game: one that builds something, and no other was begun?"""
    import request_schema
    import ticket
    if fields.get("kind") in NO_PIECE:
        return False
    others = [ticket.split_front_matter(text)[0] for tid, text in request_schema.read_tickets(game).items() if isinstance(text, str) and tid != fields.get("id")]
    return not any(one.get("kind") not in NO_PIECE and one.get("stage") in ("building", "review", "qa", "done") for one in others)


def for_ticket(told, asked, whose, before):
    """The lines for the ticket's Evidence: what the tool has done, and what is left to whom. asked: a game that had much of its own already.
    whose: gives the role that may write a file. before: the commit that the copy was made from."""
    lines = ["The studio has laid into this copy what every new game has: %d files are new, %d are the newest now, %d are brought together with the game's own." % (
        len(told["new"]), len(told["newer"]), len(told["together"]) + len(told["marks"])),
        "What the game had before is seen with `git show %s:./<file>`." % before[:12]]
    for name in told["marks"]:
        lines.append("- `%s` has places between `<<<<<<< this game` and `>>>>>>> every new game`, for the %s: make one of the two. What the game does stays, and "
                     "what every game can do comes with it." % (name, whose(name)))
    for name in told["own"]:
        lines.append("- `%s` is wholly the game's own. The %s puts in by hand what `templates/godot-game/%s` has more." % (name, whose(name), name))
    lines += ["- %s. The %s changes it." % (one, whose(one.split("`")[1])) for one in told["once"]]
    if not asked:
        return lines
    return lines + [
        "- qa, first, and it cannot build before the builder has solved the marks: in `%s` the methods `Counters`, `StandIn`, `Script` and `Over`, and `Play` in "
        "`Assets/Tests/BootTest.cs`, speak of this game now. Its old player and its old tape stood in `SimTests/Measure.cs` and `%s`. The debug line is hidden until F3 "
        "now, so a test of the game that reads it presses that first, and one that looks for words of the template leaves the `EveryGame.cs` and `Kit/` out. "
        "`Tap` gives a game that stands still one tick, so a test in which no tick may come uses `Press`. What holds for every game is "
        "tested in the two `EveryGame.cs`, so no second test of it is written. `Script` has to give what `tests/tapes/sample.json` holds (seed 12345, 600 ticks). `tests/` stays as it is: the same hashes are the proof." % (PLAYER, RUNS),
        "- builder: the marks; the pause in the colours of the game (`Frame.Wear`); the sounds and the tune of the game through `Kit/Sounds.cs`, so that the volumes "
        "of the pause hold for them, and no second player of sounds; one best score, `Best`, and when the game kept one in a file of its own, the value reached goes "
        "over once; a pause or a key for the sound that the game had is taken out, for `Frame.cs` has both; the game's keys go through `InputSource` with a gamepad beside them; `Assets/ABOUT.txt` from the person's page, with the keys of this game; "
        "what each number does in plain words (the head of `Assets/Sim/Numbers.cs`); only when a game takes longer than a few minutes `Kept.On()` in the view, and a view that "
        "remembers something from tick to tick and does not stand on `Kit/Stage.cs` looks at the world in `Runner.Seen` too (the heads of `Kept.cs` and `SimRunner.cs`). A way of "
        "its own to go on that the game has stays the only one. "
        "The rules (`Assets/Sim`) and the look stay as they are.",
        "- at the end: Escape opens the pause and the game stands still, a gamepad steers, the best score is there after the next start, and every recorded game ends "
        "with its old hash."] + (["- the game had changed these general tests, and now has them as every game. qa looks whether something of the game's own is lost. %s." % (
            "; ".join(told["tests"]))] if told["tests"] else [])


def main(argv=None):
    ap = argparse.ArgumentParser(description="What every new game has, for a game that began earlier.")
    ap.add_argument("command", choices=("lacks", "ask"))
    ap.add_argument("--project-dir", required=True)
    ap.add_argument("--again", action="store_true", help="the person has said no to it before, and wants it after all")
    a = ap.parse_args(argv)
    game = Path(a.project_dir).resolve()
    if not (game / "game.json").is_file():
        sys.stderr.write("STOP this is no game of the studio: %s\n" % game)
        return 1
    if a.command == "ask":
        return 0 if ask(game, a.again) or not to_offer(game, a.again) else 1
    print("\n".join(offer[2] for offer in lacks(game)) or "Nothing: it has all that a new game begins with.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
