"""A first sketch of a game: something to play a quarter of an hour after the idea, before there is a plan.

Controls: C1 (its ticket says what is wanted), C12 (it is made in a copy of its own, and never lands), C16 (event log).
Principles: P4 (small steps), P5 (evidence: it is seen and measured before anybody plays it), P6 (the person decides with it in their hands).

  python tools/sketch.py new  --project-dir <game>     writes its ticket, in stage ready, with what is wanted. Commit it, then worktree.py create
  python tools/sketch.py town <the game in its copy>   in place of the dot and the stars a small town to go on from, before anything is written
  python tools/sketch.py try  <the game in its copy>   lets three stand-ins play the rules, and records a round
  python tools/sketch.py show --project-dir <game>     says which sketch is there to be played, which one is being made, and how one reads one whose copy is missing
  python tools/sketch.py idea --project-dir <game>     says what there is to go by while nobody has answered the first form about the game

A sketch is a small game that is whole from its beginning to its end and looks like the picture that the person has clicked. It only
shows what the game is to be: it has no tests, and never lands. The real game grows out of it (tools/grow.py).

`town` lays templates/town over the copy: streets, people who live by the hour, a house with a room that one goes into, a clock to set, a book with
a map. It is a whole game that runs. It is refused once one of the files that it would write over has been changed.

`new` is refused while the person's pages do not say yet what the game is, while a sketch is being made, and once a ticket of another kind
was begun: then the game itself is there to be played.

Who types an idea and goes away finds something all the same. Once the first form about a game has stood open for WAITED seconds, `new` makes
the sketch from the idea alone, and the designer draws the three pictures from it. That decides nothing: the form stays open, and nothing of
it comes onto the person's pages. `idea` prints their own words and what the form suggests, and ALONE is what they read beside both.

`try` builds the rules alone (Assets/Sim) with tools/sketch_runner, in .studio/sketch/ of the studio, and without Godot. When nothing in them has
changed it builds nothing. The stand-ins are the game's own, Assets/Sim/StandIn.cs, one class with three hands: 0 clumsy, 1 fair, 2 good. More
points are better. Each plays 20 rounds, and a round that goes on for five minutes of the game has no end. The first round of the fair one that
ended lies in .studio/round.json of the copy afterwards, with the moments after it and what begins the next, for `godot_run.py picture --tape`.
When all went well it says so in the log (ticket.tried): the rules stand then, and the plan can be begun from them while the sketch is drawn.
Exit 1 when the rules do not build, stop with an error or give no such round, or when that round, played again from its recording, goes another
way. What is odd about the numbers is said, and stops nothing.

`of(game_dir)` is the sketch of a game, the newest ticket of this kind in stage `done` whose copy is there:
{"ticket": "T-0001", "copy": Path to the game in the copy, "done": when, as the log has it, or ""}, or None.
`assumed(copy)`: what its builder had to choose because nobody has said it, out of Assets/ASSUMED.txt there, five sentences at most.
`numbers(copy)`: what the person has found with the sliders while they played it, each number with what it does, what it was and what it is to be.
`making(game_dir)` is the one that is being made: {"ticket": "T-0001", "stage": "building", "since": when its ticket was written, or ""}, or None.

Python stdlib only.
"""
import argparse
import hashlib
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402
import godot_run  # noqa: E402
import question  # noqa: E402
import running  # noqa: E402
import ticket as ticket_tool  # noqa: E402

BEGUN = ("building", "review", "qa")
TITLE = "A first sketch to play"
WANTED = ("- [ ] One can begin, win or lose, and begin again", "- [ ] It looks like the picture that the person has chosen",
          "- [ ] The keys are said on the screen", "- [ ] A round of the stand-in runs to its end",
          "- [ ] In a story: the great moment is its finest picture, with " + records.GREAT + " (Show, Sounds.Moment)")
NOT_WANTED = ("- Tests, saving and menus", "- More to see and to do than one round needs")
RUNNER = Path(__file__).resolve().parent / "sketch_runner"
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
ROUND = ".studio/round.json"  # in the copy
TO_READ = ("Assets/Sim/Sketch.cs", "Assets/Game/SketchView.cs", "Assets/ASSUMED.txt", "Assets/Talk.txt", "Assets/ABOUT.txt")  # what a plan is written from
HANDS = ("clumsy", "fair", "good")
BUILD_LIMIT, PLAY_LIMIT = 540, 60  # seconds. They take about ten and two. On a full computer 180 were too few, and an agent's command ends after 600 at most
SHOWN = 8  # errors of the compiler
WHAT = ("Hook", "Core loop")  # the headings of docs/concept.md that say what the game is
WAITED = 300  # seconds that the first form stands open before the idea alone has to do
ASSUMED, SENTENCES = "Assets/ASSUMED.txt", 5  # in the copy: what its builder had to choose, for nobody has said it. One sentence in each line
ALONE = "Made from your idea alone. Your answers are not in it yet."
STAND_IN = """Assets/Sim/StandIn.cs has to hold this, in the namespace Game.Sim:
  public static class StandIn
      void Play(ISimulation game, int tick, int hand, Rng chance, List<Command> doing)   puts into `doing` what this hand does now
      bool Over(ISimulation game)      bool Won(ISimulation game)      int Points(ISimulation game)      all four public static"""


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


def _last(game_dir, tid, kind, to=None):
    """The last event of this kind about a ticket, or {}."""
    return next((event for event in reversed(ticket_tool._told(game_dir)) if event.get("ticket") == tid and event.get("type") == kind
                 and (to is None or (event.get("data") or {}).get("to") == to)), {})


def _when(game_dir, tid, kind, to=None):
    """When that happened, as text, or ""."""
    return _last(game_dir, tid, kind, to).get("ts") or ""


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
            moved = _last(game_dir, tid, "ticket.moved", "done")
            return {"ticket": tid, "copy": copy, "done": moved.get("ts") or "", **({"older": True} if (moved.get("data") or {}).get("older_picture") is True else {})}
    return None


def assumed(copy):
    """What the builder of the sketch in this copy had to choose, a sentence each. The person reads them beside the sketch."""
    path = Path(copy) / ASSUMED
    try:
        lines = [records.one_line(line).lstrip("-*").strip() for line in records.read_text(path).splitlines()] if path.is_file() and not path.is_symlink() else []
    except OSError:
        return []
    return [line for line in lines if line][:SENTENCES]


def numbers(copy):
    """The numbers that the person wants to keep of those that they have tried in the sketch. The real game begins with them: they are their words about the
    sketch, as a wish is, and nobody has to decide about them."""
    import experiment  # here, and not above: that one has much to load, and only this needs it
    return (experiment.numbers_found(copy) or {"numbers": []})["numbers"]


def making(game_dir):
    return next(({"ticket": tid, "stage": stage, "since": _when(game_dir, tid, "ticket.created")}
                 for tid, stage in _sketches(game_dir) if stage in ("ready", *BEGUN)), None)


# --------------------------------------------------------------------------- the idea alone
def _forms(questions, slug):
    """The questions that ask what this game is, while its page does not say it, the oldest first."""
    places = ["docs/concept.md#" + heading for heading in WHAT]
    return sorted((q for q in questions if q["project"] == slug and any(f["into"] in places and not f["now"] for f in q["fields"])), key=lambda q: q["asked"])


def waits(questions, slug):
    """The form about what this game is that has stood open for so long that nobody seems to be there, or None."""
    return next((q for q in _forms(questions, slug) if q["state"] == question.OPEN and running.age(q["asked"]) >= WAITED), None)


def alone(questions, slug, made):
    """Was what was begun at this time made before the person had answered what their game is?"""
    forms = _forms(questions, slug)
    return bool(made) and any(q["asked"] <= made and (q["answered"] or not "" < q["closed"] <= made) for q in forms) and not any(q["answered"] and q["answered"] <= made for q in forms)


def made_alone(questions, game_dir, tid):
    """The same for the sketch with this ticket."""
    return alone(questions, ticket_tool.slug_of(game_dir), _when(game_dir, tid, "ticket.created"))


def liked(questions, slug):
    """The short name of the style that the person likes for this game, or "": the one among the studio's own examples that they clicked when they sent its idea, or that they have
    named in their own words, there or in an answer since (styles.named). It is a wish, no choice."""
    import styles
    import wish
    sent = {c["wish"] for q in questions if q["project"] == slug for f in q["fields"] for c in f["choices"] if c.get("wish")}
    there, name = styles.styles(), ""
    for its in (wish.everything().values() if sent else ()):
        if its["id"] in sent:
            clicked = its["about"].partition(" ")[2] if its["about"].startswith("style ") else ""
            name = clicked if clicked in there else styles.named(its.get("text", ""), name)
    for q in sorted((q for q in questions if q["project"] == slug and q.get("answered")), key=lambda q: q["answered"]):
        for f in q["fields"]:
            name = styles.named(q["answers"].get(f["id"], {}).get("words", ""), name)
    return name


def liked_in_words(name):
    """The same as a sentence for whoever draws, or asks."""
    import styles
    its = styles.styles()[name]
    said = "With their idea they have said that they like this style: %s (%s). " % (its["name"], name)
    if its["for"] == "deep":
        return said + "It is made for three dimensions only, so their game is in three dimensions from the start: the designer builds one scene, docs/drafts/scene.cs, and no " \
            "drawings, and this style comes first in it"
    return said + "%sIt comes first wherever it fits. Where it does not, say so to them in one sentence, and suggest the nearest that does" % (
        "It is made for two dimensions. " if its["for"] == "flat" else "")


def idea(game_dir):
    """Print the person's own words and what the first form suggests, for who draws or builds before there is an answer."""
    forms = _forms(question.everything().values(), ticket_tool.slug_of(game_dir))
    if not forms:
        print("There is no form about what this game is. What the person has said stands in docs/ of the game.")
        return 0
    form, told = forms[-1], [q for q in forms if q["answered"]]
    if told:
        print("The person has answered. This goes before everything that was assumed:")
        print("\n".join(line for q in told for line in question._said(q, q["answers"])))
        if form["state"] != question.OPEN:
            return 0
    asked = [f for f in form["fields"] if f["into"] and not f["into"].startswith("docs/kill-criteria.md")]
    words = list(dict.fromkeys(c["text"] for f in asked for c in f["choices"] if c["text"]))
    print("The questions below are still open. What is said above holds." if told else "Nobody has answered yet what this game is to be. Go by the idea alone.")
    print("\n".join(["Their own words, which go before everything else:", *("| " + line for text in words for line in text.splitlines())]) if words else
          "This form does not hold their own words: python tools/wish.py list --all")
    style = liked([form], ticket_tool.slug_of(game_dir))
    if style:
        print(liked_in_words(style) + ".")
    print("What the studio suggests where it has asked. It is no answer of theirs:")
    for f in asked:
        label = question._chosen(f, {"choice": f["suggest"]})
        stands = f["now"] or (label if label and not question._chosen(f, {"choice": f["suggest"]}, "text") else "")
        if stands:
            print("- %s %s" % (f["label"], records.one_line(stands)))
    print("What is still open then you choose, the plainest thing that fits their words. Write nothing of it on their pages. Say in your answer, in one "
          "sentence, what you have assumed." + ("" if told else " The person reads beside it: \"%s\"" % ALONE))
    return 0


# --------------------------------------------------------------------------- its ticket
def _said_what_it_is(game_dir):
    """Whether the person's pages say what the game is: the first pictures of it wait for the same (tools/whats_next.py)."""
    try:
        page = records.read_text(Path(game_dir) / "docs" / "concept.md")
    except (OSError, ValueError):
        return False
    return all(records.section_text(page, heading) for heading in WHAT)


def new(game_dir):
    """Write the ticket. Returns the exit code."""
    tickets = Path(game_dir) / "tickets"
    try:
        tickets.mkdir(exist_ok=True)
        with records.locked(tickets / "sketch"):  # two at once would both see that none is being made
            return _new(game_dir)
    except records.Busy as e:
        sys.stderr.write("STOP no sketch was begun: %s\n" % e)
        return 1


def _worn(game_dir):
    """What the ticket says of the style that the sketch wears from the start, because the person has asked for it (drafts.style_of): its builder has to know that before the first line."""
    import drafts
    import styles
    name, theirs = drafts.style_of(game_dir)
    return [] if not name else ["It wears this style from the start: %s (%s), which the person has %s. It lies in its copy as %s, and the kit does the rest%s" % (
        styles.styles()[name]["name"], name, "taken" if theirs else "asked for", styles.STYLE,
        ". It is made for three dimensions only, so the sketch is in three dimensions" if styles.styles()[name]["for"] == "deep" else "")]


def _new(game_dir):
    now, further = making(game_dir), [tid for tid, meta in _tickets(game_dir) if meta.get("kind") != ticket_tool.SKETCH_KIND
                                      and meta.get("stage", "").strip().lower() in (*BEGUN, "done")]
    wrong = (
        "docs/concept.md does not say yet what the game is (Hook and Core loop). The answers to the first questions go there first. Without an answer "
        "the idea alone will do once the form has stood open for five minutes." if not _said_what_it_is(game_dir) and not waits(
            question.everything().values(), ticket_tool.slug_of(game_dir)) else
        "%s is being made already, and there is one at a time." % now["ticket"] if now else
        "%s was begun already, so the game itself is further than a sketch of it." % further[-1] if further else None)
    if wrong:
        sys.stderr.write("STOP no sketch was begun: %s\n" % wrong)
        return 1
    tid = ticket_tool.new_ticket(game_dir, TITLE, kind=ticket_tool.SKETCH_KIND, acceptance=[*WANTED, *_worn(game_dir)], out_of_scope=NOT_WANTED)
    if ticket_tool.move_ticket(game_dir, tid, "ready"):
        return 1
    print("Commit it. Next:  python tools/worktree.py create --project-dir %s %s" % (fc.typed(Path(game_dir).resolve()), tid))
    return 0


def _read_in_git(game_dir, tid):
    """The lines that print the files of a sketch whose copy is not here, as it was last saved, or [] when git does not have it. In two trials the plan
    was cut without a look at the sketch, because `show` said that there is none."""
    import worktree as wt
    saved = (_last(game_dir, tid, "ticket.saved").get("data") or {}).get("commit")
    if not isinstance(saved, str) or not re.fullmatch(r"[0-9a-f]{40,64}", saved):
        return []
    try:
        where = wt.git(Path(game_dir), "rev-parse", "--path-format=absolute", "--show-toplevel", "--show-prefix").out.split("\n")
        names = wt.git(Path(game_dir), "ls-tree", "-r", "-z", "--name-only", saved, "--", *TO_READ, fine=None)
    except (wt.Stop, OSError):
        return []
    top, its = Path(where[0]), set(names.out.split("\0")) if names.code == 0 else set()
    own = "" if top == fc.studio_root().resolve() else " -C %s" % fc.typed(top)
    return ["  git%s show %s" % (own, fc._quoted("%s:%s%s" % (saved[:12], where[1], name))) for name in TO_READ if name in its]


def show(game_dir):
    there, now = of(game_dir), making(game_dir)
    if there:
        print("%s is there to be played: %s" % (there["ticket"], fc.typed(there["copy"])))
        found = numbers(there["copy"])
        if found:
            print("While they played it the person has found numbers that feel better. The real game begins with them, not with those in the rules of the sketch:")
            print("\n".join("- %s: %s, and not %s (%s)" % (n["name"], n["now"], n["was"], n["words"]) for n in found))
    if now:
        copy = copy_of(game_dir, now["ticket"])
        print("%s is being made, in stage %s%s" % (now["ticket"], now["stage"], ": " + fc.typed(copy) if copy else
              ". It has no copy here:  python tools/worktree.py create --project-dir %s %s" % (fc.typed(Path(game_dir).resolve()), now["ticket"])))
    gone = None if there or now else next((tid for tid, stage in _sketches(game_dir) if stage == "done"), None)
    if gone:
        lines = _read_in_git(game_dir, gone)
        print("\n".join(["%s, the sketch, was made and played, and its copy is not here. %s" % (
            gone, "These print its files as they were last saved:" if lines else
            "When another computer has carried it to GitHub, this brings it:  python tools/carry.py fetch --project-dir %s" % fc.typed(Path(game_dir).resolve())), *lines,
            "What you cannot read there, leave open, and say so."]))
    elif not there and not now:
        print("There is no sketch of this game.")
    return 0


# --------------------------------------------------------------------------- the stand-ins play it
class Wrong(Exception):
    """The rules cannot be played. The message says why."""


def _files(folder):
    """The rules, and what is said in the game (Assets/Talk.txt)."""
    return sorted(path for path in (*folder.rglob("*.cs"), folder.parent / "Talk.txt") if path.is_file())


def _built(rules, home):
    """Build the runner with these rules in `home`, when it does not lie there built from the same. Returns its program."""
    program, mark, made_of = home / "bin" / "Runner" / "debug" / "Runner.dll", home / "made-of.txt", hashlib.sha256()
    for path in (*_files(rules), *sorted(RUNNER.glob("Runner.*"))):
        made_of.update(("%s\0" % path).encode("utf-8", "surrogateescape") + hashlib.sha256(path.read_bytes()).digest())
    if program.is_file() and mark.is_file() and mark.read_text(encoding="utf-8") == made_of.hexdigest():
        return program
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        raise Wrong("dotnet was not found, and the rules cannot be built without it")
    mark.unlink(missing_ok=True)
    again = ["--no-restore"] if (home / "obj" / "Runner" / "project.assets.json").is_file() else []  # a third of the time
    ran = godot_run.run([dotnet, "build", RUNNER / "Runner.csproj", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false",
                         "--artifacts-path", home, *again, *fc.DOTNET_BUILD_ALONE], home, BUILD_LIMIT, also={"SKETCH_RULES": rules.as_posix()})
    if ran.code is None:
        raise Wrong("the rules were not built within %d minutes. The computer may be very busy: try it again" % (BUILD_LIMIT // 60))
    if ran.code:
        raise Wrong("the rules do not build:\n" + _errors(ran.out + "\n" + ran.err, rules))
    mark.write_text(made_of.hexdigest(), encoding="utf-8")
    return program


def _errors(said, rules):
    """The compiler's errors, one in each line, with the file as it is seen from the game."""
    found = []
    for file, line, words in re.findall(r"^\s*(.+?)\((\d+),\d+\): error (\w+: .*?)(?: \[[^\[\]]*\])?\r?$", said, re.M):
        ours = Path(file).name == "Runner.cs" and Path(file).parent.name == RUNNER.name
        found.append("  %s%s" % ("" if ours else "%s line %s: " % (_in_game(file, rules), line), words))
        if ours and STAND_IN not in found:
            found.insert(0, STAND_IN)
    found = list(dict.fromkeys(found))
    more = ["  and %d more" % (len(found) - SHOWN)] if len(found) > SHOWN else []
    return "\n".join(found[:SHOWN] + more) or said.strip()[-600:]


def _in_game(file, rules):
    try:
        return Path(file).resolve().relative_to(rules.parent.parent).as_posix()
    except (OSError, ValueError):
        return file


def town(game_dir):
    """Lay the small town over a sketch that nobody has written in yet. Returns the exit code."""
    game, ours = Path(game_dir).resolve(), TEMPLATES / "town" / "Assets"
    if not (game / "game.json").is_file() or not (game / "Assets" / "Sim").is_dir():
        sys.stderr.write("STOP %s is no game: give the folder that worktree.py create has named.\n" % game)
        return 1
    files = sorted(path.relative_to(ours) for path in ours.rglob("*") if path.is_file())

    def text(folder, name):  # git may have given it the line ends of this computer
        return (folder / name).read_bytes().replace(b"\r\n", b"\n") if (folder / name).is_file() else None
    first = [TEMPLATES / "sketch" / "Assets", TEMPLATES / "godot-game" / "Assets", ours]  # as it was there before anybody wrote in it
    written = [name.as_posix() for name in files if text(game / "Assets", name) not in (None, *(text(one, name) for one in first))]
    if written:
        sys.stderr.write("STOP somebody has written in Assets/%s already, and the town would take its place. Nothing was changed. Read the town instead: python tools/kit.py example\n" % ", Assets/".join(written))
        return 1
    for name in files:
        (game / "Assets" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ours / name, game / "Assets" / name)
    print("A small town lies in %s, a whole game already: %s. Put the person's own town, people, words and errands in the place of these." % (
        fc.typed(game), ", ".join("Assets/" + name.as_posix() for name in files)))
    return 0


def try_out(game_dir):
    """Let the stand-ins play. Returns the exit code."""
    game = Path(game_dir).resolve()
    rules, tape = game / "Assets" / "Sim", game / ROUND
    if not (game / "game.json").is_file() or not rules.is_dir():
        sys.stderr.write("STOP %s is no game: give the folder that worktree.py create has named.\n" % game)
        return 1
    slug, tid = fc.copy_of(str(game))
    home = fc._dot_studio() / "sketch" / ("%s-%s" % (slug, tid) if tid else game.name)
    try:
        home.mkdir(parents=True, exist_ok=True)
        tape.parent.mkdir(exist_ok=True)
        with records.locked(home / "build", BUILD_LIMIT):
            records._past_a_meeting(lambda: tape.unlink(missing_ok=True))  # an older one would show other rules
            program = _built(rules, home)
            ran = godot_run.run([shutil.which("dotnet") or "dotnet", program, tape], game, PLAY_LIMIT)
        rounds, stopped = _read(ran.out)
        if stopped:
            raise Wrong("the rules stopped in a round of the %s stand-in (round %s, tick %s): %s%s" % (
                HANDS[int(stopped[0])], stopped[1], stopped[2], stopped[3], "\n  " + _place(stopped[4], rules) if stopped[4] else ""))
        if ran.code is None:
            played = sum(map(len, rounds.values()))
            raise Wrong("60 rounds were not played within %d seconds. Something in the rules or in the stand-in is very slow, or never ends: it was "
                        "round %d of the %s one" % (PLAY_LIMIT, played % 20 + 1, HANDS[min(played // 20, 2)]))
        if ran.code or len(rounds) != 3:
            raise Wrong("the rules could not be played: %s" % ((ran.err or ran.out).strip()[-600:] or "exit code %s" % ran.code))
    except (Wrong, records.Busy, OSError) as e:
        sys.stderr.write("PROBLEM: %s\n" % e)
        return 1
    print(table(rounds))
    for one in odd(rounds, (game / godot_run.TALK).is_file()):
        print("LOOK AT THIS: %s" % one)
    if not tape.is_file():
        sys.stderr.write("PROBLEM: no round of the fair stand-in came to its end, so there is no recording\n")
        return 1
    if "replay no" in ran.out.splitlines():
        records._past_a_meeting(tape.unlink)  # a program may be looking for viruses in it
        sys.stderr.write("PROBLEM: the round of the fair one, played again from its recording, goes another way, so there is no recording. Something "
                         "changes the game besides the commands: StandIn may only read it, and the rules keep nothing in `static` and know no clock and no Random.\n")
        return 1
    if "again no" in ran.out.splitlines():
        print("LOOK AT THIS: after the end no new round begins, neither by the key of the stand-in nor by the command `again`.")
    if not assumed(game):
        print("LOOK AT THIS: %s is not there yet. The plan is begun now, and it goes by what stands there." % ASSUMED)
    if tid:  # the plan can be begun now, while the sketch is still being drawn: whats_next.py goes by this
        fc.emit("ticket.tried", "%s: its rules stand, and three stand-ins have played them" % tid, project=slug, actor=fc.current_role(), ticket=tid, control="C16")
    print("A round of the fair one is recorded: %s\nNext, look at it:  python tools/godot_run.py picture %s --tape %s" % tuple(map(fc.typed, (tape, game, tape))))
    return 0


def _read(said):
    """({hand: [(ticks or None, won, points)]}, what was said when the rules stopped or None) out of what the runner has printed."""
    rounds, stopped = {}, None
    for line in said.splitlines():
        one = re.fullmatch(r"round ([012]) (-?\d+) ([01]) (-?\d+)", line)
        if one:
            rounds.setdefault(int(one[1]), []).append((None if one[2] == "-1" else int(one[2]), one[3] == "1", int(one[4])))
        stopped = stopped or re.fullmatch(r"stopped ([012]) (\d+) (\d+) ([^\t]*)\t(.*)", line)
    return rounds, stopped and stopped.groups()


def _place(where, rules):
    file, _, line = where.rpartition("(")
    return "%s line %s" % (_in_game(file, rules), line.rstrip(")"))


def _spread(values):
    """The lowest, the middle and the highest."""
    values = sorted(values)
    return values[0], values[len(values) // 2], values[-1]


def table(rounds):
    out = ["%-9s %-7s %-32s %-6s %s" % ("stand-in", "ended", "seconds (short, middle, long)", "won", "points (low, middle, high)")]
    for hand, played in sorted(rounds.items()):
        ended = [one for one in played if one[0] is not None]
        long = "%5.1f %5.1f %5.1f" % _spread([one[0] / 60 for one in ended]) if ended else "-"
        points = "%d %d %d" % _spread([one[2] for one in ended]) if ended else "-"
        out.append("%-9s %-7s %-32s %-6s %s" % (HANDS[hand], "%d/%d" % (len(ended), len(played)), long, "%d/%d" % (sum(one[1] for one in ended), len(played)), points))
    return "\n".join(out)


def odd(rounds, tells=False):
    """What is wrong with a game that gives these numbers, in sentences. tells: in a game that tells a story it is right that nobody loses."""
    out, every = [], [one for played in rounds.values() for one in played]
    ended = [one for one in every if one[0] is not None]
    if len(ended) < len(every):
        out.append("%d of %d rounds had no end: they went on for five minutes of the game." % (len(every) - len(ended), len(every)))
    if ended and len({one[1] for one in ended}) == 1 and not (tells and ended[0][1]):
        out.append("Nobody ever loses, so nothing is at stake. Put the goal (Won) where the clumsy one misses it now and then." if ended[0][1] else
                   "Nobody ever wins, not even the good one.")
    clumsy, good = ((sum(one[1] for one in played), _spread([one[2] for one in played])[1])
                    for played in ([one if one[0] is not None else (None, False, one[2]) for one in rounds[hand]] for hand in (0, 2)))
    if good <= clumsy and (good[1] <= clumsy[1] or good[0] < clumsy[0] - 3):  # who plays for points may lose a round or three more
        out.append("The good one does not do better than the clumsy one (won %d and %d, points %d and %d), so skill does not count." % (
            good[0], clumsy[0], good[1], clumsy[1]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="A first sketch of a game, to play before there is a plan.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, about in (("new", "write its ticket"), ("show", "say which one is there, and which one is being made"),
                        ("idea", "say what there is to go by while nobody has answered what the game is")):
        sub.add_parser(name, help=about).add_argument("--project-dir", required=True, help="the game's own folder, never a copy")
    for name, about in (("try", "let three stand-ins play its rules, and record a round"), ("town", "begin with a small town in place of the dot and the stars")):
        sub.add_parser(name, help=about).add_argument("game_dir", metavar="copy", help="the game in the ticket's copy")
    a = ap.parse_args(argv)
    if a.cmd in ("try", "town"):
        return {"try": try_out, "town": town}[a.cmd](a.game_dir)
    wrong = ticket_tool.folder_problem(a.project_dir)
    if wrong:
        sys.stderr.write("STOP %s\n" % wrong)
        return 1
    return {"new": new, "show": show, "idea": idea}[a.cmd](a.project_dir)


if __name__ == "__main__":
    sys.exit(main())
