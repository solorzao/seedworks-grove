"""The page speaks the person's language (C16, C19): none of the studio's inner words, and a name where the studio has a number.

What an agent reads may say "ticket" and "gate". What stands on the page may not: INNER is the list, and ALLOWED holds the few
places where such a word has to stand, each with its reason. Three looks at it: the source of the page, the sentences that
tools/whats_next.py and tools/studio_view.py hand to it, and what the page's own script says for a studio that has everything in it.
"""
import ast
import json
import re
import shutil
import unittest
from html.parser import HTMLParser

from test_p_page_run import GATE, PAGE, REPO, RUN, PageCase

WORDS = (r"tickets?|requests?|gates?|slices?|specs?|tech[- ]leads?|QA|reviewers?|verdicts?|blocked|superseded|backlog|drafts?|landed|landing|lands|"
         r"commits?|committed|worktrees?|hooks?|abandoned|concepts?")
INNER = re.compile(r"(?<![\w./-])(?:%s)(?![\w/-]|\.\w)" % WORDS, re.I)
NUMBERS = re.compile(r"\b[TRE]-(?:\d{3,}|\\d)|\b[QW]-(?:[0-9a-f]{6}|\\d)|\bC\d{1,2}\b")  # T-0005, R-0002, E-0001, Q-1a2b3c, C19

TO_COPY = "the person pastes exactly this into Claude Code"
TO_COMPARE = "only compared with what the log or a file says, and never shown"
NO_WORDS = "no words: a drawing or an address"
ALLOWED = {  # a whole string of the page's script: why it may stand there
    'Put my decisions back into the log: python tools/studio_events.py emit --type note --summary "Decisions put back". Then commit log/events.jsonl and push.': TO_COPY,
    " gate requested": TO_COMPARE, " gate, in the answer to Q-": TO_COMPARE, " concept": TO_COMPARE, "C8": TO_COMPARE, "C12": TO_COMPARE, "C27": TO_COMPARE,
    "xMidYMid slice": NO_WORDS, "C22 ": NO_WORDS, "&draft=": NO_WORDS,
}
TO_COPY_IN = {  # words to copy that stand in the middle of a sentence
    "\u201cCommit and push my decisions.\u201d": TO_COPY,
}
DAMAGED = "a file that cannot be read has no title, and whoever mends it looks for exactly this one"
BROKEN = "T-0003 does not build; run `ticket.py show T-0003`, for games/demo/tickets/T-0003.md is blocked"  # what a failed check found: whoever mends it goes by exactly these words


def inner(text):
    for words in TO_COPY_IN:
        text = text.replace(words, "")
    return [found[0] for found in (*INNER.finditer(text), *NUMBERS.finditer(text))]


def literals(script):
    """(what stands before it, its text) of every string of the script. Of a template it is the text between its values."""
    at, last, braces, found = 0, "", [], []
    while at < len(script):
        sign = script[at]
        if sign in " \t\r\n":
            at += 1
        elif script.startswith("//", at):
            at = script.index("\n", at)
        elif script.startswith("/*", at):
            at = script.index("*/", at) + 2
        elif sign in "\"'":
            end = at + 1
            while script[end] != sign:
                end += 2 if script[end] == "\\" else 1
            found.append((script[max(0, at - 24):at], script[at + 1:end]))
            at, last = end + 1, '"'
        elif sign == "`" or sign == "}" and braces and braces[-1] == 0:
            if sign == "}":
                braces.pop()
            end = at + 1
            while script[end] != "`" and not script.startswith("${", end):
                end += 2 if script[end] == "\\" else 1
            found.append((script[max(0, at - 24):at], script[at + 1:end]))
            if script[end] == "`":
                at, last = end + 1, '"'
            else:
                braces.append(0)
                at, last = end + 2, "("
        elif sign == "/" and (last in "(,=:[!&|?{};+-*%~^<>" or re.search(r"\b(?:return|typeof|case|in|of)\s*$", script[max(0, at - 9):at])):
            end, a_class = at + 1, False  # a regular expression
            while script[end] != "/" or a_class:
                a_class = script[end] == "[" or a_class and script[end] != "]"
                end += 2 if script[end] == "\\" else 1
            at, last = end + 1, '"'
        else:
            if braces:
                braces[-1] += (sign == "{") - (sign == "}")
            at, last = at + 1, sign
    return [(before, re.sub(r"\\u([0-9a-f]{4})", lambda u: chr(int(u[1], 16)), text)) for before, text in found]


class Skeleton(HTMLParser):
    """What somebody reads or hears of the page's own HTML, before its script has drawn anything."""
    SAID = ("aria-label", "title", "placeholder", "alt")

    def __init__(self):
        super().__init__()
        self.deep, self.said = [], []

    def handle_starttag(self, tag, attrs):
        self.deep = self.deep + [tag] if tag in ("style", "script") else self.deep
        self.said += [value for name, value in attrs if name in self.SAID and value]

    def handle_endtag(self, tag):
        self.deep = self.deep[:-1] if self.deep and self.deep[-1] == tag else self.deep

    def handle_data(self, data):
        if not self.deep and data.strip():
            self.said.append(data.strip())


class TestTheSource(unittest.TestCase):
    def setUp(self):
        self.page = PAGE.read_text(encoding="utf-8")
        self.found = literals(self.page.split("\n<script>\n")[1].split("\n</script>\n")[0])

    def test_no_sentence_of_the_page_has_an_inner_word(self):
        self.assertGreater(len(self.found), 4000, "the strings of the script are not found any more")
        # a sentence, or the start of one: a word alone in small letters is a key, a state or a class of the page's own
        said = [text for _, text in self.found if (" " in text or text[:1].isupper()) and inner(text)]
        self.assertEqual(sorted(set(said) - set(ALLOWED)), [], "say it in the person's words, or put it into ALLOWED with its reason")

    def test_what_is_allowed_is_still_needed(self):
        there = {text for _, text in self.found}
        self.assertEqual(sorted(set(ALLOWED) - there), [])
        for words in TO_COPY_IN:
            self.assertTrue(any(words in text for text in there), words)

    def test_nothing_is_counted_by_an_inner_word(self):
        """"9 tickets wait to be built": there the word is alone, and its number comes before it."""
        script = self.page.split("\n<script>\n")[1]
        counted = re.findall(r"\bplural\([^;\n]*?, \"([a-z ]+)\"", script)
        self.assertIn("piece", counted)
        self.assertEqual([word for word in counted if inner(word)], [])

    def test_the_skeleton_has_none_either(self):
        skeleton = Skeleton()
        skeleton.feed(self.page)
        self.assertIn("Connecting to the dashboard server.", skeleton.said)
        self.assertEqual([text for text in skeleton.said if inner(text)], [])

    def test_one_thing_has_one_word(self):
        """A piece that cannot go on was "blocked" here, "stopped" there and "stuck" in the news. Stopped is what the person does to the studio or to a game."""
        said = " ".join(text for _, text in self.found)
        for other in ("piece is blocked", "pieces are blocked", "piece has stopped", "pieces have stopped", "pieces have blocked"):
            self.assertNotIn(other, said)


class TestWhatTheToolsSay(unittest.TestCase):
    def test_what_comes_next_is_said_in_the_persons_words(self):
        """The page shows `text`, and never `how`, which is the order to the agent (_item in tools/whats_next.py)."""
        tree = ast.parse((REPO / "tools" / "whats_next.py").read_text(encoding="utf-8"))
        said = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("add", "_item"):
                said += node.args[4 if node.func.id == "_item" else 2:][:1]
            elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "text":
                said.append(node.value)
        words = [part.value for node in said for part in ast.walk(node) if isinstance(part, ast.Constant) and isinstance(part.value, str)]
        self.assertGreater(len(words), 50, "the sentences are not found any more")
        self.assertEqual([text for text in words if " " in text and inner(text)], [])

    def test_the_note_about_a_log_that_is_cut_off_is_for_a_person(self):
        source = (REPO / "tools" / "studio_view.py").read_text(encoding="utf-8")
        note = source.split("\ndef _history(events):")[1].split("\ndef ")[0].split("return [", 2)[2]
        self.assertEqual([word for word in inner(" ".join(re.findall(r'"([^"]*)"', note))) if word != "project.created"], [])


OURS = "\u201cPiece %d: its own words\u201d"  # how a piece of the game below is called on the page: by its whole name
STAGES = ("backlog", "ready", "building", "review", "qa", "done", "blocked")
EVENTS = [  # a line of each kind, as the tools write it
    ("project.created", "created demo (Demo)", {"title": "Demo"}), ("map.created", "game map created for demo (30 parts, version 1)", {}), ("gate.requested", "slice gate requested", {"gate": "slice"}),
    ("gate.decided", "slice: approve", {"gate": "slice", "decision": "approve"}), ("ticket.created", "T-0003: The mill", {}), ("ticket.copied", "T-0003: its copy is made", {}),
    *[("ticket.moved", "T-0003: ready -> %s" % stage, {"title": "The mill", "to": stage}) for stage in STAGES], ("ticket.moved", "T-0003: ready -> blocked (given up)", {"title": "The mill", "to": "blocked"}),
    ("ticket.saved", "T-0003: qa saved 3 files: T-0003: tests that fail", {}), ("ticket.verified", "T-0003: qa says yes to 1a2b3c4", {}), ("ticket.landed", "T-0003: it is in the game now (1a2b3c4)", {}),
    ("ticket.tried", "T-0001: its rules stand, and three stand-ins have played them", {}), ("ticket.more_steps", "T-0003: as many steps again", {}), ("note", "review verdict: approve, but the tests of T-0003 are weak", {}),
    ("note", "review verdict: changes needed in ticket T-0003", {}), ("note", "the spec and two tickets are committed", {}), ("control.blocked", "C14 budget (P4): ticket T-0003 has used 150 tool calls (cap 150)", {}),
    ("control.blocked", "C16 event log (P5, P3): nobody edits the event log. A hook writes it (tools/studio_events.py emit)", {}), ("check.run", "C25 request contract pass: 2 requests valid (1 approved); 7 tickets checked", {}),
    ("check.run", "C7 static gate fail: " + BROKEN, {"game_dir": "/s/games/.worktrees/demo-T-0003/games/demo"}), ("request.created", "R-0001: A louder horn", {}), ("request.approved", "R-0001 approved: sound-bus", {}),
    ("request.approved", "R-0001 begun at once, out of their own words: sound-bus", {}), ("request.rejected", "R-0002 rejected: too loud", {"reason": "too loud"}), ("request.superseded", "R-0001 superseded by R-0002", {}),
    ("request.facts_refreshed", "R-0001: facts refreshed: engine", {}), ("request.tickets_failed", "R-0001: tickets could not be created: the backlog cannot be written", {}),
    ("request.tickets_repaired", "R-0001: tickets repaired: created T-0005; no longer lists T-0004", {}), ("experiment.created", "E-0001: Should it be faster?", {}), ("experiment.approved", "E-0001 approved: 3 variants", {"experiment": "E-0001"}),
    ("experiment.ran", "E-0001: ran 3 variants over 20 seeds", {"experiment": "E-0001"}), ("experiment.decided", "E-0001: decided b", {"experiment": "E-0001", "choice": "b"}),
    ("experiment.applied", "E-0001: b is in the game", {"experiment": "E-0001", "variant": "b"}), ("experiment.abandoned", "E-0001 abandoned: too slow", {}), ("experiment.refused", "E-0001 was not approved: the draft of T-0003 changed", {}),
    ("experiment.ticket_failed", "E-0001: its ticket could not be kept: no room", {}), ("pulse.mending", "T-0004: make the game lighter, for it takes more than a laptop has", {}), ("studio.updated", "Human brought in a newer studio (1a2b3c4 to 5d6e7f8)", {}),
]
STOPS = """const heard = [], bare = el;  // what is only heard counts too
  el = (...what) => { const node = Object.assign(bare(...what), { style: {} }); node.setAttribute = (name, value) => { if (["aria-label", "title", "placeholder"].includes(name)) heard.push(value); }; return node; };
  const all = {}, put = (where, what) => { all[where] = (all[where] || "") + "\\n" + said(what); };
  for (const tab of Object.keys(TABS)) { const nodes = drawn(tab); if (nodes) put(tab, nodes); }
  for (const s of sections) if (!(s.id in TABS)) { let nodes = null; try { nodes = drawn(s.id); } catch (e) { /* it needs more of a browser than there is here */ } if (nodes) put(s.id, nodes); }
  for (const stop of stops()) { put("line", [stop.kind || "", stop.title, stop.text || "", stop.go || ""]); put("card " + (stop.w ? stop.w.kind : stop.key.split("/")[0]), stop.card(stop)); }
  all.heard = heard.join("\\n"); return [all, standing().head ? said([standing().head, standing().line]) : ""];"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestWhatThePageSays(PageCase):
    """Every drawer, every card and every kind of line in the log, for a game that has some of everything in it."""
    def everything(self, **more):
        view = self.studio({"state": "asking"} if more.get("by_itself") else None)
        if not more.get("by_itself"):
            view["run"] = {"state": "none"}
        view["next"] = [dict(one, text='Go on with "Piece 1"') for one in view["next"]]  # as tools/whats_next.py says it
        game = view["game"]["demo"]
        piece = lambda i, stage, kind="code", **has: {"id": "T-%04d" % i, "title": "Piece %d: its own words" % i, "stage": stage, "kind": kind, "request_ref": "", "experiment_ref": "", "given_up": False, **has}  # noqa: E731
        game["tickets"] = {"problems": [], "list": [piece(i + 1, stage) for i, stage in enumerate(STAGES)] + [piece(8, "blocked", given_up=True), piece(9, "blocked", request_ref="R-0005"), piece(10, "done", request_ref="R-0002"),
                                                                                                          piece(11, "ready", "playtest", request_ref="R-0002", title="Playtest: Is it louder?"), piece(12, "building")]}
        game["tickets"]["by_stage"] = {stage: sum(t["stage"] == stage for t in game["tickets"]["list"]) for stage in STAGES}
        wish = lambda i, status, **has: dict({"id": "R-%04d" % i, "status": status, "ready": False, "ask": "My wish %d." % i, "goal": "Gives %d." % i, "topic": "lighting", "part": "", "supersedes": "", "ruled_out": [], "answers": [],  # noqa: E731
                                             "choice": {"technique": "t", "name": "Lamps", "engine_name": "", "reason": "", "cost": "low"}, "tickets": [], "tickets_done": 0, "waits_for": [], "not_ready": [], "done_when": [{"outcome": "Bright.", "check": "human", "evidence": ""}],
                                             "seen": "s%d" % i, "asked": "", "decided": "", "by": "", "reason": "", "superseded_by": ""}, **has)
        game["requests"]["list"] = [wish(1, "draft", ready=True, supersedes="R-0002"), wish(2, "approved", tickets=["T-0010", "T-0011"], tickets_done=1, by="human", decided=RUN["at"]), wish(3, "draft", waits_for=["T-0007"], not_ready=["a piece is not finished"]),
                                    wish(4, "rejected", by="human", decided=RUN["at"], reason="Too loud."), wish(5, "superseded", superseded_by="R-0002"), wish(6, "draft"), wish(7, "approved", tickets=["T-0003"], begun=True, by="human", decided=RUN["at"]), wish(8, "draft", ready=True, offer=True)]
        game["recent"] = [{"ts": "2026-12-31T08:%02d:00.000Z" % (59 - i), "project": "demo", "actor": ("builder", "qa", "reviewer", "tech-lead", "human", "system")[i % 6], "type": kind, "summary": line, "facts": facts,
                           "ticket": (re.findall(r"T-\d{4}", line) or [""])[0], "control": (re.findall(r"^C\d+", line) or [""])[0], "status": "pass" if " pass" in line else "fail" if " fail" in line else ""} for i, (kind, line, facts) in enumerate(EVENTS)]
        view["recent"] = game["recent"]
        game["gates"]["stages"]["slice"].update(ts=RUN["at"], brief="# Gate brief: slice\n\nWhat is there to see.\n")
        view["waiting"] = [GATE, *({"kind": "request", "game": "demo", "title": "Demo", "id": rid, "text": "Gives it.", "ts": RUN["at"]} for rid in ("R-0001", "R-0008"))]
        if more.get("one"):
            game["requests"]["list"], view["waiting"] = game["requests"]["list"][:7], view["waiting"][:2]
        return view

    def test_no_drawer_no_card_and_no_line_of_the_log_says_an_inner_word(self):
        views = [self.everything(), self.everything(one=True), self.everything(by_itself=True)]
        for (all_, head), by_itself in zip(self.ask(views, STOPS), (False, False, True)):
            for where in ("work", "requests", "activity", "card gate", "card request"):
                self.assertIn(where, all_, "it is not drawn")
            for where, text in [*all_.items(), ("the biggest words", head)]:
                text = text.replace(BROKEN, "")
                text = re.sub(r'(?m)^.*(?:/build|/playtest|/request|/gate|/experiment|/unblock)\b.*$', "", text)  # the lines to copy call things by their numbers
                with self.subTest(where, by_itself=by_itself):
                    self.assertEqual(self.allowed_numbers(where, inner(text), by_itself), [])

    def allowed_numbers(self, where, found, by_itself):
        """On a card with a line to copy the numbers stand behind the names, for that line calls them so."""
        return [one for one in found if by_itself or not (where.startswith("card ") and where.split()[1] in ("build", "play", "blocked") and re.fullmatch(r"T-\d{4}", one))]

    def test_each_kind_of_line_in_the_log_has_its_own_sentence(self):
        code = "return s.game.demo.recent.map((e) => [e.type, inWords(e)]);".replace("s.game", "studio.game")
        told, = self.ask([self.everything()], code)
        self.assertEqual([[kind, text] for kind, text in told if inner(text.replace(BROKEN, ""))], [])
        said = dict((line, text) for (_, line, _), (_, text) in zip(EVENTS, told))
        self.assertEqual(said["T-0003: ready -> qa"], "\u201cThe mill\u201d is being tested")
        self.assertEqual(said["T-0003: ready -> blocked (given up)"], "\u201cThe mill\u201d was given up")
        self.assertEqual(said["C14 budget (P4): ticket T-0003 has used 150 tool calls (cap 150)"], OURS % 3 + " has used up the steps that one piece may take")
        self.assertEqual(said["R-0001 approved: sound-bus"], "Said yes to the wish \u201cMy wish 1\u201d")
        self.assertEqual(said["R-0001: A louder horn"], "Your wish was written down: A louder horn")
        self.assertEqual(said["review verdict: approve, but the tests of T-0003 are weak"], "Read through and found good: " + OURS % 3)

    def test_what_a_person_wrote_stays_as_they_wrote_it(self):
        """A game may be about tickets and gates."""
        mine = [("wish.made", "The ticket booth at the gate is too dark"), ("question.answered", "What blocked the hero?: The gate"), ("bug.reported", "20261225T112334Z: The gate stays blocked"), ("request.created", "R-0001: A ticket for the ferry")]
        code = "return %s.map(([type, summary]) => inWords({ type, summary, project: 'demo', actor: 'human', ticket: '', facts: {} }));" % [list(one) for one in mine]
        self.assertEqual(self.ask([self.everything()], code)[0], ["The ticket booth at the gate is too dark", "What blocked the hero?: The gate", "Bug: The gate stays blocked", "Your wish was written down: A ticket for the ferry"])

    def test_what_they_said_after_playing_stays_as_they_said_it(self):
        """"The hook sinks too slowly" stood there as "The a guard of the studio sinks too slowly"."""
        said = {"20270101T201500Z: The hook sinks too slowly, and I want a ticket for the ferry": "You: The hook sinks too slowly, and I want a ticket for the ferry",
                "playtest notes: the hook sinks too fast, and the gate of the harbour opens too late": "You: After playing: the hook sinks too fast, and the gate of the harbour opens too late",
                "playtest notes E-0001/a: it landed hard": "You: After playing version a of \u201cFaster?\u201d: it landed hard", "The crew was blocked at the gate": "You: The crew was blocked at the gate",
                "T-0003: its copy is taken away": "Studio: " + OURS % 3 + ": its copy is taken away"}
        view = self.everything()
        view["game"]["demo"]["experiments"]["list"] = [{"id": "E-0001", "question": "Faster?", "status": "ran"}]
        code = "return %s.map((summary) => { const e = { type: 'note', summary, project: 'demo', actor: 'human', ticket: (/^T-\\d+/.exec(summary) || [''])[0], facts: {} }; return who(e) + ': ' + inWords(e); });" % json.dumps(list(said))
        self.assertEqual(self.ask([view], code)[0], list(said.values()))
        decided = "Human approved: slice gate (the spec can settle the gate of the harbour)"  # as an older log has it, without its facts
        self.assertEqual(self.ask([view], "return inWords({ type: 'gate.decided', summary: %s, project: 'demo', actor: 'human', ticket: '', facts: {} });" % json.dumps(decided))[0],
                         "Human approved: decision about stage 2 (the spec can settle the gate of the harbour)")

    def test_the_testers_no_names_the_piece_as_the_checkers_does(self):
        code = """return [["qa", "QA verdict: no"], ["reviewer", "review verdict: changes needed"]].map(([actor, summary]) => inWords({ type: "note", actor, summary, project: "demo", ticket: "T-0003", facts: {} }));"""
        self.assertEqual(self.ask([self.everything()], code)[0], ["Tested, and something has to change: " + OURS % 3, "Read through, and something has to change: " + OURS % 3])

    def test_nothing_changes_in_a_command_in_a_path_and_in_quotation_marks(self):
        """The line that was to mend the game read "wish.py pieces this wish", and there is no such command."""
        lines = {"ticket T-0099 does not exist; run `request.py tickets R-0003` to put its list right": "a piece does not exist; run `request.py tickets R-0003` to put its list right",
                 "ticket T-0003 is blocked in games/.worktrees/demo-T-0003/SimTests/Gate.cs(18,16), see tickets/T-0003.md": "piece " + OURS % 3 + " is stuck in games/.worktrees/demo-T-0003/SimTests/Gate.cs(18,16), see tickets/T-0003.md",
                 'the request "A ticket at the gate" is a draft': 'the wish "A ticket at the gate" is an open one', 'its status is "superseded" and only a draft can be approved': 'its status is "replaced" and only an open one can be approved',
                 "4 requests valid (1 draft, 1 approved, 2 superseded)": "4 wishes valid (1 not finished, 1 approved, 2 replaced)", "A hook writes it": "A guard of the studio writes it", "T-0003 has not landed": OURS % 3 + " is not in the game"}
        self.assertEqual(self.ask([self.everything()], "return %s.map((line) => plain('demo', line));" % json.dumps(list(lines)))[0], list(lines.values()))
        long = "x" * 200000  # one word of a log, and the page stood still over it
        self.assertEqual(self.ask([self.everything()], "return plain('demo', %s).length;" % json.dumps(long + " a ticket")), [len(long + " a piece")])

    def test_a_failed_check_is_told_as_the_tool_wrote_it(self):
        """In Health, on the card of a decision and in Activity: what one reads there has to help whoever mends it."""
        found = "R-0003: ticket T-0004 does not exist; run `request.py tickets R-0003` to put its list right"
        view = self.everything()
        game = view["game"]["demo"]
        for c in game["checks"]["controls"]:
            c.update(status="pass", summary="%s %s pass: 4 requests valid (1 draft)" % (c["id"], c["name"]), ts=RUN["at"])
        wishes = next(c for c in game["checks"]["controls"] if c["id"] == "C25")
        wishes.update(status="fail", summary="C25 %s fail: %s" % (wishes["name"], found))
        game["checks"].update(verdict="FAIL", runs=[{"verdict": "FAIL", "ts": RUN["at"], "began": RUN["at"]}])
        line = {"ts": RUN["at"], "project": "demo", "actor": "system", "type": "check.run", "summary": wishes["summary"], "facts": {}, "ticket": "", "control": "C25", "status": "fail"}
        game["recent"] = view["recent"] = [line]
        health, card, activity = self.ask([view], "return [said(drawn('health')), said(stops().find((one) => one.w && one.w.kind === 'gate').card(stops().find((one) => one.w && one.w.kind === 'gate'))), said(drawn('activity'))];")[0]
        for where, text in (("health", health), ("card", card), ("activity", activity)):
            with self.subTest(where):
                self.assertIn(found, text)
        self.assertIn("4 wishes valid (1 not finished)", health)

    def test_a_refusal_is_said_in_the_same_words(self):
        code = """return ["BLOCKED [C25] C25 request contract (P1): R-0001 cannot be approved: T-0003 is blocked, and 2 tickets wait", "STOP the gate slice is not open", "BLOCKED [C19] C19 human gates (P6): this request changed"].map((reason) => whyNot({ status: 409, answer: { reason } }, true));"""
        self.assertEqual(self.ask([self.everything()], code)[0], ["Nothing was decided. This wish cannot be approved: a piece is stuck, and 2 pieces wait", "The decision about stage 2 is not open", "Nothing was decided. This wish changed"])

    def test_the_safety_net_knows_each_of_the_words(self):
        """For a line of a kind that has no sentence of its own here, and for why a tool refuses something."""
        words = ["ticket", "tickets", "request", "requests", "gate", "gates", "slice", "spec", "tech-lead", "tech lead", "QA", "reviewer", "verdict", "blocked", "superseded", "backlog",
                 "draft", "drafts", "landed", "landing", "lands", "commit", "commits", "committed", "worktree", "hook", "hooks", "abandoned", "concept", "C19", "T-0099", "R-0099", "E-0099", "Q-1a2b3c"]
        self.assertEqual([word for word in words if not inner(word)], [])
        told, = self.ask([self.everything()], "return %s.map((word) => plain('demo', 'Here a ' + word + ' stands'));" % words)
        self.assertEqual([line for line in told if inner(line)], [])

    def test_a_button_says_what_it_is_about_by_its_name(self):
        code = "return [['T-0003', 'T-0004'], ['R-0001'], ['T-0001', 'T-0002', 'T-0003', 'T-0004', 'T-0005', 'T-0006'], ['The score']].map((what) => aboutIt('demo', what));"
        self.assertEqual(self.ask([self.everything()], code)[0], [OURS % 3 + " and " + OURS % 4, "\u201cMy wish 1\u201d", ", ".join(OURS % i for i in (1, 2, 3)) + " and 3 more", "The score"])

    def test_a_damaged_file_keeps_its_number_and_nothing_else_does(self):
        view = self.everything()
        game = view["game"]["demo"]
        game["tickets"]["problems"] = ["tickets/T-0090.md cannot be read: [Errno 13] Permission denied"]
        game["requests"]["problems"] = ["the folder requests of this game cannot be opened: [Errno 2] No such file or directory"]
        words, files = self.ask([view], "const d = damaged('demo'); return [d.names, d.files];")[0]
        self.assertEqual((words[-2:], files[-2:]), (["piece T-0090", "its wishes"], ["tickets/T-0090.md", "requests"]), DAMAGED)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestTheNames(PageCase):
    """A piece goes by its name, and that only helps when one knows by it which piece it is. The titles are from true games."""
    TITLES = {"W, A, S and D hop just as the arrow keys do.": "W, A, S and D hop just as the arrow keys do", "First: the whole game, from the first trip to the next try": "First: the whole game, from the first trip to the next try",
              "Jory has cold, bare hands and cannot find his gloves": "Jory has cold, bare hands and cannot find his gloves", "Three lives, and the third fall ends the round": "Three lives, and the third fall ends the round",
              "Fix 20261225T112334Z: the frog falls in although it looks as if it stands on the log": "Fix: the frog falls in although it looks as if it stands on the log", "Fix 20261225T112334Z": "The fix of a bug",
              "Playtest: The old mill": "The old mill", "The frozen lake: fish bite under the ice": "The frozen lake: fish bite under the ice", "The frozen lake: the fox slides over it": "The frozen lake: the fox slides over it",
              "The fox walks on from the village into the forest, helps a young deer find the others in the dark, and lights the second lamp (1 of 2)": "The fox walks on from the village into the forest, helps a\u2026 (1 of 2)",
              "The fox walks on from the village into the forest, helps a young deer find the others in the dark, and lights the second lamp (2 of 2)": "The fox walks on from the village into the forest, helps a\u2026 (2 of 2)",
              "Losing the best score on close and ignoring presses during the wait goes against what I wrote: only the best score": "Losing the best score on close and ignoring presses during the wait goes against what I wrote: only the best score",
              "Losing the best score on close and ignoring presses during the wait goes against what I wrote: there is no wait": "Losing the best score on close and ignoring presses during the wait goes against what I wrote: there is no wait"}

    def made(self, **more):
        view = self.studio({"state": "working"}, **more)
        view["game"]["demo"]["tickets"]["list"] = [{"id": "T-%04d" % (i + 1), "title": title, "stage": "ready", "kind": "code", "request_ref": "", "experiment_ref": "", "given_up": False} for i, title in enumerate(self.TITLES)]
        return view

    def test_each_piece_has_a_name_of_its_own_that_says_what_it_is(self):
        """They were cut at the first comma or colon: "W", "First", "Jory has cold", and "The frozen lake" twice."""
        told = self.ask([self.made()], "return studio.game.demo.tickets.list.map((t) => pieceIn('demo', t.id));")[0]
        self.assertEqual(told, ["\u201c%s\u201d" % name for name in self.TITLES.values()])
        self.assertEqual(len(set(told)), len(self.TITLES))

    def test_it_goes_by_this_name_everywhere(self):
        view = self.made()
        its = view["game"]["demo"]
        its["tickets"]["list"] = its["tickets"]["list"][:1]
        title, name = next(iter(self.TITLES.items()))
        its["recent"] = view["recent"] = [{"ts": RUN["at"], "project": "demo", "actor": "builder", "type": "ticket.moved", "summary": "T-0001: ready -> building", "facts": {"title": title, "to": "building"}, "ticket": "T-0001", "control": "", "status": ""}]
        view["games"][0].update(making=[{"id": "T-0001", "what": title, "stage": "building", "since": RUN["at"], "moved": RUN["at"], "back": "", "at": "", "film": None, "same": False, "minutes": 10, "stopped": ""}], took=[])
        for where, text in zip(("work", "activity", "ahead"), self.ask([view], "return ['work', 'activity', 'ahead'].map((id) => said(drawn(id)));")[0]):
            with self.subTest(where):
                self.assertIn(name, text)
        self.assertEqual(self.ask([view], "return nameOfShot({ id: 'T-0001', what: %s });" % json.dumps(title)), [name])


if __name__ == "__main__":
    unittest.main()
