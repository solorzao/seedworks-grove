"""Make a whole pretend studio, so a person can see the full dashboard without a real game.

Controls: none of its own; it fills in what C16, C19, C25, C27 and C28 would leave behind.
Principle: P5 (everything leaves evidence) as demo data.

  python tools/demo_studio.py --out C:/temp/demo              three games in different states
  python tools/demo_studio.py --out C:/temp/demo --empty      a studio with no games
  python tools/demo_studio.py --out C:/temp/demo --hostile    and one game full of awkward text
  python tools/demo_studio.py --out C:/temp/demo --run held   how the studio that works by itself stands: at work when nothing is said (RUNS)

It prints what starts the dashboard on it, on a port of its own (PORT), so a real
dashboard that is open on 8788 is never taken for the pretend one. The games:

  block-drop    half way: marks on the map, a request in every status, tickets in every
                stage, two builders at work, a night of work, one agent that was cut off, experiments,
                a gate waiting for you, checks with one failure, a question in every state,
                wishes that wait and that were taken up, a picture and a film of the game
  rally         just made: nothing decided yet, and the first questions about it wait for you, and three pictures of how it may look
  bee-before-rain   its first sketch is there: a film, and the button that opens its window (the pretend one is the game of the template)
  kite-post     its first sketch is being made, and the picture of how it is to look is chosen
  lantern-maze  its game-map.json is broken on purpose

--out must be a new or empty folder. Everything is written inside it: its own studio.json,
its own copy of templates/ and catalog/game-map.json, its own log files. The real log, the
real studio.json and the real games are never touched: while it runs, STUDIO_ROOT, STUDIO_EVENTS
and STUDIO_TRACE point into --out.

The games, marks, requests, tickets, gates, questions and wishes are made by the studio's own tools
and functions. Seven things are written by hand, because making them for real needs dotnet, Godot or
Claude Code: the experiment records (with numbers nobody measured), the check results, who worked
when, the title of each game's window, the picture of a game, that a first sketch is done, and how the run stands. At the end the log's times are
spread over the last two days, so the page has a history to show. Nobody writes into it any more, so a quarter of
an hour later the page has not heard from the builders either.

Python stdlib only.
"""
import argparse
import contextlib
import datetime
import io
import json
import os
import re
import shlex
import shutil
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drafts  # noqa: E402
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import experiment_schema  # noqa: E402
import game_map  # noqa: E402
import godot_run  # noqa: E402
import new_game  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import request as request_tool  # noqa: E402
import running  # noqa: E402
import sketch  # noqa: E402
import studio_events  # noqa: E402
import ticket  # noqa: E402
import wish  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PORT = 8791
SESSION = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", *factory_common.OTHER_AGENTS)  # by these a tool knows that an agent started it
RUNS = ("working", "resting", "held", "asking", "failed", "silent", "none")
BASELINE = {"fall_speed": 250, "piece_speed": 1200, "speed_per_row": 60, "top_fall_speed": 700}
HOSTILE = "<script>document.title='owned'</script><img src=x onerror=\"document.title='owned'\"> \"double\" 'single' & \u202egnp.exe"
SKETCH = "A first sketch to play"
LONG = "Donaudampfschifffahrtsgesellschaft" * 40
RALLY = """Two people sit at one keyboard and hit a ball back and forth. My daughter and I did that on the kitchen table when it rained.

It should be quick to begin: one key, and the ball is in the air. The longer it goes back and forth, the faster it gets.
At some point one of us laughs and misses.
- No points for power, only for staying in.
- The wall in the middle moves a little, and it is on nobody's side.

It should feel like a rainy afternoon, not like a contest."""


def _say_nothing(fn, *args, **kwargs):
    """Run a tool's function without its printed lines; stop with its own words when it refuses."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = fn(*args, **kwargs)
    if result == 1 or result is None:
        raise SystemExit("demo_studio: %s refused: %s" % (fn.__name__, err.getvalue().strip()))
    return result


def _game(root, slug, title):
    """A new game. The title of its window is what Godot writes last (tools/godot_run.py setup): no request can be made without it."""
    game = _say_nothing(new_game.scaffold, slug, title, root / "games", root=root)
    path, written = game / "project.godot", title.replace("\\", "\\\\").replace('"', '\\"')
    text = re.sub(r'(?m)^config/name=".*"$', lambda _: 'config/name="%s"' % written, path.read_text(encoding="utf-8"))
    path.write_text(text, encoding="utf-8", newline="\n")
    return game


def _event(kind, summary, slug, actor, **more):
    studio_events.emit(kind, summary, project=slug, actor=actor, **more)


def _put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(records.request_bytes(value))


# --------------------------------------------------------------------------- pieces
def _request(game, ask, part=None, **fields):
    """A draft. With fields it is filled in the way the refine-request skill would."""
    rid = _say_nothing(request_tool.new_request, game, ask, part)
    if fields:
        path = game / "requests" / (rid + ".json")
        _put(path, dict(json.loads(path.read_text(encoding="utf-8")), **fields))
    return rid


def _lighting(goal):
    return dict(
        goal=goal, topic="lighting",
        answers=[{"question": "During play, do any lights move?", "answer": "No, they can stay where they are."},
                 {"question": "Should it feel bright or gloomy?", "answer": "Bright, like a toy shop."}],
        choice={"technique": "realtime-lights", "engine_name": "OmniLight3D with ShadowEnabled",
                "reason": "The level is created by code, so there is nothing to bake.", "cost": "medium"},
        ruled_out=[{"technique": "baked-gi", "reason": "Nothing is in the scene file to bake."}],
        done_when=[{"outcome": "The falling piece stands out from the pile behind it.", "check": "human",
                    "evidence": "Playtest note with screenshots."},
                   {"outcome": "At most two realtime lights exist.", "check": "godot-test",
                    "evidence": "LightBudgetTests.AtMostTwoRealtimeLights"}])


def _experiment(eid, status, question, variants, table, **fields):
    """An experiment record as `experiment.py` would store it, with made-up averages."""
    exp = {"id": eid, "status": status, "question": question, "request_ref": None, "baseline": dict(BASELINE),
           "counters": ["rounds", "rows", "ticks"],
           "variants": [{"id": v, "values": values, "tests": tests} for v, values, tests in variants],
           "fixed": {"seeds": list(range(1, 21)), "ticks": 3600},
           "measures": [{"name": "rows_per_round", "kind": "ratio", "of": ["rows", "rounds"]},
                        {"name": "steps_per_round", "kind": "ratio", "of": ["ticks", "rounds"]}],
           "results": None, "shortlist": [], "decision": None, "ticket": None, "applied": None}
    exp["approved_plan"] = None if status == "draft" else experiment_schema.plan_digest(exp)
    if table:
        rows = [{"variant": v, "values": experiment_schema.full_values(exp, v),
                 "measures": {"rows_per_round": rows_, "steps_per_round": steps}} for v, rows_, steps in table]
        exp["results"] = {"rows": rows, "plan": exp["approved_plan"], "digest": experiment_schema.rows_digest(rows)}
    exp.update(fields)
    return exp


def _checks(slug, run, **changed):
    """One run of checks.py as the log would show it: every control passes but the ones named."""
    said = {"C7": ("pass", "static gate", "build clean; lint clean (9 Sim files); game.json valid"),
            "C8": ("pass", "boot smoke", "all 34 tests passed; smoke 600 ticks ok; not started in Godot"),
            "C9": ("pass", "determinism", "1 tape(s) x2 processes identical and match expected.json"),
            "C25": ("pass", "request contract", "3 catalog topics valid; 5 requests valid"),
            "C27": ("pass", "experiment contract", "3 experiments valid (1 ran, 1 decided, 1 abandoned)"),
            "C28": ("pass", "map contract", "23 parts (5 needed, 2 not needed, 16 to decide); 3 marked done")}
    for control, (status, name, detail) in said.items():
        if control in changed:
            status, detail = changed[control]
        summary = "%s skipped: %s" % (control, detail) if status == "skipped" else \
            "%s %s %s: %s" % (control, name, status, detail)
        _event("check.run", summary, slug, "system", control=control, status=status, data={"run": run})


def _gate(slug, gate, decision=None, note=""):
    if decision is None:
        _event("gate.requested", "%s gate requested" % gate, slug, "producer", control="C19", status="waiting",
               data={"gate": gate})
    else:
        _event("gate.decided", "%s: %s" % (gate, decision), slug, "human", control="C19",
               data={"gate": gate, "decision": decision, "note": note})


def _agents(slug, session, *said):
    """Agents of one session at work, as hooks/emit_event.py writes it down: (number, role, ticket, what it says) for each
    line, "start" and "stop" among them. Only its calls name the game and the ticket."""
    for number, role, tid, word in said:
        who = {"session_id": session, "agent_id": "demo-agent-%d" % number, "agent_type": role}
        if word == "start":
            _event("agent.started", "SubagentStart", "studio", role, data=dict(who, hook_event="SubagentStart"))
        elif word == "stop":
            _event("agent.stopped", "SubagentStop", slug, role, ticket=tid, data=dict(who, hook_event="SubagentStop"))
        else:
            _event("tool.used", word, slug, role, ticket=tid, data=dict(who, tool_name=word.split()[0]))


def _choices(*some):
    return [{"id": cid, "label": label, "means": means} for cid, label, means in some]


def _questions(game, blocked):
    """One that is closed, one that was answered, and an open one with two texts and several fields, a suggestion for each that needs an answer. blocked: the ticket that waits for it."""
    slug = game.name
    old = question.ask(slug, {
        "title": "Shall it be built like this?", "text": "Seven small steps, one after the other. After the fourth you can play a round.",
        "fields": [{"id": "plan", "label": "The plan", "words": "may",
                    "choices": _choices(("yes", "Yes, build it", "The studio begins at once"), ("change", "Change something", "Say below what"))}],
        "about": [slug + " plan"], "then": "On yes: commit the plan, then build. On change: change the plan and ask again."})
    question.answer(old, {"plan": {"choice": "yes", "words": "But show the next piece early on."}})
    question.close(old, "The seven steps are being built, and the next piece is shown from the second one on.")
    said = question.ask(slug, {
        "title": "What happens when the pile reaches the top?", "text": "The round is over then. The game has to say so somehow.",
        "fields": [{"id": "end", "label": "What do you see?", "suggest": "count", "words": "may",
                    "choices": _choices(("count", "The rows you filled", "And a key to begin again"),
                                        ("again", "Nothing", "The next round begins at once"))}],
        "about": [slug + " T-0007"], "then": "Write the choice into the acceptance of T-0007."})
    question.answer(said, {"end": {"choice": "count", "words": "And the best one so far."}})
    question.ask(slug, {
        "title": "How shall the rows be counted?",
        "text": "The next step counts the rows that you fill. **Two things** in it only you can say.\n\n## What is there already\n"
                "- A full row disappears.\n- The next piece is shown.",
        "fields": [{"id": "many", "label": "What are several rows at once worth?", "help": "Four rows at once are hard to do.", "suggest": "more",
                    "choices": _choices(("same", "One point each", "Easy to understand"),
                                        ("more", "More than one by one", "It pays to wait for the long piece"))},
                   {"id": "where", "label": "Where do the points stand?", "suggest": "beside", "words": "may",
                    "choices": _choices(("beside", "Beside the pile", ""), ("above", "Above the pile", ""),
                                        ("end", "Only at the end of a round", "Nothing distracts you"))},
                   {"id": "name", "label": "What shall the points be called?", "help": "The word in front of the number.", "suggest": "rows", "words": "may",
                    "choices": _choices(("rows", "Rows", "They count what you filled"), ("points", "Points", ""))},
                   {"id": "more", "label": "Anything else about it?", "must": False, "words": "may"}],
        "show": ["docs/concept.md", "tickets/%s.md" % blocked], "play": "game", "about": ["%s %s" % (slug, blocked)],
        "then": "Write the answers into the acceptance of %s, then build it." % blocked}, game)


def _first_questions(game):
    """What a new game begins with: the wish that it was made of, and many fields, most of them in the person's own words."""
    told = wish.make("studio", RALLY, "new-game", "Rally")
    wish.take(told, "Your game is there. The first questions about it wait for you.")
    slug, choices = game.name, _choices(("yours", "Your own words, as you sent them", "They stand on the page of your game exactly like this"),
                                        ("short", "Two people, one ball, and the wall is on nobody's side.", "The same in one sentence"))
    choices[0]["wish"] = told
    question.ask(slug, {
        "title": "Your game in your own words", "text": "One line for each is enough. The last one is your first decision: whether the studio begins.",
        "fields": [{"id": "idea", "label": "What is it, for somebody who has never heard of it?", "suggest": "yours", "words": "may",
                    "into": "docs/concept.md#Hook", "choices": choices},
                   {"id": "loop", "label": "What do you do again and again?", "help": "Three to five steps, each something that you do or see.",
                    "into": "docs/concept.md#Core loop"},
                   {"id": "end", "label": "How does a round end?", "suggest": "lose", "words": "may", "into": "docs/design.md#Mechanics",
                    "choices": _choices(("lose", "You lose at some point", "The next round is the chance to do better"),
                                        ("win", "You can win", "There is a last thing to reach"), ("time", "The time is up", ""))},
                   {"id": "keys", "label": "What do you play it with?", "suggest": "keys",
                    "choices": _choices(("keys", "Keyboard", ""), ("mouse", "Mouse", ""), ("pad", "Controller", "You need one at hand to try it"))},
                   {"id": "size", "label": "How much time may it take until you can play it all?", "words": "must", "into": "docs/concept.md#Scope"},
                   {"id": "not", "label": "What will it not have?", "must": False, "words": "may"},
                   {"id": "stop", "label": "By what do you notice that it is no fun?", "help": "Then we stop, and nobody is angry.",
                    "into": "docs/kill-criteria.md#Fun test"},
                   {"id": "begin", "label": "Shall the studio begin with this game?", "gate": "concept", "suggest": "yes",
                    "choices": [{"id": "yes", "label": "Yes, begin", "decides": "approve"}, {"id": "no", "label": "Not yet"}]}],
        "about": [slug + " concept"], "then": "python tools/question.py write puts them on the pages of the game. Then comes the plan."}, game)


def _look(game):
    """Three small pictures of how it may look, and the question which one it is to be."""
    def draw(name, ground, line, paddles, ball, light, more=""):
        path = game / drafts.FOLDER / (name + ".svg")
        path.parent.mkdir(exist_ok=True)
        path.write_text('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" font-family="system-ui, sans-serif">
<rect width="960" height="540" fill="%s"/>%s
<path d="M60 60H900M60 480H900" stroke="%s" stroke-width="10" stroke-linecap="round"/>
<path d="M480 84V456" stroke="%s" stroke-width="6" stroke-dasharray="4 26" stroke-linecap="round"/>
<rect x="92" y="150" width="30" height="132" rx="15" fill="%s"/><rect x="838" y="262" width="30" height="132" rx="15" fill="%s"/>
<circle cx="640" cy="240" r="46" fill="%s" opacity=".3"/><circle cx="596" cy="262" r="20" fill="%s" opacity=".35"/><circle cx="640" cy="240" r="22" fill="%s"/>
<text x="480" y="44" text-anchor="middle" font-size="30" font-weight="700" fill="%s">14 in a row</text>
</svg>
''' % (ground, more, line, line, *paddles, light, ball, ball, line), encoding="utf-8", newline="\n")
    draw("a", "#fbf0d9", "#3b3a5a", ("#e4572e", "#2e86ab"), "#f3a712", "#f3a712",
         '<circle cx="250" cy="420" r="150" fill="#f3dfb4"/><circle cx="760" cy="120" r="110" fill="#f3dfb4"/>')
    draw("b", "#101433", "#8fa2ff", ("#ff5fa2", "#3df0d0"), "#ffffff", "#8fa2ff",
         '<g fill="#8fa2ff" opacity=".6"><circle cx="210" cy="130" r="3"/><circle cx="330" cy="390" r="4"/><circle cx="720" cy="420" r="3"/><circle cx="800" cy="140" r="4"/></g>')
    draw("c", "#2f7d4f", "#f4fff2", ("#f4fff2", "#ffd23f"), "#d9f04a", "#1d5a36",
         '<path d="M0 0H160V540H0ZM320 0H480V540H320ZM640 0H800V540H640Z" fill="#358a58"/>')
    looks = _choices(("a", "Cut out of paper", "Warm paper, plain shapes, and each of you has a colour"),
                     ("b", "Lights in the dark", "A dark room in which only the ball and the two of you glow"),
                     ("c", "On the lawn", "Seen from above: mown grass, white lines and a yellow ball"), ("none", "None of these", "Say below what should be different"))
    for look in looks[:3]:
        look["picture"] = "%s/%s.svg" % (drafts.FOLDER, look["id"])
    question.ask(game.name, {
        "title": "How shall your game look?", "text": "Three pictures of a game that is not there yet. The rules are the same in each.",
        "fields": [{"id": "look", "label": "Which one is it?", "suggest": "b", "words": "may", "into": question.LOOK, "choices": looks}],
        "about": [game.name + " look"], "then": "python tools/question.py write puts it on the page of the game. Then close it."}, game)


def _wishes():
    """Two that were taken up, and two that wait."""
    wish.take(wish.make("block-drop", "The music is missing. Can there be some?"), "Music belongs to the third stage. It is noted for then.")
    wish.take(wish.make("block-drop", "Good, but I often turned the piece the wrong way round.", "played"),
              "You can turn it both ways soon: there is a question about the keys.")
    wish.make("block-drop", "Can the pieces have the colours of my kids' real blocks?\nRed, yellow and a very light blue.")
    wish.make("studio", "You run a lighthouse. Ships come out of fog, and you turn the light so that they find the way.", "new-game", "Lighthouse")


def _picture(game):
    """A small picture and a film of the game as tools/godot_run.py would take them: a well, a pile and a piece that falls. The film
    ends in the picture."""
    def moment(piece, down, pile):
        """What is seen when the piece has come so far down: one text for each row."""
        rows = [list(row) for row in pile]
        for y, x in piece:
            rows[y + down][x] = "b" if piece is first else "t"
        return ["".join(row) for row in rows]
    first, second = ((0, 8), (1, 8), (1, 9)), ((0, 4), (0, 5), (1, 3), (1, 4))
    pile = [".........."] * 5 + ["l.........", "lyy.g.....", "lyyggrrrrb"]
    moments = [moment(first, down, pile) for down in range(6) for _ in range(6)]
    _film(game, moments + [moment(second, down, moments[-1]) for down in (0, 1) for _ in range(7)])


def _film(game, moments):
    """Moments of a game, each a list of rows of letters, as its film, and the last one as its picture."""
    across = godot_run.FILM_ACROSS
    film = ["".join(row) for n in range(0, len(moments), across) for row in zip(*moments[n:n + across])]
    path = game / godot_run.LOOK
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(_png(moments[-1]))
    (game / godot_run.FILM).write_bytes(godot_run.as_film(_png(film), len(moments)))


def _png(cells):
    """Rows of letters as a PNG, a small square for each letter."""
    colour = {".": (24, 28, 44), "t": (120, 220, 232), "l": (232, 150, 80), "y": (240, 208, 90), "g": (120, 200, 120),
              "r": (220, 96, 96), "b": (110, 140, 230)}
    big = 24
    lines = b"".join((b"\0" + b"".join(bytes(colour[c]) * (big - 2) + b"\x0c\x0e\x18" * 2 for c in row)) * (big - 2)
                     + (b"\0" + b"\x0c\x0e\x18" * big * len(row)) * 2 for row in cells)
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))  # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", big * len(cells[0]), big * len(cells), 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(lines)) + chunk(b"IEND", b""))


def _bee(root):
    """A game whose first sketch is there. What needs Godot and git is written by hand: the copy, its picture and film, and that it is done."""
    slug, title = "bee-before-rain", "Bee Before Rain"
    game = _game(root, slug, title)
    tid = _sketch(game, "ready", "building", "review")
    copy = game.parent / ".worktrees" / ("%s-%s" % (slug, tid)) / "games" / slug
    shutil.copytree(game, copy)
    way = [(1, 6), (2, 5), (3, 4), (4, 4), (5, 5), (6, 6), (7, 5), (8, 4), (9, 3), (10, 3), (11, 4), (12, 5), (13, 6), (13, 6)]
    flowers, moments = (4, 9, 13), []
    for n, (x, y) in enumerate(way):
        rows = [["."] * 16 for _ in range(7)] + [["g"] * 16] * 2
        for flower in flowers:
            rows[6][flower] = "." if way.index((x, y)) and x > flower else "r"
        for drop in range(n):
            rows[(drop * 3 + n) % 6][(drop * 5) % 16] = "t"
        rows[y][x] = "y"
        moments += [["".join(row) for row in rows]] * 3
    _film(copy, moments)
    (copy / sketch.ASSUMED).write_text("A round ends after a minute, for nobody has said how it ends.\nEvery flower gives the same honey.\n", encoding="utf-8", newline="\n")
    path = game / "tickets" / (tid + ".md")
    path.write_text(records.set_front_matter(records.read_text(path), "stage", "done"), encoding="utf-8", newline="\n")
    _event("ticket.moved", "%s: review -> done" % tid, slug, "producer", ticket=tid, data={"title": SKETCH, "from": "review", "to": "done"})


def _kite(root):
    """A game that has nothing yet but the picture that was chosen. `_at_work` begins its sketch."""
    game = _game(root, "kite-post", "Kite Post")
    path = game / drafts.FOLDER / "a.svg"
    path.parent.mkdir(exist_ok=True)
    path.write_text('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">
<rect width="960" height="540" fill="#bfe3f2"/><circle cx="800" cy="110" r="52" fill="#fff3c4"/>
<path d="M0 430Q240 330 480 420T960 390V540H0Z" fill="#7fb069"/><path d="M0 490Q300 420 620 480T960 470V540H0Z" fill="#5b8c4a"/>
<path d="M250 440Q380 400 470 220" fill="none" stroke="#3b3a5a" stroke-width="3"/><path d="M470 220L520 110L600 170L540 260Z" fill="#e4572e"/>
<rect x="452" y="222" width="46" height="30" rx="4" fill="#ffffff" stroke="#3b3a5a" stroke-width="3"/><circle cx="250" cy="430" r="18" fill="#3b3a5a"/>
</svg>
''', encoding="utf-8", newline="\n")
    page = game / question.LOOK.split("#")[0]
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace("## Look\n", "## Look\n\nPaper in the wind\n\nThe picture: %s/a.svg\n" % drafts.FOLDER, 1), encoding="utf-8", newline="\n")
    return game


def _sketch(game, *stages):
    tid = ticket.new_ticket(game, SKETCH, kind=ticket.SKETCH_KIND, acceptance=["- [ ] A round can be played from its beginning to its end."], out_of_scope=["- It is no part of the game."])
    for stage in stages:
        _say_nothing(ticket.move_ticket, game, tid, stage)
    return tid


def _run(kind, now):
    """How the studio that works by itself stands. No bell waits here that could renew its sign, so it rests for a minute only."""
    if kind == "none":
        return
    at = lambda **ago: (now - datetime.timedelta(**ago)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")  # noqa: E731
    state = {"held": "resting", "silent": "working"}.get(kind, kind)
    why = {"asking": "May I run this command: git status", "failed": "The usage limit is reached. It is lifted at 6 pm."}.get(kind, "")
    running.note(session="demo", since=at(hours=5), at=at(hours=2) if kind == "silent" else at(), state=state, here=False, why=why,
                 asked=[{"agent": "", "why": why}], helpers=0, left=[], bell={"at": at(), "pid": 0} if state == "resting" else {}, rung={}, nudged=0)
    if kind == "held":
        running.pause()


# --------------------------------------------------------------------------- the games
def _block_drop(root):
    slug = "block-drop"
    game = _game(root, slug, "Block Drop")
    mark = lambda part, word, reason=None: _say_nothing(game_map.mark, game, part, word, reason)  # noqa: E731
    for part in ("idea", "core-loop", "win-lose-score"):
        mark(part, "needed")
    mark("kill-criteria", "not-needed", "It is a weekend toy for my kids. If it is no fun we stop.")
    for part in ("idea", "core-loop", "win-lose-score"):
        _say_nothing(game_map.done, game, part)
    _gate(slug, "concept")
    _gate(slug, "concept", "approve", "Small enough to finish.")
    _checks(slug, "demo-run-1", C9=("skipped", "dotnet was not found"))
    for part in ("controls", "core-loop-playable"):
        mark(part, "needed")
    mark("accessibility-basics", "not-needed", "Later, if anybody outside the family plays it.")

    rejected = _request(game, "make it multiplayer")
    _say_nothing(request_tool.reject, game, rejected)
    first = _request(game, "better lighting", "core-loop-playable", **_lighting("The play area is easy to read."))
    _say_nothing(request_tool.approve, game, first)
    second = _request(game, "better lighting, but the pile should stay dark", "core-loop-playable",
                      **dict(_lighting("The piece is bright and the pile is quiet."), supersedes=first))
    _say_nothing(request_tool.approve, game, second)

    ready = {"acceptance": ["- [ ] It works when I try it."], "out_of_scope": ["- Anything else."]}
    for title, stages, part in (
            ("Move the piece left and right", ("ready", "building"), "controls"),
            ("Turn the piece", ("ready", "building"), "controls"),
            ("Clear a full row", ("ready", "building", "review"), "core-loop-playable"),
            ("Drop the piece at once when the down key is held", ("ready", "building", "review", "qa"), "controls"),
            ("Show the next piece", ("ready", "building", "review", "qa", "done"), "core-loop-playable"),
            ("Pile the pieces up", ("ready", "building", "review", "qa", "done"), "core-loop-playable"),
            ("Count the rows", ("ready",), "core-loop-playable")):
        tid = ticket.new_ticket(game, title, part=part, **ready)
        for stage in stages:
            _say_nothing(ticket.move_ticket, game, tid, stage)
    _checks(slug, "demo-run-2", C8=("fail", "1 of 34 tests failed: ScoreTests.FullRowScoresOne"))
    _checks(slug, "demo-run-3")

    speeds = [("a", {"fall_speed": 200}, "Slower start: is there time to think?"),
              ("b", {"fall_speed": 200, "speed_per_row": 30}, "Slower start and slower build-up.")]
    chosen = _experiment("E-0001", "decided", "How far should the piece jump when I tap a key?",
                         [("a", {"piece_speed": 900}, "Smaller steps.")],
                         [("current", 9.67, 312.4), ("a", 11.05, 340.9)],
                         shortlist=["a"], decision={"choice": "none", "reason": "Both felt the same to me."})
    _put(game / "experiments" / "E-0001.json", chosen)
    _put(game / "experiments" / "E-0002.json",
         _experiment("E-0002", "abandoned", "Is the computer player too good?", [], None,
                     abandon_reason="There is no computer player any more."))
    _put(game / "experiments" / "E-0003.json",
         _experiment("E-0003", "ran", "How fast should the pieces fall?", speeds,
                     [("current", 9.67, 312.4), ("a", 28.0, 655.25), ("b", 23.0, 710.8)], shortlist=["a", "b"]))
    _put(game / "experiments" / "E-0004.json",
         _experiment("E-0004", "draft", "Should the pieces fall faster with every row?",
                     [("a", {"speed_per_row": 30}, "A gentle climb."),
                      ("b", {"speed_per_row": 90, "top_fall_speed": 900}, "A steep one, for short rounds.")], None))
    for kind, said, more in (("ran", "E-0001: ran 1 variant over 20 seeds", {}), ("decided", "E-0001: decided none", {"choice": "none"}),
                             ("abandoned", "E-0002 abandoned: There is no computer player any more.", {}),
                             ("ran", "E-0003: ran 2 variants over 20 seeds", {}),
                             ("created", "E-0004: Should the pieces fall faster with every row?", {})):
        _event("experiment.%s" % kind, said, slug, "builder" if kind in ("ran", "created") else "human", data=dict(more, experiment=said[:6]))

    _request(game, "make the menu nicer")  # a draft nobody has filled in yet
    _request(game, "the falling piece should be easier to see, I keep losing it in front of the pile",
             "core-loop-playable", **_lighting("You can always see where the piece is."))
    _request(game, "the pile may be brighter after all, but never as bright as the piece", "core-loop-playable",  # three that are ready stand on one card
             **dict(_lighting("The pile is bright enough to read, and the piece still stands out."), supersedes=second))
    _request(game, "A warm lamp over the play area. It may glow a little when a row is full. Nothing else may move.",
             **_lighting("The play area looks warm, and a full row makes the lamp glow for a moment."))
    brief = game / "docs" / "gates" / "slice-brief.md"
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_text("# Gate brief: slice\n\n## What to play\nOne round. Fill one row. Lose on purpose.\n\n"
                     "## Known problems\n- The pile and the piece are hard to tell apart.\n"
                     "- C9 was skipped once this week.\n\n## No check says whether it is fun\nYou do.\n",
                     encoding="utf-8", newline="\n")
    _event("bug.reported", "The piece sticks to the left wall", slug, "qa", status="fail")
    _agents(slug, "demo", (1, "tech-lead", None, "start"), (1, "tech-lead", None, "Read T-0005.md"), (1, "tech-lead", None, "stop"))
    _gate(slug, "slice")
    _questions(game, tid)
    _picture(game)
    return game


def _at_work(kite):
    """The builders, as the last thing that happens: an agent of which nothing was heard for a while looks different, and a sketch is made in minutes.
    Before them the one that was cut off."""
    _agents("block-drop", "demo-closed", (2, "qa", "T-0008", "start"), (2, "qa", "T-0008", "Read World.cs"))
    _agents("block-drop", "demo", (3, "builder", "T-0005", "start"), (4, "builder", "T-0006", "start"), (3, "builder", "T-0005", "Read World.cs"))
    tid = _sketch(kite, "ready", "building")
    _agents("block-drop", "demo", (3, "builder", "T-0005", "Edit World.cs"), (4, "builder", "T-0006", "Edit Pieces.cs"))
    _agents("kite-post", "demo", (5, "builder", tid, "start"), (5, "builder", tid, "Write World.cs"))


def _lantern_maze(root):
    slug = "lantern-maze"
    game = _game(root, slug, "Lantern Maze")
    _gate(slug, "concept", "approve")
    _request(game, "the maze should be darker at the edges")
    (game / "game-map.json").write_text('{"map_version": 1, "parts": {"idea": {"needed": "yes",\n', encoding="utf-8")
    return game


def _hostile(root):
    slug = "awkward"
    game = _game(root, slug, HOSTILE)
    _say_nothing(game_map.mark, game, "idea", "not-needed", HOSTILE + "\n" + LONG)
    _say_nothing(game_map.mark, game, "core-loop", "not-needed", "x" * 100000)
    fields = _lighting(HOSTILE)
    fields["answers"] = [{"question": HOSTILE, "answer": LONG}]
    _request(game, HOSTILE + "\n" + LONG, **fields)
    ticket.new_ticket(game, HOSTILE + " " + LONG)
    _put(game / "experiments" / "E-0001.json",
         _experiment("E-0001", "ran", HOSTILE, [("a", {"piece_speed": 900}, "x")],
                     [("current", -4.5, 0), ("a", 123456789.123, 0)], shortlist=["a"]))
    _event("gate.requested", HOSTILE, slug, "producer", control="C19", status="waiting", data={"gate": "concept"})
    _event("note", HOSTILE + LONG, slug, "designer")
    told = [wish.make(slug, LONG), wish.make(slug, HOSTILE + "\n" + LONG, "new-game", LONG[:80])]
    choices = _choices(("a", HOSTILE, HOSTILE), ("b", LONG[:300], LONG[:300]))
    choices[1]["wish"] = told[1]
    fields = [{"id": "one", "label": HOSTILE, "help": HOSTILE + LONG[:800], "choices": choices, "suggest": "a", "words": "may"},
              {"id": "two", "label": LONG[:300]}]
    for title in (HOSTILE, LONG[:200]):
        qid = question.ask(slug, {"title": title, "text": HOSTILE + "\n## " + HOSTILE + "\n- " + LONG, "fields": fields, "then": HOSTILE})
    question.answer(qid, {"one": {"choice": "a", "words": HOSTILE}, "two": {"words": LONG}})
    question.close(qid, HOSTILE)
    wish.take(told[0], HOSTILE)
    return game


# --------------------------------------------------------------------------- the whole studio
def _spread(now):
    """Give the events of both logs times over the last two days, in the order they were written. The second copy of the
    kept log gets them too: by any other time each event would be there twice."""
    events = studio_events.read_events()
    for i, event in enumerate(events):
        back = datetime.timedelta(hours=46) * ((len(events) - 1 - i) / max(1, len(events) - 1)) ** 1.6
        event["ts"] = (now - back).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    # An evening and a night at work: the page says how long that was to somebody who was away.
    call = next((e for e in events if e["type"] == "tool.used"), None)
    events += [dict(call, ts=(now - datetime.timedelta(minutes=ago)).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), data=dict(call["data"], agent_id="demo-agent-9"))
               for ago in [*range(1800, 1680, -10), *range(660, 420, -10)] if call]
    log, copy, trace = factory_common.log_files()
    for path, traced in ((log, False), (copy, False), (trace, True)):
        path.write_text("".join(json.dumps(e) + "\n" for e in events if (e["type"] in studio_events.TRACE_TYPES) == traced),
                        encoding="utf-8", newline="\n")


def make(out, empty=False, hostile=False, now=None, run="working"):
    """Write the demo studio into `out`, a new or empty folder. Returns the paths of its two logs."""
    root = Path(out).resolve()
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise SystemExit("--out must be a new or empty folder: %s" % root)
    root.mkdir(parents=True, exist_ok=True)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    log, trace = root / "log" / "events.jsonl", root / ".studio" / "trace.jsonl"
    for path in (log, trace):
        path.parent.mkdir()
        path.write_bytes(b"")
    studio = json.loads((REPO / "studio.json").read_text(encoding="utf-8-sig"))
    _put(root / "studio.json", dict(studio, name="A pretend studio", projects=[]))  # the page shows it: a new game is made in the real one
    # The tools do not hear who runs this either: they would refuse the decisions of a pretend person.
    saved = {k: v for k, v in os.environ.items() if k.startswith("STUDIO_") or k in SESSION}
    try:
        for key in saved:
            del os.environ[key]
        os.environ.update(STUDIO_ROOT=str(root), STUDIO_EVENTS=str(log), STUDIO_TRACE=str(trace))
        if not empty:
            shutil.copytree(REPO / "templates", root / "templates", ignore=new_game.IGNORE)
            (root / "catalog").mkdir()
            shutil.copyfile(REPO / "catalog" / "game-map.json", root / "catalog" / "game-map.json")
            _block_drop(root)
            rally = _game(root, "rally", "Rally")
            _first_questions(rally)
            _look(rally)
            _bee(root)
            kite = _kite(root)
            _lantern_maze(root)
            if hostile:
                _hostile(root)
            _wishes()
            _at_work(kite)
            _spread(now)
        _run(run, now)
    finally:
        for key in [k for k in os.environ if k.startswith("STUDIO_")]:
            del os.environ[key]
        os.environ.update(saved)
    return log, trace


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make a pretend studio for the dashboard.")
    ap.add_argument("--out", required=True, help="a new or empty folder")
    ap.add_argument("--empty", action="store_true", help="a studio with no games")
    ap.add_argument("--hostile", action="store_true", help="add a game whose text tries to break the page")
    ap.add_argument("--run", choices=RUNS, default="working", help="how the studio that works by itself stands (working); it rests for a minute only, for no bell waits here")
    a = ap.parse_args(argv)
    if a.empty and a.hostile:
        ap.error("--empty and --hostile do not go together")
    log, trace = make(a.out, a.empty, a.hostile, run=a.run)
    print("Made a demo studio in %s" % log.parent.parent)
    where = (("STUDIO_ROOT", log.parent.parent), ("STUDIO_EVENTS", log), ("STUDIO_TRACE", trace))
    server = REPO / "dashboard" / "server.py"
    if os.name == "nt":
        print("Look at it (PowerShell; a new window, so that nothing else uses these three settings):")
        print("  " + "; ".join("$env:%s = \"%s\"" % pair for pair in where))
        print("  python \"%s\" --port %d" % (server, PORT))
    else:
        print("Look at it:")
        print("  " + " ".join("%s=%s" % (name, shlex.quote(str(path))) for name, path in where)
              + " python %s --port %d" % (shlex.quote(str(server)), PORT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
