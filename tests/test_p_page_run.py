"""The page while the studio works by itself: what it says of the run, and what it sends (C16, C19).
The page's own script runs here in node, with a stand-in for the browser, on what tools/studio_view.py says of a pretend studio.
"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "dashboard" / "static" / "index.html"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_studio_view import ViewBase  # noqa: E402
import studio_view  # noqa: E402
import wish  # noqa: E402

BROWSER = """
const any = new Proxy(function () {}, { get: (_, k) => k === Symbol.toPrimitive ? () => "" : k === Symbol.iterator ? [][Symbol.iterator] : any, set: () => true, apply: () => any, construct: () => any });
for (const name of ["document", "window", "history", "location", "ResizeObserver", "addEventListener", "matchMedia", "CSS", "XMLSerializer", "scrollBy"]) globalThis[name] = any;
globalThis.localStorage = { kept: {}, getItem(k) { return this.kept[k] ?? null; }, setItem(k, v) { this.kept[k] = v; } };
globalThis.fetch = () => new Promise(() => {});
"""
PRETEND = """
const really = send, reallyFocus = focusOn;
el = (tag, cls, ...kids) => {
  const node = { tag, cls, kids: kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== ""), dataset: {}, on: {}, childNodes: [], classList: any, value: "",
    addEventListener(kind, does) { this.on[kind] = does; }, setAttribute() {}, append(...more) { this.kids.push(...more); }, replaceChildren(...now) { this.kids = now; },
    querySelector(what) { return this.kids.find((k) => what === "." + k.cls) || this; }, get textContent() { return this.kids.map((k) => k.textContent ?? k).join(""); }, set textContent(words) { this.kids = [String(words)]; } };
  return node;
};
shape = () => ({ textContent: "" });
const said = (s) => asText([s].flat(Infinity)), sent = [], drawn = (id) => { const s = sections.find((x) => x.id === id), d = s.pick(); return d && s.draw(d).flat(Infinity).filter(Boolean); };
const find = (nodes, key) => { for (const n of nodes) { if (n.dataset && n.dataset.key === key) return n; const deep = n.kids && find(n.kids, key); if (deep) return deep; } return null; };
send = (route, body, how) => { sent.push([route, body]); if (how.done) how.done({ ok: true }); };
fill = (box, nodes) => { box.replaceChildren(...nodes); return box; };
render = redraw = focusOn = intoView = () => false;
clearTimeout(timer);
"""
RUN = {"state": "working", "since": "2026-12-31T08:00:00.000Z", "at": "2026-12-31T09:00:00.000Z", "why": "", "paused": "", "stuck": False, "gone": False}
NEXT = [{"key": "build demo T-0001", "kind": "build", "project": "demo", "title": "Demo", "ids": ["T-0001"], "text": "The ticket T-0001 (Jump) is ready to be built."}]
AGENT = {"role": "builder", "project": "demo", "ticket": "", "agent_type": "", "since": "2026-12-31T08:00:00.000Z", "last": "2026-12-31T08:59:00.000Z", "quiet": False}
GATE = {"kind": "gate", "game": "demo", "title": "Demo", "id": "slice", "text": "", "ts": "", "seen": "x"}


class PageCase(ViewBase):
    def setUp(self):
        super().setUp()
        self.page = PAGE.read_text(encoding="utf-8")
        self.script = self.page.split("\n<script>\n")[1].split("\n</script>\n")[0]
        self.mine = self.script.split("/* ==== the studio by itself ==== */")[1].split("\nfunction standing()")[0]

    def studio(self, run=None, **more):
        view = json.loads(json.dumps(studio_view.build()))
        del view["run"]
        view.update(next=NEXT, wishes=[], playing=None, screen=True, working=[], waiting=[], **{} if run is None else {"run": dict(RUN, **run)})
        view.update(more)
        for g in view["games"]:
            g["going_on"], g["unsure"] = more.get("going_on", ""), more.get("unsure", False)
        return view

    def ask(self, studios, code):
        """What the code gives back for each studio."""
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        mine = self.script.replace("\nconst holdSaid", "\nlet holdSaid")  # a test may put a place of its own there
        script = "\n".join([BROWSER, mine, "(async () => {", PRETEND, "const out = [];", "for (const s of %s) { studio = s; live = true; choose(); selected = s.games.length ? s.games[0].slug : null; out.push(await (async () => { %s })()); }"
                            % (json.dumps(studios), code), "console.log(JSON.stringify(out)); process.exit(0); })();"])
        done = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)


class TestWhatIsKept(PageCase):
    def test_what_was_typed_beside_a_no_goes_once_the_request_is_decided_and_its_card_is_put_away(self):
        view = self.studio({"state": "resting"})
        view["game"]["demo"]["requests"]["list"] = [{"id": "R-000%d" % i, "status": status, "ready": True, "by": "human", "decided": RUN["at"], "reason": "", "tickets": []}
                                                    for i, status in enumerate(("rejected", "approved", "superseded", "draft", "rejected"))]
        view["questions"] = [dict(id="Q-%d" % i, state="closed", answered=answered, answers={}, outcome="", closed=RUN["at"]) for i, answered in enumerate((RUN["at"], ""))]
        code = """for (const k of ["request/demo/R-0000", "request/demo/R-0001", "request/demo/R-0002", "request/demo/R-0003", "request/demo/R-0004", "request/gone/R-0001", "question/demo/Q-0", "question/demo/Q-1"]) keepNote("wait/" + k, "Not so");
            keepNote("tell", "A wish"); open = "wait/request/demo/R-0004"; forget(); const left = Object.keys(drafts); open = null; forget(); return [left, Object.keys(JSON.parse(localStorage.getItem(NOTES)))];"""
        (while_open, after), = self.ask([view], code)
        kept = ["wait/request/demo/R-0003", "wait/request/demo/R-0004", "wait/request/gone/R-0001", "wait/question/demo/Q-1", "tell"]
        self.assertEqual((while_open, after), (kept, [k for k in kept if k != "wait/request/demo/R-0004"]))


class TestANewPerson(PageCase):
    PLANS = {"at_once": False, "wishes": False, "begun": []}

    def test_the_first_page_has_only_the_first_idea_on_it(self):
        """Three switches and a button that holds the studio stood there, 250 words, before there was a game."""
        empty, sent, held = (self.studio(run, plans=self.PLANS, next=[], games=[], wishes=wishes) for run, wishes in (
            ({}, []), ({}, [{"id": "W-000001", "kind": "new-game", "state": "waits", "project": "studio", "title": "Frog", "text": "A frog.", "about": "", "made": RUN["at"], "answer": ""}]),
            ({"paused": RUN["at"]}, [])))
        for one in (empty, sent, held):
            one["game"] = {}
        code = "const s = studio; selected = null; return ['ahead', 'plans'].map((id) => !!drawn(id));"
        self.assertEqual(self.ask([empty, sent, held], code), [[False, False], [True, True], [True, False]], "whoever holds it can let it go on")
        for one in (sent, held):
            one["awake"] = {"how": "on", "state": "holds"}
        code = "const s = studio; selected = null; return !!find(drawn('ahead'), 'ahead/awake');"
        self.assertEqual(self.ask([sent, held], code), [True, False], "the button leads to a switch that is not there")

    def test_what_a_switch_means_unfolds_beside_it_and_stays_open(self):
        code = """const shut = find(drawn('plans'), 'plans/means'); opened.add('plans/means'); const lines = drawn('plans').filter((n) => n.tag === 'details'), folds = lines.map((line) => line.kids.find((n) => n.tag === 'details'));
            return [said(shut), folds.map((n) => [!!n.open, n.kids.some((k) => String(k.textContent).includes('some of the work was for nothing'))])];"""
        (title, folds), = self.ask([self.studio({}, plans=self.PLANS)], code)
        self.assertEqual((title, folds), ("What it means to begin without it", [[True, True], [False, False]]))

    def test_the_idea_of_a_game_is_settled_when_its_first_questions_are(self):
        """"The first questions about it wait for you" stood there while the game was being built."""
        idea = {"id": "W-000001", "kind": "new-game", "state": "taken", "project": "studio", "title": "Demo", "text": "A frog.", "about": "", "made": RUN["at"], "answer": "The first questions wait.", "answered": RUN["at"]}
        form = {"id": "Q-000001", "state": "open", "project": "demo", "about": ["demo concept"]}
        views = [self.studio({}, wishes=[idea], questions=some) for some in ([form], [dict(form, state="closed")])]
        for view in views:
            view["games"][0]["title"] = "Demo"
        views.append(json.loads(json.dumps(views[1])))
        views[2]["wishes"][0]["title"] = "Another"
        views += [json.loads(json.dumps(views[1])) for _ in range(2)]  # the game is there, and its first questions are not asked yet; and they are answered long ago
        for view, stage in zip(views[3:], ("concept", "slice")):
            view["questions"], view["games"][0]["stage_now"] = [], stage
        self.assertEqual(self.ask(views, "return sections.find((s) => s.id === 'tell').pick().wishes.length;"), [1, 0, 1, 1, 0])


class TestTheLists(PageCase):
    def test_a_question_is_named_without_the_name_of_its_game_where_that_stands_beside_it(self):
        told = {"type": "question.answered", "project": "demo", "actor": "human", "summary": "Demo: how fast? Slow.", "facts": {}, "ts": RUN["at"]}
        view = self.studio({}, next=[dict(NEXT[0], kind="answered", text='Go on with your answer to "Demo: how fast?"')])
        view["games"][0]["title"] = "Demo"
        (ahead, asked, said_), = self.ask([view], "return [said(drawn('ahead')), inWords(%s), inWords(%s)];" % (json.dumps(dict(told, type="question.asked", summary="Demo: how fast?")), json.dumps(told)))
        self.assertIn('Go on with your answer to "How fast?"', ahead)
        self.assertEqual((asked, said_), ("How fast?", "How fast? Slow."))

    def test_the_words_of_the_person_stand_in_the_list_as_they_wrote_them(self):
        some = ['Begin your new game: "a frog"', 'Take up what you said: "iOS please"', 'Take up what you said: "Demo: too fast"']
        view = self.studio({}, next=[dict(NEXT[0], kind="wish", text=text) for text in some])
        view["games"][0]["title"] = "Demo"
        ahead, = self.ask([view], "return said(drawn('ahead'));")
        for text in some:
            self.assertIn(text, ahead)

    def test_the_bird_that_flies_in_makes_the_page_of_a_phone_no_wider(self):
        self.assertRegex(self.page, r"\nmain \{[^}]*overflow-x: clip;")


class TestTheSky(PageCase):
    SKY = "const { head, line } = standing(); return [said([head]), said([line]), said([skyDo()])];"

    def test_it_says_how_the_studio_stands_in_every_state(self):
        cases = [
            (dict(state="working"), dict(working=[AGENT]), "The studio is at work", "A builder is at work on "),
            (dict(state="working"), {}, "The studio is at work", "First on its list: The ticket T-0001 (Jump) is ready to be built."),
            (dict(state="resting"), dict(waiting=[GATE], next=[]), "1 thing waits for you", "The studio rests until you have answered."),
            (dict(state="resting"), dict(next=[]), "Nothing to do for now", "The studio has done all that it can, and rests."),
            (dict(state="working", paused="2026-12-31T08:30:00.000Z"), dict(next=[]), "You hold the studio", "nothing new begins until you let it go on."),
            (dict(state="asking", why="May it use the shell?"), {}, "The studio waits for your yes", "May it use the shell?"),
            (dict(state="asking", why="Push it", until="2026-12-31T08:30:00.000Z"), {}, "The studio waits for your yes", ", the studio does without it."),
            (dict(state="failed", kind="error", why="Overloaded"), {}, "The studio stands still for now", "It tries again by itself in a moment. Claude Code says: \u201cOverloaded\u201d."),
            (dict(state="failed", why="It came to rest"), {}, "The studio has stopped", "Nothing wakes it by itself."),
            (dict(state="silent"), {}, "Nothing is heard of the studio", "open Claude Code in the studio folder"),
            (dict(state="silent", gone=True), {}, "The studio has stopped", "Claude Code was closed, or this computer went off. The last sign came "),
            (dict(state="resting", stuck=True), {}, "The studio does not get on", "The ticket T-0001 (Jump) is ready to be built."),
            (dict(state="resting", stuck=True), dict(next=[]), "Nothing to do for now", "and rests."),
            (dict(state="working", stuck=True), {}, "The studio is at work", "First on its list: The ticket T-0001 (Jump)"),
        ]
        got = self.ask([self.studio(run, **more) for run, more, _, _ in cases], self.SKY)
        for (run, _, head, line), (is_head, is_line, below) in zip(cases, got):
            with self.subTest(run=run):
                self.assertEqual(is_head, head)
                self.assertIn(line, is_line)
                self.assertEqual("/run-studio" in below, run["state"] in ("failed", "silent"))

    def test_the_studios_own_words_stand_there_with_their_time(self):
        """It said "2 builders are at work" for 49 minutes, and what they were at stood in Claude Code's window alone."""
        told = [{"at": "2026-12-31T07:%d:00.000Z" % m, "text": text} for m, text in ((40, "The harbour is built."), (54, "Testing found <b>three</b> faults."))]
        sky = "const all = (open) => { opened[open ? 'add' : 'delete']('says'); return said([saysWords()]); }; return [all(false), all(true), when(%s), said([standing().line])];" % json.dumps(told[1]["at"])
        words, every, at, line = self.ask([self.studio(dict(said=told), working=[AGENT])], sky)[0]
        self.assertEqual(words, at + " Testing found <b>three</b> faults.What it said before")
        self.assertIn("The harbour is built.", every)
        self.assertIn("A builder is at work on ", line)  # who is at work stays
        stands = [dict(state="failed"), dict(state="silent"), dict(state="asking"), dict(paused=RUN["at"]), dict(state="ended"), dict(said=[])]
        self.assertEqual([got[0] for got in self.ask([self.studio(dict(dict(said=told), **run)) for run in stands], sky)], [""] * len(stands))  # "a builder is mending them now" would not be true
        self.assertIn('h1, el("p", "f", line), type, rest, sketchWords(), awayWords(), lookDown(), tell, saysWords())', self.page)  # below what somebody looks for who has half a minute

    def test_its_sentences_are_whole_also_without_a_time_or_a_full_stop(self):
        bare = [dict(NEXT[0], text="Go on with the ticket Jump")]
        runs = dict(state="failed", at=""), dict(state="silent", at=""), dict(state="resting", stuck=True), dict(state="working")
        got = self.ask([self.studio(run, next=bare) for run in runs], self.SKY)
        for (_, line, _), words in zip(got, ("Nothing wakes it by itself. To let it go on, open", "Perhaps Claude Code was closed", "the ticket Jump. Tell it what to do",
                                             "First on its list: Go on with the ticket Jump.")):
            self.assertIn(words, line)
        self.assertTrue(got[1][1].startswith("Perhaps"))

    def test_without_a_game_it_says_too_how_the_studio_stands(self):
        rests, off = self.ask([self.studio(dict(state=state), games=[], game={}, next=[]) for state in ("resting", "none")], self.SKY)
        self.assertEqual((rests[0], off[0]), ("Plant your first game", "Plant your first game"))
        self.assertEqual(rests[1], "The clearing is still empty. Say below what your first game is, and the studio begins.")
        self.assertEqual(off[1], "The clearing is still empty.")

    def test_without_a_game_the_biggest_words_ask_for_one_until_the_idea_is_sent(self):
        """It said "The studio is at work" to somebody who had just begun and for whom nobody could do anything yet."""
        idea = [dict(NEXT[0], project="studio", title="", text='Begin your new game: "A frog on a river."')]
        empty, sent = self.ask([self.studio({}, games=[], game={}, next=some) for some in ([], idea)], self.SKY)
        self.assertEqual(empty[0], "Plant your first game")
        self.assertEqual(sent[:2], ["The studio is at work", 'First on its list: Begin your new game: "A frog on a river."'])

    def test_it_says_when_the_first_question_comes_only_while_the_studio_goes_on(self):
        idea = [{"project": "studio", "kind": "new-game", "state": "waits"}]
        got = self.ask([self.studio(run, games=[], game={}, wishes=idea) for run in ({}, dict(state="failed"), dict(paused=RUN["at"]))], "return said([firstIdea().more]);")
        self.assertEqual(["usually within a few minutes" in words for words in got], [True, False, False])

    def test_how_long_a_piece_takes_is_said_while_one_is_built_or_comes_next_and_the_studio_goes_on(self):
        long = "The first piece of a game can take an hour or two.You can close this page meanwhile. Leave Claude Code open."
        for stage, words, more in (("ready", long, {}), ("building", long, {}), ("done", "", {"next": []})):
            view = self.studio({}, **more)
            view["game"]["demo"]["tickets"]["list"] = [{"id": "T-0001", "title": "Jump", "stage": stage, "kind": "feature", "request_ref": None, "experiment_ref": None}]
            goes, held = self.ask([dict(view, working=[AGENT]), dict(view, run=dict(RUN, paused=RUN["at"]))], "return said(drawn('ahead'));")
            with self.subTest(stage=stage):
                self.assertEqual(("an hour or two" in goes, "an hour or two" in held), (bool(words), False))
                self.assertIn(words, goes)

    def test_since_when_a_piece_is_in_the_making_and_who_sent_it_back_is_said(self):
        one = {"id": "T-0002", "what": "The harbour", "stage": "building", "since": "2026-12-31T07:12:00.000Z", "moved": "2026-12-31T07:12:00.000Z", "back": "", "at": "", "film": None, "same": False}
        cases = [({}, "since A"), ({"back": "qa", "moved": "2026-12-31T07:53:00.000Z"}, "since A; testing found something, and it is being mended since B"),
                 ({"back": "review", "moved": "2026-12-31T07:53:00.000Z"}, "since A; the review found something, and it is being mended since B"),
                 ({"stage": "qa", "moved": "2026-12-31T07:53:00.000Z"}, "since A; it is being checked since B"), ({"since": "", "moved": ""}, "")]
        views = []
        for more, _ in cases:
            views.append(self.studio({}))
            views[-1]["games"][0]["making"] = [dict(one, **more)]
        code = "return [said(drawn('ahead')), when('2026-12-31T07:12:00.000Z'), when('2026-12-31T07:53:00.000Z')];"
        for (_, words), (ahead, a, b) in zip(cases, self.ask(views, code)):
            self.assertIn("Being made now:The harbour" + words.replace("since A", "since " + a).replace("since B", "since " + b) + "And then:", ahead)
        stopped, = self.ask([dict(views[0], run=dict(RUN, state="failed"))], code)
        self.assertIn("Begun, and not done yet:The harbour", stopped[0])
        self.assertNotIn("And then:", stopped[0])

    def test_a_piece_that_is_being_made_does_not_come_after_itself(self):
        """"Being made now: The harbour. And then: Go on with the ticket The harbour." """
        one = {"id": "T-0002", "what": "The harbour", "stage": "building", "since": "", "moved": "", "back": "", "at": "", "film": None, "same": False}
        on = {"key": "carry-on demo T-0002", "kind": "carry-on", "project": "demo", "title": "Demo", "ids": ["T-0002"], "text": "Go on with the ticket The harbour"}
        views = [self.studio(dict(state=state), next=[on, NEXT[0]]) for state in ("working", "silent")] + [self.studio({}, next=[on])] * 2
        for view in views[:3]:
            view["games"][0]["making"] = [one]
        views[3] = self.studio({}, next=[on])
        works, silent, alone, other = self.ask(views, "return said(drawn('ahead'));")
        self.assertIn("Being made now:The harbourAnd then:The ticket", works)
        self.assertIn("When it is at work again:Go on with the ticket The harbour", silent)
        self.assertNotIn("Go on with", alone)
        self.assertNotIn("And then:", alone)
        self.assertIn("Go on with the ticket The harbour", other)  # a sketch is told nowhere else

    def test_nothing_is_called_being_made_now_when_nobody_is_at_it(self):
        """A run had ended with a piece half done, and its picture stood there as "being made now" from then on."""
        one = {"id": "T-0002", "what": "The harbour", "stage": "building", "since": RUN["at"], "moved": "", "back": "", "at": RUN["at"], "film": None, "same": False}
        runs = [({}, [], True), (dict(state="resting"), [], True), (dict(state="failed"), [AGENT], False), (dict(state="silent"), [AGENT], False),
                (dict(state="ended"), [], False), (dict(state="ended", paused=RUN["at"]), [], False), (dict(state="ended"), [AGENT], True), (None, [], False), (None, [AGENT], True)]
        views = [self.studio(run, working=crew) for run, crew, _ in runs]
        for view in views:
            view["games"][0].update(making=[one], picture=RUN["at"], album=[{"id": "now", "what": "", "sketch": False, "ts": RUN["at"], "at": RUN["at"], "film": None}])
        for (run, crew, now), words in zip(runs, self.ask(views, "return said(drawn('show')) + said(drawn('ahead'));")):
            with self.subTest(run=run, crew=len(crew)):
                self.assertIn(": being made now, not checked yet" if now else ": begun, and not checked yet", words)
                self.assertEqual("eing made now" in words, now)

    def test_what_stands_still_is_said_before_what_waits_and_both_are_said(self):
        runs = [dict(state="asking"), dict(state="failed"), dict(state="silent"), dict(state="resting", stuck=True), dict(state="resting", paused="2026-12-31T08:30:00.000Z")]
        for head, line, _ in self.ask([self.studio(run, waiting=[GATE, GATE]) for run in runs], self.SKY):
            self.assertNotIn("wait for you", head)
            self.assertIn("2 things wait for you below.", line)

    def test_held_while_no_run_is_on_it_says_the_same_everywhere(self):
        """The path knew that the studio was held, and the drawers and the sky did not."""
        code = "let told; openPanel = (from, title, under, ...rest) => { told = said(rest); }; commandPanel('ask', null, 'demo'); " + self.SKY.replace("return [", "return [told, ")
        for told, head, line, below in self.ask([self.studio(dict(state=state, paused=RUN["at"])) for state in ("none", "ended")], code):
            self.assertNotIn("Copy", told)
            self.assertEqual(head, "You hold the studio")
            self.assertIn("let it go on, then open Claude Code", line)
            self.assertIn("/run-studio", below)
        failed = self.ask([self.studio(dict(state="failed", kind="error", paused=RUN["at"]))], self.SKY)[0]
        self.assertIn("it tries again only when you let it go on", failed[1])
        self.assertEqual(failed[2], "Tell the studio")
        asks = self.ask([self.studio(dict(state="asking"))], self.SKY)[0]  # beside an agent that asks the rest goes on
        self.assertIn("One click there, and it goes on.", asks[1])
        gone, silent = self.ask([self.studio(dict(state="silent", gone=gone, paused=RUN["at"])) for gone in (True, False)], self.SKY)
        self.assertIn("When you want it to go on, press \u201cLet it go on\u201d, then open Claude Code", gone[1])
        self.assertIn("nothing new begins until you let it go on", silent[1])

    def test_a_damaged_file_does_not_hide_how_the_studio_stands(self):
        for more in ({"unsure": True}, {}):
            self.assertIn("A builder is at work on ", self.ask([self.studio(dict(state="working"), working=[AGENT], **more)], self.SKY)[0][1])

    def test_nobody_is_said_to_work_when_nobody_does(self):
        """The log still knew a last step of the game's tickets, and the studio had stopped long ago."""
        for state in ("resting", "asking", "failed", "silent"):
            for words in self.ask([self.studio(dict(state=state), going_on=RUN["at"])], self.SKY)[0] + self.ask([self.studio(dict(state=state), going_on=RUN["at"])], "return hint(studio.games[0]).more;"):
                self.assertNotIn("at work", words, state)

    def test_without_a_run_all_is_as_it_was_and_the_way_to_begin_is_said_once(self):
        plain, none, ended = self.ask([self.studio(), self.studio(dict(state="none")), self.studio(dict(state="ended"))], self.SKY)
        self.assertEqual((plain[:2], plain[2]), (none[:2], "Tell the studio"))  # a server from before this page knows of no run
        self.assertEqual(none, ended)
        self.assertIn("/run-studio", none[2])
        self.assertEqual(self.page.count('command("/run-studio")'), 1)
        self.assertEqual(self.ask([self.studio(dict(state="none"))], "return drawn('ahead');"), [None])


class TestSomebodyComesBack(PageCase):
    """The person was away, opens the page and wants to know what is new."""
    AT = """const at = (hours) => new Date(Date.now() - hours * 36e5).toISOString(), here = (...times) => { localStorage.kept = { "seedworks-grove/last-look": times.join(" ") }; [since, lastLook, firstLook, came] = kept(); hand({}); };
        const words = () => { const now = awayWords(); return now && now.filter(Boolean).map((n) => n.textContent); }, done = (id, hours, kind = "ticket.done") => ({ ts: at(hours), project: "demo", kind, id, text: "x" });
        drafts = {}; """

    def back(self, code, run=None, **more):
        return self.ask([self.studio(dict(state="resting") if run is None else run, news=[], **more)], self.AT + code)[0]

    def test_the_sky_says_what_was_done_since_the_last_look(self):
        code = """here(at(9), at(8));
          studio.news = [done("T-0001", 9.5), done("T-0002", 8.5), done("T-0003", 7), done("T-0004", 3), done("T-0005", 2, "ticket.blocked"), done("Q-1", 1, "question.closed")];
          studio.waiting = [{ ...s.gate, ts: at(8.2) }, { ...s.gate, kind: "question", ts: at(1) }, { ...s.gate, kind: "question", ts: at(2) }];
          studio.worked = [[at(12), at(7)], [at(4), at(1)]];
          const first = words(); studio.news.push(done("T-0006", -0.01)); return [first, words(), drawn("news").length > 0];"""
        first, later, shown = self.back(code, gate=GATE)
        self.assertEqual(first[0], "While you were away: 2 pieces of Demo Game went into the game, 1 piece got stuck and 2 questions came up.")
        self.assertRegex(first[1], r"^The studio worked for 4 hours in that time, and has waited for you since .*\d\d.*\.$")
        self.assertEqual((first[2], later, shown), ("See what is new", first, True))  # what the person sees happen is no news from their absence

    def test_one_click_leads_to_the_game_that_has_grown_meanwhile(self):
        code = """here(at(9), at(8)); const g = studio.games[0], there = () => !!find(awayWords().filter(Boolean), "sky/game"); studio.news = [done("T-0001", 7)];
          const none = there(); g.picture = at(7); const grown = there(); studio.news = [done("T-0001", 7, "ticket.blocked")]; return [none, grown, there()];"""
        self.assertEqual(self.back(code), [False, True, False])

    def test_the_list_begins_with_what_went_wrong_and_then_what_was_built(self):
        code = """here(at(9), at(8)); studio.game.demo.tickets.list = [{ id: "T-0009", kind: "playtest" }];
          studio.news = [done("Q-1", 1, "question.closed"), done("T-0009", 1.5), done("T-0001", 7), done("T-0002", 6), done("T-0003", 6.5, "ticket.blocked")];
          const said = (n) => n.map((one) => one && one.tag === "ul" ? one.kids.map((li) => li.textContent) : null).filter(Boolean)[0]; return said([drawn("news")].flat(Infinity));"""
        got = self.back(code)
        self.assertEqual([line.split("x")[0] for line in got], ["1 piece got stuck", "2 pieces went into the game", "What became of your answer"])  # what they played themselves is no news

    def test_an_hour_away_is_an_absence_and_loading_the_page_again_is_none(self):
        code = """const got = [];
          here(at(5), at(1)); got.push([since === lastLook, Math.round((Date.now() - Date.parse(since)) / 36e5), firstLook]);
          const was = [since, came]; [since, lastLook, firstLook, came] = kept(); hand({}); got.push(JSON.stringify([since, came]) === JSON.stringify(was));
          here(at(5), at(0.1), at(4)); got.push([Math.round((Date.now() - Date.parse(since)) / 36e5), Math.round((Date.now() - Date.parse(came)) / 36e5)]);
          lastLook = at(9); localStorage.kept = {}; hand({}); got.push([Math.round((Date.now() - Date.parse(since)) / 36e5), words() !== null]);  // it stood open all night
          here(); got.push([firstLook, words()]); here(at(30), at(29), "first"); got.push([firstLook, words() !== null]); return got;"""
        self.assertEqual(self.back(code), [[False, 1, False], True, [5, 4], [9, True], [True, None], [False, True]])

    def test_the_list_is_in_front_until_it_is_put_away(self):
        code = """here(at(9), at(8)); studio.news = [done("T-0003", 7)]; let front = []; newsPlace = (f) => { front.push(f); return null; };
          const put = find(drawn("news"), "news/away"); put.on.click({ detail: 1 }); const after = [words(), find(drawn("news"), "news/away")];
          here(at(4), at(3)); studio.news = [done("T-0004", 1)]; drawn("news"); return [front, after, words()[0]];"""
        front, after, again = self.back(code)
        self.assertEqual((front, after), ([True, False, True], [None, None]))
        self.assertIn("1 piece of Demo Game went into the game", again)

    def test_when_nothing_was_done_it_says_why(self):
        gate, worked = "studio.waiting = [{ ...s.gate, ts: at(9) }];", "studio.worked = [[at(12), at(9.5)]];"
        for run, more, why in ((dict(state="resting"), gate + worked, r"nothing new, for the studio has waited for you since .+\."), (dict(state="resting"), gate, r"nothing new, for the studio has waited for you\."),
                               (dict(state="resting", paused="2026-12-31T08:00:00.000Z"), gate, r"nothing new, for you have held the studio since .+\."), (dict(state="resting"), "", r"nothing new, for the studio had nothing left to do\."),
                               (dict(state="ended"), "", r"nothing new, for the studio has not worked by itself since .+\."), (dict(state="silent", gone=True), "", r"nothing new, for the studio had stopped\."),
                               (dict(state="working"), "", r"nothing new\."), (dict(state="resting"), 'studio.news = [done("Q-1", 1, "question.closed")];', r"a few small things, and no new piece of a game\.")):
            with self.subTest(why):
                got = self.back("here(at(9), at(8)); " + more + " return words();", run, gate=GATE)
                self.assertRegex(got[0], "^While you were away: " + why + "$")
                self.assertEqual(len(got), 2 if "small" in why else 1)

    def test_what_came_after_the_return_is_no_reason_for_the_time_before(self):
        """Who came back, and then held the studio or answered its last question, read that this was why nothing had been done."""
        at = lambda minutes: (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")  # noqa: E731
        answered = "studio.recent = [{ ts: at(-0.02), type: 'gate.decided', actor: 'human', project: 'demo', summary: 'x' }];"
        for run, more in ((dict(state="resting", paused=at(1)), ""), (dict(state="ended", at=at(1)), ""), (dict(state="failed", at=at(1)), ""),
                          (dict(state="resting"), "studio.waiting = [{ ...s.gate, ts: at(-0.02) }];"), (dict(state="resting"), answered)):
            with self.subTest(run=run, more=more):
                self.assertEqual(self.back("here(at(9), at(8)); " + more + " return words();", run, gate=GATE)[0], "While you were away: nothing new.")

    def test_how_long_it_worked_is_only_said_when_the_log_reaches_back(self):
        code = "here(at(9), at(8)); studio.news = [done('T-0003', 7)]; studio.worked = %s; return words()[1];"
        self.assertEqual(self.back(code % "[[at(7), at(6)]]"), "See what is new")
        self.assertEqual(self.back(code % "[[at(8.5), at(6.5)], [at(4), at(3.25)]]"), "The studio worked for 2 hours 15 minutes in that time, and rested for 5 hours 45 minutes.")

    def test_saving_is_not_what_the_studio_is_at(self):
        save = dict(NEXT[0], kind="save", text="Save what you have decided")
        both, alone = self.ask([self.studio({}, next=[save] + rest) for rest in (NEXT, [])], "return said(runStands().line);")
        self.assertEqual((both, alone), ("First on its list: The ticket T-0001 (Jump) is ready to be built.", "The studio looks at what there is to do."))

    def test_a_window_that_nobody_sees_is_no_look(self):
        self.assertIn('\nif (document.visibilityState === "visible") hand();', self.page)


class TestWhatItSends(PageCase):
    def test_the_first_few_of_what_comes_next_and_a_button_to_hold_it(self):
        many = [dict(NEXT[0], text="Step %d." % n) for n in range(5)]
        code = "const all = drawn('ahead'), b = find(all, 'run/hold'); b.on.click({ detail: 0 }); return [said(all), sent.pop()];"
        going, held, over = self.ask([self.studio(dict(state="working"), next=many), self.studio(dict(state="resting", paused=RUN["at"]), next=[]),
                                      self.studio(dict(state="ended", paused=RUN["at"]), next=[])], code)
        self.assertIn("Step 2.", going[0])
        self.assertNotIn("Step 3.", going[0])
        self.assertIn("And 2 more.", going[0])
        self.assertIn("Then it finishes what it has begun, and begins nothing new.", going[0])
        self.assertNotIn("It finishes what it has begun", held[0] + over[0])  # nobody is at anything
        self.assertEqual(going[1], ["/api/run", {"do": "pause"}])
        for words, sent in (held, over):  # also when no run is on: else nobody could let it go on
            self.assertIn("Let it go on", words)
            self.assertEqual(sent, ["/api/run", {"do": "go-on"}])

    def test_what_was_put_off_stands_behind_what_begins_now(self):
        some = [dict(NEXT[0], text="Build 6 tickets", later=True), dict(NEXT[0], text="Take up what you said")]
        both, one = self.ask([self.studio(dict(state="resting"), working=[AGENT], next=many) for many in (some, some[1:])], "return said(drawn('ahead'));")
        self.assertRegex(both, r"(?s)Take up what you said.*Once what is at work now has come further:.*Build 6 tickets")
        self.assertNotIn("Once what", one)

    def test_the_list_of_a_studio_that_stands_still_does_not_say_that_it_goes_on(self):
        again = "When it is at work again:"
        for state, lead in (("asking", "When you have answered in Claude Code:"), ("failed", again), ("silent", again)):
            full, none = self.ask([self.studio(dict(state=state)), self.studio(dict(state=state), next=[])], "return said(drawn('ahead'));")
            self.assertIn(lead, full)
            self.assertNotIn("It goes on as soon as", none)
            self.assertNotIn("finishes what it has begun", full + none)
        soon = self.ask([self.studio(dict(state="asking", until="2026-12-31T08:30:00.000Z"))], "return said(drawn('ahead'));")[0]
        self.assertNotIn("When you have answered", soon)  # it goes on without an answer
        for waiting, words in (([], "It goes on as soon as you tell it something."), ([GATE], "It goes on as soon as you answer or tell it something.")):
            self.assertIn(words, self.ask([self.studio(dict(state="resting"), next=[], waiting=waiting)], "return said(drawn('ahead'));")[0])

    def test_it_never_says_nothing_while_somebody_is_at_work(self):
        runs = (dict(state="working"), [AGENT], "A builder is at work on "), (dict(state="resting"), [AGENT], "A builder is at work on "), (dict(state="working"), [], "It looks at what")
        got = self.ask([self.studio(run, working=crew, next=[], waiting=[GATE]) for run, crew, _ in runs], "return said(drawn('ahead'));")
        for (_, _, line), words in zip(runs, got):
            self.assertIn(line, words)
            self.assertNotIn("Nothing", words)

    def test_a_run_without_a_game_asks_for_the_first_one_until_it_is_told(self):
        """The left side of the page was empty."""
        code = "const step = nextStep(); return step && [step.what, step.acts.length, said(step.more)];"
        idea = {"id": "W-000001", "project": "studio", "kind": "new-game", "text": "A snail climbs.", "title": "", "about": "", "state": "waits", "made": RUN["at"], "answer": "", "taken": ""}
        bare, sent, waits = self.ask([self.studio(dict(state="resting"), games=[], game={}, **more) for more in ({}, dict(wishes=[idea]), dict(waiting=[GATE]))], code)
        self.assertEqual(bare[:2], ["Start your first game", 1])
        self.assertEqual(sent[1], 0)
        self.assertIn("comes to it by itself", sent[2])
        self.assertIsNone(waits)

    def test_nothing_is_said_to_come_by_itself_while_the_studio_stands_still(self):
        code = """let words; openPanel = (from, title, under, ...rest) => { words = said(rest); };
          commandPanel('start', null, 'demo', 'Jump'); return words;"""
        runs = dict(state="resting"), dict(state="failed"), dict(state="silent"), dict(state="working", paused=RUN["at"])
        goes, *still = self.ask([self.studio(run) for run in runs], code)
        self.assertIn("by itself", goes)
        for words in still:
            self.assertIn("It is kept until the studio goes on.", words)
            self.assertNotIn("by itself", words)

    def test_an_answer_that_took_a_while_leaves_nothing_on_its_way(self):
        code = """const place = el("div"), of = [], ok = { status: 200, json: async () => ({ ok: true }) };
          fetch = () => new Promise((r) => setTimeout(() => r(ok), 450));
          const going = really("/api/play", {}, { where: () => place, done: () => { of.push(said(place)); } });
          await new Promise((r) => setTimeout(r, 420)); of.unshift(said(place)); await going; return of;"""
        during, after = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("On its way", during)
        self.assertEqual(after, "")

    def test_what_became_of_an_answer_and_of_a_wish_is_news(self):
        news = [{"ts": "2099-01-01T00:00:00.000Z", "project": project, "kind": kind, "id": "x", "text": "It is louder now."}
                for project, kind in (("studio", "wish.taken"), ("demo", "question.closed"))]
        words = self.ask([self.studio(dict(state="working"), news=news)], "return said(drawn('news'));")[0]
        for part in ("The studio answered you", "What became of your answer", "It is louder now.", "The studio, "):
            self.assertIn(part, words)

    def test_a_question_that_was_taken_back_is_not_called_an_answer_of_the_persons(self):
        news = [{"ts": "2099-01-01T00:00:00.000Z", "project": "demo", "kind": "question.taken-back", "id": "x", "text": "The game has a pause already."}]
        one, two = self.ask([self.studio(dict(state="working"), news=some) for some in (news, news * 2)], "return said(drawn('news'));")
        self.assertIn("A question was taken backThe game has a pause already.", one)
        self.assertIn("2 questions were taken back", two)

    def test_a_wish_is_for_the_game_or_for_the_studio_and_only_with_words(self):
        code = """const go = () => find(drawn('tell'), 'tell/send').on.click({ detail: 0 }), of = [];
          go(); of.push(sent.length); tellBox.area.value = " Louder. "; go(); of.push(sent.pop(), tellBox.area.value);
          find(drawn('tell'), 'tell/studio').on.click({ detail: 0 }); tellBox.area.value = "Hello"; go(); return [...of, sent.pop()];"""
        empty, game, box, studio = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertEqual((empty, box), (0, ""))
        self.assertEqual(game, ["/api/wish", {"project": studio_view.build()["games"][0]["slug"], "kind": "wish", "title": "", "about": "", "text": "Louder."}])
        self.assertEqual(studio[1]["project"], "studio")
        for body in (game[1], studio[1]):
            self.assertEqual(wish.problems_of(body["text"], body["kind"], body["title"], body["about"]), [])

    def test_the_box_is_about_the_game_whose_card_is_open_and_stays_so_while_words_stand_in_it(self):
        code = """const first = studio.games[0], card = (slug) => { held = slug ? { stop: { slug, w: {} } } : null; drawn('tell'); return tellSend.about; }, got = [];
          studio.games.push({ ...first, slug: "rally", title: "Rally" }, { ...first, slug: "torn", title: "Torn", problem: "gone" });
          got.push(card("rally") === "rally", card("") === "rally", card(first.slug) === first.slug);
          selected = "rally"; got.push(card(first.slug) === "rally");
          tellBox.area.value = "The ball is too fast"; got.push(card("studio") === "rally", said(drawn('tell')).includes("Torn"));
          find(drawn('tell'), 'tell/' + first.slug).on.click({ detail: 0 }); got.push(card("studio") === first.slug); return got;"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code), [[True, True, True, True, True, False, True]])

    def test_a_plan_that_waits_for_a_yes_leads_from_the_list_of_experiments_to_its_card(self):
        code = """const plan = { id: "E-0001", status: "draft", question: "Slower?", variants: ["a"], shortlist: [], tests: {}, decision: {}, changed: false, problem: "", table: null }, got = [];
          stateOf(selected).experiments = { problems: [], list: [plan] };
          for (const waits of [[], [{ kind: "trial", game: selected, id: "E-0001" }]]) { studio.waiting = waits; got.push(find(drawn("experiments"), "exp/E-0001").textContent); }
          return got;"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code), [["Continue it", "Read and decide"]])

    def test_a_moment_marked_with_f9_needs_no_command_while_the_studio_works_by_itself(self):
        got = self.ask([self.studio(dict(state=state)) for state in ("none", "working")], "return said(drawn('health')).includes('/bug');")
        self.assertEqual(got, [True, False])

    def test_what_was_sent_stands_there_with_what_became_of_it(self):
        one = {"id": "W-000001", "project": "studio", "kind": "wish", "text": "Louder <b>x</b>", "title": "", "about": "", "state": "waits", "made": RUN["at"], "answer": "", "taken": ""}
        taken = dict(one, id="W-000002", state="taken", answer="It is louder now.")
        runs = [dict(state="working"), dict(state="working", paused=RUN["at"]), dict(state="none")]
        got = [words for words, in self.ask([self.studio(run, wishes=[one, taken]) for run in runs], "return [said(drawn('tell'))];")]
        for words in got:
            self.assertIn("Louder <b>x</b>", words)
            self.assertIn("It is louder now.", words)
        self.assertEqual(["comes to it by itself" in words for words in got], [True, False, False])

    def test_the_newest_answer_to_a_wish_stands_there_with_its_time_and_the_older_ones_behind_it(self):
        one = {"id": "W-000001", "project": "demo", "kind": "wish", "text": "Louder", "title": "", "about": "", "state": "taken", "made": RUN["at"], "answer": "Both are in the game now.", "answered": RUN["at"],
               "taken": RUN["since"], "before": [{"answer": "You see them in the plan shortly.", "ts": RUN["since"]}]}
        code = """const go = (x) => x && typeof x === "object" && (x.tag === "details" ? x : (Array.isArray(x) ? x.flat(Infinity) : x.kids || []).map(go).find(Boolean)), all = drawn('tell'), fold = go(all);
          return [said(all), fold ? said([fold]) : ""];"""
        (now, before), (_, none) = self.ask([self.studio(dict(state="resting"), wishes=[w]) for w in (one, dict(one, before=[]))], code)
        self.assertLess(now.index("Both are in the game now."), now.index("You see them in the plan shortly."))
        self.assertTrue(before.startswith("What it said beforeYou see them in the plan shortly."), before)
        self.assertNotIn("Both", before)
        self.assertEqual(none, "")

    def test_a_wish_that_the_studio_asks_about_does_not_say_that_it_comes_to_it(self):
        one = {"id": "W-000001", "project": "demo", "kind": "wish", "text": "Louder", "title": "", "about": "", "state": "waits", "made": RUN["at"], "answer": "", "taken": ""}
        asks = [dict(id="Q-000001", project="demo", state=state, about=["demo W-000001"]) for state in ("open", "answered")]
        opened, answered = (words for words, in self.ask([self.studio(dict(state="resting"), wishes=[one], questions=[q]) for q in asks], "return [said(drawn('tell'))];"))
        self.assertIn("The studio asks you about it on this page.", opened)
        self.assertNotIn("comes to it by itself", opened)
        self.assertIn("comes to it by itself", answered)

    def test_a_draft_that_has_to_wait_says_for_what(self):
        code = "return [['T-0004', 'T-0005'], []].map((waits_for) => requestWords({ status: 'draft', ready: false, waits_for }, false)[2]);"
        self.assertEqual(self.ask([self.studio(dict(state="resting"))], code), [["It waits for another piece", "Not finished yet"]])

    def test_a_draft_that_has_to_wait_is_not_offered_to_be_continued_and_names_all_that_it_waits_for(self):
        code = """const draft = (id, waits_for) => ({ id, status: "draft", ask: "Louder", goal: "", topic: "", choice: {}, ruled_out: [], done_when: [], answers: [], tickets: [], tickets_done: 0,
            supersedes: "", ready: false, not_ready: ["goal is empty"], part: "", waits_for });
          stateOf(selected).requests = { problems: [], list: [draft("R-0001", ["T-0004", "T-0005", "E-0002"]), draft("R-0002", [])] };
          const got = [!!find(drawn("requests"), "continue/R-0001"), !!find(drawn("requests"), "continue/R-0002")], a = { ...stateOf(selected).tickets.list[0], id: "T-0004", title: "Cars", stage: "building" };
          for (const stage of ["ready", "blocked"]) {
            stateOf(selected).tickets.list = [a, { ...a, id: "T-0005", title: "Lanes", stage }];
            openPanel = (from, title, under, ...rest) => { got.push(said(rest)); }; requestPanel(null, selected, "R-0001");
          }
          return got;"""
        waits, other, goes_on, stuck = self.ask([self.studio(dict(state="resting"))], code)[0]
        self.assertEqual((waits, other), (False, True))
        self.assertIn('The studio goes on with it once "Cars", "Lanes" and an experiment are finished.', goes_on)
        self.assertIn('It waits for "Lanes", and that cannot go on without you. The studio asks you about it.', stuck)

    def test_only_what_was_said_with_a_no_is_called_so(self):
        one = {"id": "W-000001", "project": "studio", "kind": "wish", "text": "Louder", "title": "", "state": "waits", "made": RUN["at"], "answer": "", "taken": ""}
        got = self.ask([self.studio(dict(state="working"), wishes=[dict(one, about=about)]) for about in ("R-0005", "T-0007", "")], "return said(drawn('tell')).includes('With your no');")
        self.assertEqual(got, [True, False, False])

    def test_words_that_were_typed_are_kept_until_they_are_sent(self):
        code = """tellBox = typing("tell", "x"); tellBox.area.value = "Half a thought"; tellBox.area.on.input();
          drafts = {}; readNotes(); const again = typing("tell", "x").area.value; tellBox.sent(); drafts = {}; readNotes(); return [again, typing("tell", "x").area.value];"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code), [["Half a thought", ""]])

    def test_a_new_game_is_told_on_the_page_while_the_studio_works_by_itself(self):
        code = """let body; openPanel = (from, title, under, ...rest) => { body = rest; }; commandPanel("new-game", null);
          const key = "wish/new-game/Start a new game", named = find(body, key + "/name"), box = find(body, key);
          if (box) { box.value = "A snail climbs."; find(body, "wish/send").on.click({ detail: 0 }); named.value = "Snail"; find(body, "wish/send").on.click({ detail: 0 }); }
          return [said(body), sent.splice(0)];"""
        on, off = self.ask([self.studio(dict(state="resting")), self.studio(dict(state="none"))], code)
        self.assertEqual([body["title"] for _, body in on[1]], ["", "Snail"])  # its name may stay empty
        for route, body in on[1]:
            self.assertEqual((route, body["kind"], body["project"], body["text"]), ("/api/wish", "new-game", "studio", "A snail climbs."))
        self.assertIn("/new-game", off[0])  # as it was
        self.assertEqual(off[1], [])

    def test_the_first_game_is_begun_from_the_grove_while_the_studio_works_by_itself(self):
        """Without a run only the card of the next step has the button. In a run that card goes with the first question."""
        code = "return find(drawn('games'), 'new-game') !== null;"
        runs = dict(state="resting"), dict(state="resting", paused=RUN["at"]), dict(state="none")
        self.assertEqual(self.ask([self.studio(run, games=[], game={}) for run in runs], code), [True, True, False])

    def test_nothing_is_copied_into_claude_code_while_the_studio_works_by_itself(self):
        code = """const of = []; openPanel = (from, title, under, ...rest) => { of.push(said(rest)); }; playGame = () => { of.push("plays"); };
          for (const name of Object.keys(COMMANDS)) commandPanel(name, null, "demo", ["T-0001"]);
          mendPanel = () => { of.push("Copy"); }; find([mendBox("Hurt", ["x"], "demo")], "paste/demo/x").on.click({ detail: 0 }); return of;"""
        on, off = self.ask([self.studio(dict(state="working")), self.studio(dict(state="none"), screen=False)], code)
        self.assertEqual(len(on), len(off))
        for words in on:
            self.assertNotIn("Paste it", words)
            self.assertNotIn("Copy", words)
        self.assertTrue(all("Copy" in words for words in off))

    def test_what_is_told_here_decides_nothing(self):
        self.assertEqual(set(re.findall(r'"(/api/\w+)', self.mine)), {"/api/wish", "/api/run", "/api/play", "/api/program", "/api/picture", "/api/draft", "/api/newer", "/api/models", "/api/model", "/api/pointed", "/api/pulse"})
        self.assertNotIn("fetch(", self.mine)  # all goes through send()
        self.assertIn('\nconst readOnly = (address) => fetch(address, { cache: "no-cache" });', self.page, "and this one can only read")
        self.assertEqual(self.page.count("done(answer);"), 1)


class TestSeveralWishesOneYes(PageCase):
    """Two requests or more of one game stand on one card: see requestsStop in the page."""
    HELP = """const KEY = "wait/requests/demo", press = (n, key) => find([n], key).on.click({ detail: 0, currentTarget: null }), words = (k) => find([card], k).textContent;
        for (const key of Object.keys(drafts)) delete drafts[key];
        let card = null, replies = [], posts = [], settled = null, answer = Object.assign(el("div", "answer"), { isConnected: true });
        just = open = chosen = held = null; fresh = false;
        const opens = (key) => { const stop = stops().find((x) => x.key === key); open = key; held = { stop, at: 0 }; return card = el("article", "now", ...stop.card(stop)); };
        onCard = () => ({ querySelector: () => answer }); poll = () => {}; settle = (...what) => { settled = what; };
        globalThis.fetch = async (path, ask) => { if (!ask) return new Promise(() => {}); posts.push([path, JSON.parse(ask.body)]); const [status, body] = replies.shift(); if (!status) throw Error("gone"); return { status, json: async () => body }; };
        const done = (id, tickets) => [200, { ok: true, lines: [id + ": approved", id + ": created " + tickets] }], yes = async () => { press(card, "requests/approve"); for (let i = 0; i < 60; i++) await null; };
        const reqs = s.game.demo.requests.list, item = (id) => s.waiting.find((w) => w.id === id), gone = (id, more) => { Object.assign(reqs.find((r) => r.id === id), more); s.waiting = s.waiting.filter((w) => w.id !== id); };
        const list = () => { const all = []; const walk = (n) => { if (n && n.cls === "wishes wide") all.push(n); ((n && n.kids) || []).forEach(walk); }; walk(card); return all[0]; };
        """

    def setUp(self):
        super().setUp()
        for name in ("onCard", "drawnLine"):  # a test puts its own there
            self.script = self.script.replace("\nconst %s = " % name, "\nlet %s = " % name)

    def wishes(self, n, run=None, **more):
        view = self.studio(run or {"state": "resting"})
        game = view["game"]["demo"]
        game["requests"]["list"] = [dict({
            "id": "R-000%d" % i, "status": "draft", "ready": True, "ask": "Wish %d. In my words." % i, "goal": "Gives %d." % i, "topic": "lighting", "part": "", "supersedes": "",
            "choice": {"technique": "t", "name": "Lamps %d" % i, "engine_name": "", "reason": "", "cost": ""}, "ruled_out": [], "answers": [], "tickets": [], "tickets_done": 0, "waits_for": [], "not_ready": [],
            "done_when": [{"outcome": "It is bright %d." % i, "check": "human" if i == 1 else "sim-test", "evidence": ""}], "seen": "seen%d" % i, "asked": "", "decided": "", "by": "", "reason": "", "superseded_by": ""},
            **more.get("r%d" % i, {})) for i in range(1, n + 1)]
        game["experiments"]["list"] = more.get("experiments", [])
        view["waiting"] = [GATE] * more.get("gates", 0) + [{"kind": "request", "game": "demo", "title": "Demo", "id": r["id"], "text": r["goal"], "ts": ""} for r in game["requests"]["list"] if r["ready"]]
        return view

    def look(self, view, code):
        got, = self.ask([view], self.HELP + code)
        return got

    def test_two_or_more_are_one_stop_of_the_path_and_the_words_still_count_them(self):
        code = """return [stops().map((x) => [x.key, x.title, x.id || ""]), said(standing().head), said(standing().line)];"""
        (one, *_), (three, head, line), (seven, *_) = (self.look(self.wishes(n, gates=1), code) for n in (1, 3, 7))
        self.assertEqual(one[1:], [["wait/request/demo/R-0001", "Shall this be built?", "R-0001"]])
        self.assertEqual(three[1:], [["wait/requests/demo", "Shall these three wishes be built?", ""]])
        self.assertEqual(seven[1:], [["wait/requests/demo", "Shall these seven wishes be built?", ""]])
        self.assertEqual(head, "4 things wait for you")
        self.assertIn("3 wishes", line)

    def test_what_it_costs_and_what_the_studio_has_put_in_is_seen_without_unfolding(self):
        code = "return reqs.map((r) => said(wishWords('demo', r)));"
        more = {"r1": {"needs_yes": "it takes the old map out of the game", "added": ["dragon", "mountain"]}, "r2": {"needs_yes": "", "added": []}}
        first, second, third = self.look(self.wishes(3, **more), code)
        self.assertIn("Before you say yes: It takes the old map out of the game.", first)
        self.assertIn("Not in your words, and added by the studio: dragon, mountain.", first)
        for quiet in (second, third):  # the third one comes from a server that does not know of this yet
            self.assertNotRegex(quiet, "Before you say yes|added by the studio")
        told = self.look(self.wishes(1, **more), "return said(begunLine({ slug: 'demo', id: 'R-0001', ask: 'x', goal: 'y', seen: '', game: '', added: ['dragon'] }));")
        self.assertIn("Not in your words, and added by the studio: dragon.", told, "what was begun without a card says it where it is built")

    def test_one_alone_is_folded_as_several_are(self):
        code = """reqs[0].choice = { ...reqs[0].choice, technique: "x", reason: "GodotSharp.xml: CanvasItem._Draw" };
            const all = requestCard({ w: waits("request", "demo", "R-0001"), shows: [] }), seen = [], go = (n) => { if (Array.isArray(n)) return n.forEach(go);
            if (!n || typeof n !== "object") return seen.push(n); for (const k of n.kids || []) if (n.tag !== "details" || k.tag === "summary") go(k); }; go(all); return [seen.join("|"), said(all), reqs[0].ask, reqs[0].goal];"""
        seen, all_, ask, goal = self.look(self.wishes(1), code)
        for words in (ask, goal, "Read it all", "The studio builds it"):
            self.assertIn(words, seen)
        self.assertNotIn("CanvasItem", seen)
        self.assertIn("CanvasItem", all_)

    def test_what_the_studio_offers_is_no_wish_and_stands_alone(self):
        (one, other), words = self.look(self.wishes(3, r2={"offer": True, "answers": [{"question": "Who asks?", "answer": "The studio"}]}), """return [stops().map((x) => [x.title, x.id || ""]), said(opens("wait/request/demo/R-0002"))];""")
        self.assertEqual(sorted([one, other]), [["Shall Demo get what every new game has?", "R-0002"], ["Shall these two wishes be built?", ""]])
        self.assertIn("What the studio asks", words)
        self.assertIn("Not now", words)
        self.assertNotIn("What you said", words)
        self.assertNotIn("What you answered", words)

    def test_one_yes_goes_out_for_each_with_what_the_card_has_shown_of_it_and_in_their_order(self):
        posts, title, text, decided = self.look(self.wishes(3), """opens(KEY); reqs[1] = { ...reqs[1], seen: "changed since" }; replies = [done("R-0001", "T-0001, T-0002"), done("R-0002", "T-0003"), done("R-0003", "T-0004")];
            await yes(); return [posts, settled[0], settled[1], settled[3].all.map((w) => w.id)];""")
        self.assertEqual(posts, [["/api/request", {"project": "demo", "request": "R-000%d" % i, "decision": "approve", "reason": "", "seen": "seen%d" % i}] for i in (1, 2, 3)])
        self.assertEqual((title, decided), ("You said yes to three wishes", ["R-0001", "R-0002", "R-0003"]))
        self.assertEqual(text, "It is written down. They became 4 pieces of work. Nothing in the game changes until they are built.\n"
                               "The last of it is yours: you play it once the rest is built.\nThe studio goes on with it by itself.")

    def test_among_several_it_is_said_which_one_replaces_an_older_one(self):
        text, alone = self.look(self.wishes(2), """const old = () => { const all = done("R-0002", "T-0002"); all[1].lines.push("R-0009: superseded by R-0002"); return all; };
            opens(KEY); replies = [done("R-0001", "T-0001"), old()]; await yes(); const text = settled[1]; press(card, "wish/demo/R-0001/out"); replies = [old()]; await yes(); return [text, settled[1]];""")
        self.assertIn("\n\u201cWish 2. In my words\u201d takes the place of the wish before it.\n", text)
        self.assertIn("\nIt takes the place of the wish before it.\n", alone)

    def test_what_is_taken_out_gets_no_yes_stays_open_and_is_still_out_when_the_card_is_drawn_anew(self):
        names, ids, text, no, none = self.look(self.wishes(3), """const names = []; opens(KEY); names.push(words("requests/approve")); press(card, "wish/demo/R-0002/out"); names.push(words("requests/approve"));
            opens(KEY); names.push(words("requests/approve"), words("wish/demo/R-0002/out")); const no = find([card], "wish/demo/R-0002/no").hidden;
            replies = [done("R-0001", "T-0001"), done("R-0003", "T-0002")]; await yes(); const ids = posts.map((p) => p[1].request);
            press(card, "wish/demo/R-0001/out"); names.push(words("requests/approve")); press(card, "wish/demo/R-0003/out");
            return [names, ids, settled[1], [no, find([card], "wish/demo/R-0003/no").hidden], find([card], "requests/approve").up === undefined && list() !== null];""")
        self.assertEqual(names, ["Yes, build all threeThe studio builds them", "Yes, build these twoThe studio builds them", "Yes, build these twoThe studio builds them", "Put it back", "Yes, build this oneThe studio builds it"])
        self.assertEqual(ids, ["R-0001", "R-0003"])
        self.assertIn("What you took out stays open, and waits for you.", text)
        self.assertEqual((no, none), ([False, False], True))

    def test_what_was_taken_out_is_not_forgotten_for_a_second_window_or_for_many_notes(self):
        """Else it would stand among the others again when the page is loaded anew, and the next yes would take it along."""
        both, back, many = self.look(self.wishes(3), """const kept = {}; globalThis.localStorage = { getItem: (k) => kept[k] ?? null, setItem: (k, text) => { kept[k] = text; } };
            opens(KEY); const one = card; opens(KEY); press(one, "wish/demo/R-0001/out"); press(card, "wish/demo/R-0002/out"); opens(KEY); const both = words("requests/approve");
            press(one, "wish/demo/R-0001/out"); opens(KEY); const back = words("wish/demo/R-0001/out") + ", " + words("wish/demo/R-0002/out");
            for (let i = 0; i < 30; i++) keepNote("wait/gate/demo/" + i, "a note"); opens(KEY); return [both, back, [words("wish/demo/R-0002/out"), Object.keys(drafts).length]];""")
        self.assertEqual(both, "Yes, build this oneThe studio builds it")
        self.assertEqual(back, "Take it out, Put it back")
        self.assertEqual(many, ["Put it back", 21])

    def test_each_says_when_it_was_written_as_the_card_of_one_does(self):
        view = self.wishes(2)
        view["waiting"][0]["ts"] = "2026-12-12T12:00:00.000Z"
        one, two = self.look(view, """opens(KEY); return list().kids.map((li) => li.kids[0].textContent);""")
        self.assertRegex(one, "^Written on .*2026")
        self.assertEqual(two, "")

    def test_the_no_to_one_that_was_taken_out_is_the_one_with_words_as_everywhere(self):
        self.assertEqual(self.look(self.wishes(2), """let asked = null; requestPanel = (from, ...what) => { asked = what; }; opens(KEY); press(card, "wish/demo/R-0002/out"); press(card, "wish/demo/R-0002/no"); return [asked, posts];"""), [["demo", "R-0002"], []])

    def test_when_one_is_refused_the_others_hold_and_it_is_said_which_one_and_why(self):
        why = {"ok": False, "reason": "BLOCKED [C25] C25 request contract (P1): R-0002 cannot be approved: it changed after it was read. Read it again, then decide."}
        ids, title, text, decided = self.look(self.wishes(3), """opens(KEY); replies = [done("R-0001", "T-0001"), [409, %s], done("R-0003", "T-0002")]; await yes();
            return [posts.map((p) => p[1].request), settled[0], settled[1], settled[3].all.map((w) => w.id)];""" % json.dumps(why))
        self.assertEqual((ids, title, decided), (["R-0001", "R-0002", "R-0003"], "You said yes to two wishes", ["R-0001", "R-0003"]))
        self.assertIn("\n\u201cWish 2. In my words.\u201d did not go through: it changed after it was read. Read it again, then decide.", text)
        settled, told = self.look(self.wishes(2), """opens(KEY); replies = [[409, %s], [409, %s]]; await yes(); return [settled, answer.textContent];""" % ((json.dumps(why),) * 2))
        self.assertIsNone(settled)  # the card stays, and says it
        self.assertEqual(told.count("did not go through"), 2)
        self.assertNotIn("Nothing was decided", told)

    def test_two_that_replace_the_same_older_one_say_in_plain_words_why_the_second_did_not_go_through(self):
        why = {"ok": False, "reason": "BLOCKED [C25] C25 request contract (P1): R-0002 cannot be approved: supersedes R-0009, which is not an approved request: R-0001 took its place, so name that one"}
        text, = self.look(self.wishes(2), """opens(KEY); replies = [done("R-0001", "T-0001"), [409, %s]]; await yes(); return [settled[1]];""" % json.dumps(why))
        self.assertIn("\n\u201cWish 2. In my words.\u201d did not go through: it was to take the place of an older wish, and a newer one has done that already. "
                      "It has to be written anew first, and then it asks you again", text)
        self.assertNotIn("supersedes", text)
        said = (REPO / "tools/request.py").read_text(encoding="utf-8")
        for piece in ("supersedes %s, which is not an approved request%s", ": %s took its place, so name that one"):
            self.assertIn(piece, said)  # the page knows it by these words

    def test_cut_off_in_the_middle_what_has_its_yes_has_it_and_nothing_more_goes_out(self):
        for reply in ("[0]", '[504, { error: "the tool has not finished, so it is not known whether anything changed" }]', '[503, { error: "busy" }]'):
            ids, title, text, decided, off = self.look(self.wishes(4), """opens(KEY); replies = [done("R-0001", "T-0001"), %s]; await yes();
                return [posts.map((p) => p[1].request), settled[0], settled[1], settled[3].all.map((w) => w.id), sending];""" % reply)
            self.assertEqual((ids, title, decided, off), (["R-0001", "R-0002"], "You said yes to one wish", ["R-0001"], False), reply)
            self.assertIn("\u201cWish 3. In my words.\u201d and \u201cWish 4. In my words.\u201d were not sent, and still wait for you.", text)
            self.assertIn("\u201cWish 2. In my words.\u201d: ", text)
            self.assertNotIn("did not go through", text)  # nobody knows that

    def test_what_has_its_yes_leaves_the_path_at_once_and_the_rest_is_still_there(self):
        for went, left in ((1, ["wait/requests/demo"]), (2, ["wait/request/demo/R-0003"]), (3, [])):
            self.assertEqual(self.look(self.wishes(3), """opens(KEY); const stop = requestsStop(s.waiting.slice(0, %d)); written("You said yes", "", null, stop);
                return [stops().map((x) => x.key), just.key !== KEY, putAway(), past.pop().head];""" % went), [left, True, None, "You said yes"])

    def test_what_it_replaces_and_the_experiment_it_belongs_to_are_always_seen(self):
        view = self.wishes(3, r1={"status": "approved", "ready": False}, r2={"supersedes": "R-0001"}, experiments=[
            {"id": "E-0001", "status": status, "question": "How %s?" % status, "request_ref": "R-0003", "problem": ""} for status in ("ran", "abandoned")])
        two, three = self.look(view, """opens(KEY); return list().kids.map((li) => li.kids.filter((k) => k.tag !== "details").map((k) => k.textContent).join(" "));""")
        self.assertIn("It takes the place of \u201cWish 1. In my words.\u201d. What is not finished of that one is put aside.", two)
        self.assertIn("\u201cWish 2. In my words.\u201d Gives 2.", two)
        self.assertIn("It belongs to the experiment \u201cHow ran?\u201d.", three)
        self.assertNotIn("abandoned", three)
        self.assertNotIn("Lamps", two + three)

    def test_read_it_all_has_what_the_card_of_one_shows(self):
        all_, = self.look(self.wishes(2), """opens(KEY); return [list().kids.map((li) => li.kids.find((k) => k.tag === "details").textContent)];""")
        for i, text in enumerate(all_, 1):
            for words in ("Read it all", "Gives %d." % i, "Wish %d. In my words." % i, "Lamps %d" % i, "It is bright %d." % i, "Nothing is missing from it", "Whether you want it."):
                self.assertIn(words, text)

    def test_a_card_that_stays_open_says_in_its_place_what_was_decided_elsewhere(self):
        first, after, over, more, other = self.look(self.wishes(3), """opens(KEY); const l = list(), first = l.still(stops()[0]); drawnLine = () => ({ read: true }); lastLook = new Date().toISOString();
            gone("R-0002", { status: "rejected", by: "human", ready: false }); const after = l.still(stops()[0]), over = l.kids[1].textContent, name = words("requests/approve");
            gone("R-0003", { status: "approved", ready: false }); const one = [stops()[0].key, l.still(stops()[0]), words("requests/approve")];
            reqs[0].goal = "Something else."; return [first, [after, name], over, one, l.still(stops()[0])];""")
        self.assertEqual((first, after, more, other), (True, [True, "Yes, build these twoThe studio builds them"], ["wait/requests/demo", True, "Yes, build this oneThe studio builds it"], False))
        self.assertIn("You rejected \u201cWish 2. In my words\u201d.", over)

    def test_one_that_is_being_read_stays_alone_and_comes_together_with_the_others_once_nobody_is_there(self):
        """Nothing changes under the hand. But a page that stands open overnight shows one card in the morning."""
        here, typed, later, fresh = self.look(self.wishes(3), """const first = "wait/request/demo/R-0001", keys = () => { followPath(); return [open, stops().map((x) => x.key)]; }, now = (age) => { open = chosen = first; lastLook = new Date(Date.now() - age).toISOString(); };
            drawnLine = (key) => key === open ? { read: true } : undefined; now(1000); const here = keys(); now(4e5); drafts[first] = "Not so"; const typed = keys(); delete drafts[first]; now(4e5); const later = keys();
            s.waiting = [item("R-0002")]; lastLook = new Date().toISOString(); const stays = keys()[0]; fresh = true; return [here, typed, later, [stays, ...keys()]];""")
        self.assertEqual(here, ["wait/request/demo/R-0001", ["wait/request/demo/R-0001", "wait/requests/demo"]])
        self.assertEqual(typed, here)
        self.assertEqual(later, ["wait/requests/demo", ["wait/requests/demo"]])
        self.assertEqual(fresh, ["wait/requests/demo", "wait/request/demo/R-0002", ["wait/request/demo/R-0002"]])  # the last one gets its own card when it is drawn anew

    def test_nothing_is_said_to_go_on_by_itself_where_nobody_is_at_work(self):
        text, way = self.look(self.wishes(2, {"state": "none"}), """opens(KEY); replies = [done("R-0001", "T-0001, T-0002"), done("R-0002", "T-0003")]; let begun = null; goOn = (slug, tickets) => { begun = tickets; return null; };
            await yes(); settled[2](); return [settled[1], begun];""")
        self.assertNotIn("by itself", text)
        self.assertEqual(way, ["T-0001", "T-0003"])  # what is theirs to play comes later


class TestAProgramToGiveAway(PageCase):
    def test_the_button_makes_one_and_the_page_says_only_what_is_known(self):
        """One of an earlier day, or of an hour ago, can lie there when the next one fails. So nobody says that there is none."""
        of = {"project": "demo", "since": "2026-12-31T08:00:00.000Z", "until": "", "said": [], "file": ""}
        code = "const all = drawn('games'); find(all, 'program').on.click({ detail: 0 }); return [sent.splice(0), said(all)];"
        making, failed, made, other = self.ask([self.studio(program=dict(of, **now)) for now in (
            dict(state="making"), dict(state="failed", said=["PROBLEM: the game does not build"]),
            dict(state="made", said=["Nobody has started it."], file="/x/demo.zip"), dict(state="making", project="another"))], code)
        self.assertEqual(making[0], [["/api/program", {"project": "demo"}]])
        self.assertIn("It is being made", making[1])
        self.assertIn("No program was made this time.", failed[1])
        self.assertIn("The game does not build", failed[1])
        self.assertNotIn("no program yet", failed[1])
        self.assertIn("Nobody has started it.", made[1])
        self.assertIn("It lies here: /x/demo.zip", made[1])
        self.assertNotIn("It is being made", other[1])


class TestPlaying(PageCase):
    def playing(self, **more):
        return dict({"project": "demo", "variant": "", "state": "open", "since": "2026-12-31T08:00:00.000Z", "until": "", "said": [], "bundles": 0}, **more)

    def test_the_button_opens_the_window_where_there_is_a_screen(self):
        code = "let told = ''; openPanel = (from, title, under, ...rest) => { told = said(rest); }; commandPanel('play', null, 'demo'); return [sent.splice(0), told];"
        here, idle, cloud, before = self.ask([self.studio(dict(state="working")), self.studio(dict(state="none")), self.studio(dict(state="working"), screen=False),
                                              self.studio(dict(state="none"), screen=False)], code)
        for sent, _ in (here, idle):
            self.assertEqual(sent, [["/api/play", {"project": "demo", "variant": ""}]])
        self.assertEqual(cloud[0] + before[0], [])
        self.assertIn("without a screen", cloud[1])
        self.assertIn("/playtest", before[1])

    def test_it_says_that_the_window_is_open_and_asks_afterwards_how_it_was(self):
        shut = self.playing(state="closed", until="2026-12-31T08:20:00.000Z", variant="E-0001/a", said=["PROBLEM: a sound is missing"], bundles=2)
        code = """const all = drawn('playing'), words = said(all), b = find(all, 'played/send');
          if (b) { howBox.area.value = "Good, but slow"; b.on.click({ detail: 0 }); } return [words, sent.splice(0), drawn('playing') === null];"""
        opened, closed, failed = self.ask([self.studio(dict(state="working"), playing=p) for p in (self.playing(), shut, self.playing(state="failed", since="b", said=["PROBLEM: no Godot"]))], code)
        self.assertIn("The game is open", opened[0])
        self.assertIn("Click into its window", opened[0])  # on Windows it is seen, and the keys still go to this page
        self.assertIn("When you close the game, you can say here how it was", opened[0])  # not this page
        self.assertEqual(opened[1:], [[], False])
        self.assertIn("How was it?", closed[0])
        self.assertIn("a sound is missing", closed[0])
        self.assertIn("You marked 2 moments with F9.", closed[0])
        self.assertNotIn("PROBLEM", closed[0] + failed[0])
        self.assertIn("The game could not be played", failed[0])
        self.assertIn("Tell the studio that it could not be played.", failed[0])
        self.assertNotIn("The game reported", failed[0])  # there was none that could have
        (route, body), = closed[1]
        self.assertEqual((route, body), ("/api/wish", {"project": "demo", "kind": "played", "title": "", "about": "E-0001/a", "text": "Good, but slow"}))
        self.assertEqual(wish.problems_of(body["text"], body["kind"], body["title"], body["about"]), [])
        self.assertTrue(closed[2])  # it is asked once

    def test_a_second_press_while_the_window_is_open_does_not_hide_how_it_goes_on(self):
        """The server refuses a second window. Then the first one is closed, and the page has to ask how it was."""
        code = """const words = () => said(drawn('playing')); playSaid = el("div"); studio.playing = null; send = () => {};
          playGame(null, 'demo'); const of = [words()];
          studio.playing = { project: 'demo', variant: '', state: 'open', since: 'a', until: '', said: [], bundles: 0 }; of.push(words());
          playGame(null, 'demo'); playSaid.replaceChildren("One window at a time."); of.push(words());
          studio.playing = { ...studio.playing, state: 'closed', until: '2026-12-31T08:20:00.000Z' }; of.push(words());
          playGame(null, 'demo'); of.push(words()); return of;"""
        pressed, opened, again, closed, anew = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("Play the game", pressed)
        self.assertIn("The game is open", opened)
        self.assertIn("The game is open", again)
        self.assertIn("One window at a time.", again)
        self.assertIn("How was it?", closed)
        self.assertNotIn("One window at a time.", closed)  # that was said of the window before
        self.assertIn("Play the game", anew)

    def test_a_refusal_is_said_without_the_signs_of_the_tool(self):
        code = """const of = [];
          for (const reason of ["STOP the plan changed.", "BLOCKED [C27] the plan changed.", "The plan changed."]) {
            fetch = async () => ({ ok: false, json: async () => ({ ok: false, reason }) });
            const [play, , told] = playRow("demo", "E-0001/a").kids; play.on.click({ detail: 0 }); await new Promise((r) => setTimeout(r, 5)); of.push(told.say()); }
          return of;"""
        self.assertEqual(self.ask([self.studio(dict(state="resting"))], code)[0], ["The plan changed."] * 3)

    def test_what_was_typed_about_playing_is_still_there_after_the_next_time(self):
        code = """const shut = (since) => {
            studio.playing = { project: 'demo', variant: '', state: 'closed', since, until: '', said: [], bundles: 0 };
            return find(drawn('playing'), 'played/send'); };
          shut('a'); howBox.area.value = "It is too"; howBox.area.on.input();
          const b = shut('b'), kept = howBox.area.value; b.on.click({ detail: 0 });
          return [kept, sent.length, drawn('playing') === null, shut('c') && howBox.area.value];"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code), [["It is too", 1, True, ""]])

    # what the grove, the desk and the sky hold of the sketch, and what can be pressed there
    SKETCH = """const at = "2026-12-31T08:00:00Z", now = new Date().toISOString(), g = studio.games[0];
          const see = () => { const all = drawn("games"), box = find(all, "sketch/demo"); return { words: said(all), play: !!box, large: !!box && box.cls.includes("go"), room: !!find(all, "sketch/demo/words"), game: !!find(all, "play") }; };
          const img = (nodes) => { for (const n of [nodes].flat(Infinity)) { if (n && n.tag === "img") return n.src; const deep = n && Array.isArray(n.kids) && img(n.kids); if (deep) return deep; } return ""; };
          const there = { ticket: "T-0001", state: "there", since: at, at, film: null };
        """

    def test_while_the_first_sketch_is_made_the_page_says_so_and_promises_no_time(self):
        code = self.SKETCH + """g.built = false; g.sketch = { ticket: "T-0001", state: "making", since: now, at: "", film: null }; const quiet = [see(), img(drawn("games"))];
          g.chosen = { name: "b", at }; const chosen = [see(), img(drawn("games"))];
          g.sketch.since = at; const late = see().words; studio.run.state = "ended"; return [quiet, chosen, late, see().words];"""
        (quiet, none), (chosen, picture), late, ended = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("A first sketch of your game is being made. You can play it in a few minutes.since ", quiet["words"])
        self.assertEqual((quiet["play"], quiet["room"], quiet["game"], none), (False, False, False, ""))  # the game itself is only what every game begins as
        self.assertIn("A first sketch of your game is being made.", chosen["words"])
        self.assertTrue(picture.startswith("/api/draft?project=demo&name=b"))
        self.assertIn("It takes longer than usual.", late)
        self.assertIn("It goes on when the studio is at work again.", ended)
        self.assertNotIn("few minutes", late + ended)

    def test_without_anything_of_the_game_itself_no_button_opens_the_small_game_of_the_template(self):
        code = self.SKETCH + """g.title = "Pond"; const keys = ["play", "program"], has = () => keys.map((k) => !!find(drawn("games"), k)).concat(!!find(drawn("title"), "title/play"));
          studio.program = null; g.built = false; const none = has(); g.built = true; return [none, has()];"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code)[0], [[False] * 3, [True] * 3])

    def test_who_has_answered_the_first_form_is_told_what_comes_and_when(self):
        code = self.SKETCH + """past.push({}); const ago = (min) => new Date(Date.now() - min * 6e4).toISOString(), end = (min, pictures, its, run = {}) => { Object.assign(studio.run, { state: "working", paused: "", stuck: false }, run);
            g.to_come = { since: ago(min), pictures, sketch: its !== null }; g.sketch = its ? { ticket: "T-0001", state: "making", since: ago(its), at: "", film: null } : null; return ending([])[2]; };
          const got = [end(1, true, 0), end(1, true, null), end(7, false, 2), end(12, true, 8), end(40, true, 35), end(1, true, 0, { paused: at }), end(1, true, 0, { state: "failed" }), end(1, true, 0, { state: "asking" }), end(1, true, 0, { stuck: true })];
          studio.run.stuck = false; g.to_come = null; return [...got, ending([])[2], ending([{ quiet: false }])];"""
        both, pictures, plays, late, over, held, failed, asking, stuck, nothing, waits = self.ask([self.studio(dict(state="working"))], code)[0]
        close = " You can close this page meanwhile."
        self.assertEqual(both, "Three pictures of your game come in about five minutes, and something to play in about a quarter of an hour." + close)
        self.assertEqual(pictures, "Three pictures of your game come in about five minutes." + close)
        self.assertEqual(plays, "Something to play comes in about a quarter of an hour." + close)
        self.assertEqual(late, "Three pictures of your game come in a few minutes, and so does something to play." + close)
        self.assertEqual([over, held, failed, asking, stuck, nothing], [""] * 6)
        self.assertEqual(waits, ["Then you are done.", "Nothing else waits for your yes or no."])

    def test_a_sketch_that_is_there_is_shown_played_and_talked_about_in_the_place_of_the_game(self):
        code = self.SKETCH + """g.built = false; g.sketch = there; const first = [see(), img(drawn("games")), said([sketchWords()])];
          const room = find(drawn("games"), "sketch/demo/words"), same = room === find(drawn("games"), "sketch/demo/words");
          find(drawn("games"), "sketch/demo/send").on.click({ detail: 0 }); const empty = sent.length;
          room.value = " A bigger bee "; room.on.input(); find(drawn("games"), "sketch/demo/send").on.click({ detail: 0 });
          const told = [sent.splice(0), room.value, see().words, said([sketchWords()])];
          find(drawn("games"), "sketch/demo").on.click({ detail: 0 }); return [first, same, empty, told, sent.splice(0), said(drawn("playing"))];"""
        (first, picture, sky), same, empty, (wishes, left, words, later), played, desk = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("You can play your game for the first time.", sky)
        self.assertTrue(picture.endswith("&sketch=1"))
        self.assertIn("This is a quick sketch. It shows how your game plays and looks, and the real game grows out of it.What would you like to be different?", first["words"])
        self.assertEqual((first["play"], first["large"], first["room"], first["game"]), (True, True, True, False))
        self.assertTrue(same)  # drawn anew it would lose the place in the words that somebody is writing
        self.assertEqual(empty, 0)
        (route, body), = wishes
        self.assertEqual((route, body), ("/api/wish", {"project": "demo", "kind": "played", "title": "", "about": "T-0001", "text": "A bigger bee"}))
        self.assertEqual(wish.problems_of(body["text"], body["kind"], body["title"], body["about"]), [])
        self.assertEqual((left, later), ("", ""))
        self.assertIn("It is sent. The studio comes to it by itself.", words)
        self.assertEqual(played, [["/api/play", {"project": "demo", "sketch": True}]])
        self.assertIn("The sketch of ", desk)

    def test_what_the_studio_has_assumed_stands_right_above_the_room_for_what_should_be_different(self):
        code = self.SKETCH + """g.sketch = { ...there, assumed: ["A round ends after a minute.", "The <b>mouse</b> steers."] }; const grove = see().words;
          studio.playing = { project: "demo", variant: "", sketch: true, state: "closed", since: "a", until: "", said: [], bundles: 0 }; const desk = said(drawn("playing")), beside = see().words;
          studio.playing = null; talk.here = false; g.sketch = there; return [grove, desk, beside, see().words];"""
        grove, desk, beside, nothing = self.ask([self.studio(dict(state="working"))], code)[0]
        what = "What the studio has assumed:A round ends after a minute.The <b>mouse</b> steers."
        self.assertIn(what + "What would you like to be different?", grove)
        self.assertIn(what, desk)
        self.assertNotIn(what, beside)  # once is enough
        self.assertNotIn("assumed", nothing)

    def test_after_its_window_was_closed_there_is_one_room_for_words(self):
        code = self.SKETCH + """g.sketch = there; const room = find(drawn("games"), "sketch/demo/words"); room.value = "A bigger"; room.on.input();
          const stands = (state, since) => { studio.playing = { project: "demo", variant: "", sketch: true, state, since, until: "", said: [], bundles: 0 }; const all = drawn("playing"); return [all && said(all), all && find(all, "sketch/demo/words") && howBox.area.value, see().room]; };
          const open = stands("open", "a"), closed = stands("closed", "a"); find(drawn("playing"), "played/away").on.click({ detail: 0 });
          const away = [drawn("playing"), see().room, find(drawn("games"), "sketch/demo/words").value];
          drawn("games"); document = { activeElement: sketchTalk.box.area }; const writing = stands("closed", "b"); return [open, closed, away, writing];"""
        opened, closed, away, writing = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("The sketch is open", opened[0])
        self.assertTrue(opened[2])
        self.assertIn("What would you like to be different?", closed[0])
        self.assertNotIn("How was it?", closed[0])
        self.assertEqual(closed[1:], ["A bigger", False])
        self.assertEqual(away, [None, True, "A bigger"])
        self.assertEqual(writing, [None, None, True])  # nothing is taken from under the hands of somebody who writes beside the sketch

    def test_a_sketch_that_is_done_is_no_piece_of_work_that_is_done(self):
        code = self.SKETCH + """g.sketch = there; const s = studio.game.demo, t = (id, kind, stage) => ({ id, kind, stage, title: "x", request_ref: "", experiment_ref: "" }), work = () => fronts("demo").find((f) => f[0] === "work")[2];
          s.tickets.list = [t("T-0001", "sketch", "done")]; const alone = work(); g.sketch = null; const gone = work(); s.tickets.list.push(t("T-0002", "code", "ready")); return [alone, gone, work()];"""
        self.assertEqual(self.ask([self.studio(dict(state="asked"))], code)[0], ["A sketch to play", "Nothing to build yet", "0 of 1 done"])

    def test_once_the_game_has_a_picture_of_its_own_the_sketch_is_one_quiet_line(self):
        code = self.SKETCH + """g.sketch = there; g.picture = at; const quiet = see(), picture = img(drawn("games")); studio.screen = false; const cloud = see(); g.picture = ""; g.built = false; return [quiet, picture, cloud, see(), said([sketchWords()])];"""
        quiet, picture, gone, cloud, sky = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("Its first sketch is still here.Play the sketch", quiet["words"])
        self.assertEqual((quiet["play"], quiet["large"], quiet["room"], quiet["game"], "sketch=1" in picture), (True, False, False, True, False))
        self.assertNotIn("sketch", gone["words"])
        self.assertEqual((cloud["play"], cloud["room"]), (False, True))
        self.assertIn("There is no button to play it, because there is no screen here", cloud["words"])
        self.assertIn("You can see your game for the first time.", sky)

    def test_a_picture_from_before_the_last_change_of_the_sketch_says_so(self):
        """It can be played before there is a new one: without a graphics card that takes minutes (tools/ticket.py)."""
        code = self.SKETCH + """const one = { id: "T-0001", what: "", sketch: true, ts: at, at, film: null }, words = () => [lookOf(g), largeOf(g, one)].map((look) => said([look.kids.at(-1).kids[0]]));
          g.sketch = { ...there }; const usual = words(); g.sketch.older = one.older = true; return [usual, words()];"""
        (small, large), older = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertEqual(small, "The first sketch")
        self.assertNotIn("changed", large)
        self.assertRegex(older[0], r"^The first sketch, as it looked .*\d\d:\d\d.*\. It was changed after that\.$")
        self.assertRegex(older[1], r"^The first sketch This is how it looked .*\d\d:\d\d.*, and it was changed after that\.$")

    def test_what_somebody_writes_about_the_sketch_stays_and_can_be_sent_when_the_sketch_goes(self):
        code = self.SKETCH + """g.sketch = there; const room = () => find(drawn("games"), "sketch/demo/words"), box = room(), same = []; box.value = "Less rain"; box.on.input();
          g.sketch = { ...there, ticket: "T-0002" }; same.push(room() === box); g.picture = at; same.push(room() === box); g.picture = ""; g.sketch = { ...there, state: "making" }; same.push(room() === box); g.sketch = null; same.push(room() === box); const gone = see().words;
          sketchTalk = null; const reloaded = room().value; find(drawn("games"), "sketch/demo/send").on.click({ detail: 0 });
          return [same, gone, reloaded, sent, see().room];"""
        same, gone, reloaded, sent, after = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertEqual((same, reloaded, after), ([True] * 4, "Less rain", False))
        self.assertIn("The sketch cannot be played any more. You can still send what you wrote.", gone)
        self.assertEqual([body["text"] for _, body in sent], ["Less rain"])

    def test_a_click_on_play_the_sketch_counts_also_right_after_the_card_was_drawn(self):
        code = self.SKETCH + """g.sketch = there; find(drawn("games"), "sketch/demo").on.click({ detail: 1, timeStamp: performance.now() }); return sent;"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code)[0], [["/api/play", {"project": "demo", "sketch": True}]])

    def test_the_sky_speaks_of_the_first_time_until_the_window_of_the_sketch_was_open_wherever_it_was_opened(self):
        code = self.SKETCH + """g.sketch = there; g.built = false; const sky = (state, since = now) => { studio.playing = state && { project: "demo", variant: "", sketch: true, state, since, until: "", said: [], bundles: 0 }; drawn("playing"); return !!sketchWords(); };
          return [sky(null), sky("open", "2026-12-30T08:00:00Z"), sky("starting"), sky("failed"), sky("open"), sky(null)];"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code)[0], [True, True, True, True, False, False])  # the second is the window of an older sketch

    def test_the_first_time_is_over_once_there_is_something_of_the_game_itself(self):
        code = self.SKETCH + """g.sketch = there; studio.news = [{ ts: now, project: "demo", kind: "sketch.there", id: "T-0001", text: "A first sketch to play" }]; since = "";
          return [false, true].map((built) => { g.built = built; return [said(drawn("news")), !!sketchWords()]; });"""
        (first, sky), (later, quiet) = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("You can play your game for the first time", first)
        self.assertNotIn("first time", later)
        self.assertIn("Its first sketch is there", later)
        self.assertEqual((sky, quiet), (True, False))

    def test_a_moment_that_was_marked_in_a_sketch_is_not_said_to_be_kept_with_the_game(self):
        code = self.SKETCH + """g.sketch = there; return [1, 2].map((bundles) => { studio.playing = { project: "demo", variant: "", sketch: true, state: "closed", since: "a", until: "", said: [], bundles }; return said(drawn("playing")); });"""
        (one, two), (runs, _) = self.ask([self.studio(), self.studio(dict(state="working"))], code)
        self.assertIn("You marked 1 moment with F9. It is kept with the sketch, and thrown away with it. So say it in words too.", one)
        self.assertIn("They are kept with the sketch", two)
        self.assertIn("The studio looks at it.", runs)  # as a word about the sketch (tools/whats_next.py)

    def test_the_picture_of_the_game_stands_in_its_panel(self):
        code = "globalThis.encoded = lookOf({ slug: 'a&b', picture: '2026-12-31T08:00:00Z' }); return [encoded.kids[0].src, encoded.kids[0] === lookOf({ slug: 'a&b', picture: '2026-12-31T08:00:00Z' }).kids[0], lookOf({ slug: 'a', picture: '' })];"
        src, same, none = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertEqual(src, "/api/picture?project=a%26b&at=2026-12-31T08%3A00%3A00Z")
        self.assertTrue(same)  # drawn anew it would flicker
        self.assertIsNone(none)

    def test_until_there_is_a_picture_of_the_game_the_one_that_they_chose_stands_there(self):
        code = """const g = { slug: "a&b", title: "Pond", picture: "", chosen: { name: "b", at: "2026" } }, one = lookOf(g), same = lookOf(g).kids[0] === one.kids[0];
          return [one.kids[0].src, one.kids[0].alt, said(one.kids[1].kids[0]), same, lookOf({ ...g, picture: "2026-12-31T08:00:00Z" }).kids[0].src.split("?")[0]];"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code), [
            ["/api/draft?project=a%26b&name=b&at=2026", "The picture that you chose for Pond", "This is how it is to look", True, "/api/picture"]])

    def test_the_picture_stands_where_the_person_judges_the_game(self):
        """At its gate, where they are asked how it was to play, and in the grove: each place has a picture of its own, with its time and words."""
        ask = dict(id="Q-000001", project="demo", title="How was it?", state="open", text="", fields=[], play="game", about=[], asked="", answers={}, said=[], answered="", outcome="", closed="", seen="", changed=False, shown=[])
        code = """studio.games[0].picture = s.look;
          const w = { game: "demo", id: "Q-000001", kind: "question", title: "Demo" }, img = (nodes) => { for (const n of [nodes].flat(Infinity)) { if (n && n.tag === "img") return n; const deep = n && Array.isArray(n.kids) && img(n.kids); if (deep) return deep; } return null; };
          studio.playing = { project: "demo", variant: "", state: "closed", since: "x", until: "", said: [], bundles: 0 };
          const all = [img(gateCard({ w: s.gate, shows: [] })), img(questionCard({ w, shows: [] })), img(drawn("playing")), img(lookOf(studio.games[0]))];
          return [new Set(all).size, all.map((i) => i && [i.loading, /^The window of .*, as the game looked .+/.test(i.alt)])];"""
        with_, without = self.ask([self.studio(dict(state="resting"), questions=[ask], gate=GATE, look=look) for look in ("2026-12-31T08:00:00Z", "")], code)
        self.assertEqual(with_, [4, [["lazy", True]] * 4])
        self.assertEqual(without, [1, [None] * 4])
        order = """studio.games[0].picture = s.look; const seen = [];
          const walk = (n) => { if (Array.isArray(n)) return n.forEach(walk); if (n === "Play the game" || n && n.tag === "img") seen.push(n.tag || n); if (n && n.kids) walk(n.kids); };
          walk(gateCard({ w: s.gate, shows: [] })); walk(questionCard({ w: { game: "demo", id: "Q-000001", kind: "question", title: "Demo" }, shows: [] })); return seen;"""
        shown = self.ask([self.studio(dict(state="resting"), questions=[ask], gate=GATE, look="2026-12-31T08:00:00Z")], order)[0]
        self.assertEqual(shown, ["Play the game", "img"] * 2)  # a picture above it would hide the button on a low screen

    def test_the_card_of_a_stage_shows_three_parts_for_the_person_and_folds_the_record(self):
        brief = "# Is the village good enough to go on?\n\n## What is new since your last yes\n- A lamp\n\n## The whole record\nWritten by the producer (C19).\n\n## Evidence\nT-0002"
        code = """const g = stateOf("demo").gates.stages; g.slice = { ...g.slice, state: "waiting", ts: "", note: "", by: "", brief: s.brief };
          const seen = [], go = (n) => { if (Array.isArray(n)) return n.forEach(go); if (!n || typeof n !== "object") return seen.push(n); for (const k of n.kids || []) if (n.tag !== "details" || n.open || k.tag === "summary") go(k); };
          go(gateCard({ w: s.gate, shows: [] })); return [gateStop(s.gate).title, gateStop(s.gate).kind, seen.join("|")];"""
        (title, kind, seen), (plain, _, older) = self.ask([self.studio(dict(state="resting"), gate=GATE, brief=text) for text in (brief, "# Gate brief: slice gate, Demo\n\nT-0002 is in.")], code)
        self.assertEqual((title, kind, plain), ("Is the village good enough to go on?", "Decision 2 of 4", "Is Demo good enough to go on?"))
        for words in ("What is new since your last yes|A lamp", "The whole record"):
            self.assertIn(words, seen)
        for words in ("C19", "T-0002"):
            self.assertNotIn(words, seen)
        self.assertIn("T-0002 is in.", older)  # one that was written before has nothing for the person alone, so nothing of it is hidden

    def test_nowhere_does_the_person_read_of_a_gate(self):
        said_ = [text for line in self.script.split("\n") if not line.lstrip().startswith(("/*", "//")) for text in re.findall(r'"((?:[^"\\\n]|\\.)*)"', line)]
        self.assertEqual({text for text in said_ if " " in text and re.search(r"(?i)(?<![/\w])gates?\b", text)}, {" gate requested", " gate, in the answer to Q-"})  # these two are looked for in the log

    def test_a_card_that_stays_open_shows_the_newest_picture(self):
        """The card itself stays as it was read. An old picture on it would be judged for the game as it is now."""
        code = """const box = (n) => n && (n.cls === "look-now" ? n : [n].flat(Infinity).concat(n.kids || []).filter((k) => k !== n).map(box).find(Boolean));
          studio.games[0].picture = s.looks[0]; const on = box(gateCard({ w: s.gate, shows: [] })), img = () => on.kids.length && on.kids[0].kids[0], seen = [img()];
          for (const look of s.looks) { studio.games[0].picture = look; on.draw(); seen.push(img()); }
          return [seen[0] === seen[1], seen.map((i) => i && i.src.split("at=")[1])];"""
        same, seen = self.ask([self.studio(dict(state="resting"), gate=GATE, looks=["2026-12-31T08:00:00Z", "2026-12-31T09:00:00Z", ""])], code)[0]
        self.assertTrue(same)
        self.assertEqual(seen, ["2026-12-31T08%3A00%3A00Z"] * 2 + ["2026-12-31T09%3A00%3A00Z", 0])

    def test_who_writes_or_reads_below_the_picture_of_an_open_card_keeps_their_place_when_it_comes(self):
        """A first picture pushed the note that somebody was writing out of the window. And who stood on the button of the film stood nowhere."""
        code = "render = function render() {" + self.script.split("\nfunction render() {")[1].split("\n}")[0] + """};
          CSS = { escape: String }; sections.length = 0; followPath = showDrawer = looked = syncWrites = reading = arrange = () => null; Object.assign(SHEET, { ...PAGE, by: () => null }); globalThis.innerHeight = 800;
          const out = [], at = (top) => ({ isConnected: true, dataset: {}, top, getBoundingClientRect() { return { top: this.top }; } });
          for (const [note, brief, writes, onFilm] of [[300, 200, true], [300, -50, false], [900, 200, false], [300, 200, false, true]]) {
            const a = at(note), b = at(brief), film = at(0), card = { contains: (n) => n === a || n === film }, focus = [];
            film.dataset.key = "film/gate/demo/";
            const look = { nextElementSibling: b, closest: () => card, contains: (n) => n === film, draw() { a.top += 328; b.top += 328; document.activeElement = onFilm ? null : document.activeElement; return true; } };
            globalThis.scrollBy = ({ top }) => { a.top -= top; b.top -= top; };
            globalThis.scrollY = 500;
            document = { activeElement: onFilm ? film : writes ? a : {}, documentElement: { scrollHeight: 9000 }, querySelectorAll: (what) => what === ".look-now" ? [look] : [], getElementById: () => ({ querySelectorAll: () => [] }),
              querySelector: (what) => what === ".look-now" ? look : what };
            focusOn = (n) => focus.push(n) > 0;
            render(); out.push([a.top, b.top, focus]);
          } return out;"""
        wrote, read, top, film = self.ask([self.studio(dict(state="resting"))], code)[0]
        self.assertEqual(wrote, [300, 200, []])
        self.assertEqual(read, [300, -50, []])
        self.assertEqual(top, [1228, 528, []], "who looks at the top of the card sees the picture come")
        self.assertEqual(film[2], ['[data-key="film/gate/demo/"]'])

    def test_a_sketch_that_was_made_before_their_answers_says_so(self):
        code = self.SKETCH + """const idea = () => see().words.includes("Made from your idea alone. Your answers are not in it yet."), got = [];
          for (const alone of [true, false]) { g.sketch = { ...there, alone }; got.push(idea()); g.picture = at; got.push(idea()); g.picture = ""; g.sketch = { ...there, state: "making", alone }; got.push(idea()); } return got;"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code)[0], [True] * 3 + [False] * 3)

    def test_what_went_wrong_in_the_window_of_the_sketch_is_said_also_to_who_writes_beside_it(self):
        code = self.SKETCH + """g.sketch = there; const room = find(drawn("games"), "sketch/demo/words"); room.value = "A bigger"; document = { activeElement: sketchTalk.box.area };
          const closed = (since, project = "demo") => { studio.playing = { project, variant: "", sketch: true, state: "closed", since, until: "", said: ["PROBLEM: the bee is gone"], bundles: 0 }; const desk = drawn("playing"); return [!!desk, see().words.includes("The game reported a problem:the bee is gone")]; };
          const writing = closed("a"), places = () => { const room = drawn("games"), all = JSON.stringify(room, (k, v) => k === "on" ? undefined : v); return all.indexOf("the bee is gone") > all.indexOf("sketch/demo/send"); }, below = [places()];
          g.picture = at; below.push(places()); const quiet = closed("a"); g.picture = ""; const other = closed("b", "another");
          closed("c"); find(drawn("games"), "sketch/demo/send").on.click({ detail: 0 }); const sent = see().words.includes("the bee is gone");
          document = { activeElement: null }; return [writing, quiet, other, sent, closed("d"), below];"""
        self.assertEqual(self.ask([self.studio(dict(state="working"))], code)[0], [[False, True], [False, True], [True, False], False, [True, False], [True, True]])

    def test_a_film_plays_once_by_itself_and_then_rests_on_the_picture(self):
        code = """
          let calm = s.calm, now = 0; const eyes = new Map(), next = [], fetched = [], plain = el, made = [], out = [];
          el = (...a) => { const n = plain(...a); Object.defineProperty(n, "textContent", { writable: true, value: "" });
            n.isConnected = true; n.drawn = []; const on = n.addEventListener, cls = new Set();
            n.classList = { add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c) };
            n.addEventListener = (kind, does) => { const was = n.on[kind]; on.call(n, kind, was ? () => { was(); does(); } : does); };
            n.getContext = () => ({ drawImage: (_, ...at) => n.drawn.push(at.slice(0, 4).join(" ")) }); return n; };
          globalThis.matchMedia = () => ({ matches: calm });
          const watched = [];
          globalThis.IntersectionObserver = class { constructor(f) { this.f = f; } unobserve() {}
            observe(img) { watched.push(img); eyes.set(img, (yes) => this.f([{ isIntersecting: yes }])); } };
          globalThis.Image = class { set src(to) { fetched.push(to); } naturalWidth = 640; naturalHeight = 360;
            async decode() { if (s.broken) throw new Error("no picture"); } };
          globalThis.requestAnimationFrame = (f) => next.push(() => f(now));
          globalThis.setTimeout = (f, wait) => next.push(() => { now += wait; f(); });
          const settle = async () => { for (let i = 0; i < 9; i++) await null; };
          const run = async (most = 99) => { await settle(); while (next.length && most--) { next.shift()(); await settle(); } };
          const game = (slug) => ({ slug: slug + s.calm + s.broken, picture: "2026-12-31T08:00:00Z", film: { moments: 3, across: 2, rate: 10 } });
          const look = (slug, place) => { const [img, canvas, words] = lookOf(game(slug), place).kids; return { img, canvas, again: words.kids.at(-2), see: eyes.get(img) }; };
          const away = (c) => c.hidden || c.classList.contains("over"), tell = (f) => out.push([f.again.textContent, away(f.canvas), f.canvas.drawn.length, fetched.length]);
          const press = (f) => f.again.on.click({ detail: 0 });
          const a = look("a", "grove"), b = look("b", "grove"), other = look("a", "gate");
          tell(a); a.see(true); b.see(true); other.see(true); await run(2); tell(a); tell(b);
          await run(); tell(a); tell(b); tell(other); out.push([[...a.canvas.drawn], now, look("a", "grove").canvas === a.canvas, next.length]);
          press(a); await run(3); press(a); await run(); tell(a);
          press(a); await run(3); a.canvas.on.click(); await run(); tell(a);
          press(a); await run(3); tell(a); press(b); await run(3); tell(a); press(b); await run();
          const c = look("c", "grove"); c.img.on.error(); await run(); const bare = [away(c.canvas), watched.at(-1) === c.canvas, [...c.canvas.drawn]];
          eyes.get(c.canvas)(true); await run(); out.push([...bare, c.canvas.drawn.length, away(c.canvas)]);
          return out;"""
        kinds = [self.studio(dict(state="working"), calm=calm, broken=broken) for calm, broken in ((0, 0), (1, 0), (0, 1))]
        plain, calm, broken = self.ask(kinds, code)
        self.assertEqual(plain[0], ["Watch it moving", True, 0, 0], "nothing is fetched before it is seen")
        self.assertEqual(plain[1:3], [["Stop", False, 1, 1], ["Watch it moving", True, 0, 1]], "one after the other")
        self.assertEqual(plain[3:6], [["Watch again", True, 3, 2], ["Watch again", True, 3, 2], ["Watch it moving", True, 0, 2]],
                         "once, although the game stands in two places")
        self.assertEqual(plain[6], [["0 0 320 180", "320 0 320 180", "0 180 320 180"], 600, True, 0], "at rest nothing runs")
        bare = [False, True, ["0 180 320 180"]]  # its last moment, before it was watched: who wants less movement saw an empty frame until then
        self.assertEqual((plain.pop(), calm.pop()), ([*bare, 4, False], [*bare, 1, False]), "without a picture the film stands alone, and rests on its last moment")
        broken.pop()
        self.assertEqual([one[:2] + one[3:] for one in plain[7:]], [["Watch again", True, 2]] * 2 + [["Stop", False, 2], ["Watch again", True, 2]],
                         "stopped, or when another one begins, it goes over into the picture")
        self.assertIn(".look canvas.over { opacity: 0; transition: opacity .6s; pointer-events: none; }", self.page, "and nobody presses on what is not seen")
        self.assertEqual(calm[:6], [["Watch it moving", True, 0, 0]] * 6, "who asked for less movement")
        self.assertEqual(calm[7][0::3], ["Watch again", 1], "and it moves when they ask for it")
        self.assertEqual([one[1:3] for one in broken[:6]], [[True, 0]] * 6, "without a film there is the picture")

    def test_the_film_is_saved_as_a_file_twice_through_and_only_where_the_browser_can(self):
        code = """
          const plain = el, drawn = [], files = [], tapes = [], out = []; let big = null;
          el = (...a) => { const n = plain(...a); Object.defineProperty(n, "textContent", { writable: true, value: "" });
            n.getContext = () => ({ drawImage: (_, ...at) => { big = n; drawn.push(at.join(" ")); } }); n.click = () => files.push([n.href, n.download]);
            if (s.can) n.captureStream = () => ({ getTracks: () => [{ stop() { out.push("stopped"); } }] }); return n; };
          globalThis.IntersectionObserver = class { observe() {} unobserve() {} };
          globalThis.Image = class { naturalWidth = 640; naturalHeight = 360; async decode() {} };
          document = { hidden: false };
          globalThis.setTimeout = (f) => { document.hidden = drawn.length === 1 && !out.includes("pause"); Promise.resolve().then(f); };  // somebody looks at another page for a moment
          globalThis.URL = { createObjectURL: (film) => film.type + " " + film.size, revokeObjectURL() {} };
          globalThis.MediaRecorder = class { constructor(stream, how) { Object.assign(this, { stream, mimeType: how.mimeType }); tapes.push(this); }
            static isTypeSupported(kind) { return !!s.can && kind.startsWith(s.can); }
            start() { this.at = drawn.length; } pause() { out.push("pause"); } resume() { out.push("resume"); }
            stop() { out.push(this.at, drawn.length); if (!s.broken) this.ondataavailable({ data: "film" }); this.onstop(); } };
          const g = { slug: "a" + s.can + s.broken, title: 'Frog: "the" pond', picture: "2026-12-31T12:00:00Z", film: { moments: 3, across: 2, rate: 10 } };
          const save = lookOf(g).kids[2].kids.at(-1);
          if (!save.hidden) { save.on.click({ detail: 0 }); out.push(save.textContent); save.on.click({ detail: 0 });
            for (let i = 0; i < 200; i++) await null; }
          return [save.hidden, files, out, tapes.length, drawn.slice(0, 4), big && [big.width, big.height], save.textContent];"""
        on = dict(state="working")
        mp4, webm, none, broken = self.ask([self.studio(on, can=can, broken=b) for can, b in (("video/mp4", 0), ("video/webm", 0), ("", 0), ("video/mp4", 1))], code)
        frames = ["0 0 320 180 0 0 640 360", "320 0 320 180 0 0 640 360", "0 180 320 180 0 0 640 360", "0 0 320 180 0 0 640 360"]
        self.assertEqual(mp4, [False, [["video/mp4 4", "Frog the pond 2026-12-31.mp4"]], ["Saving\u2026", "pause", "resume", 0, 6, "stopped"], 1, frames, [640, 360], "Save the film"])
        self.assertEqual(webm[1], [["video/webm 4", "Frog the pond 2026-12-31.webm"]])
        self.assertEqual((none[0], none[1]), (True, []))
        self.assertIn(".look:has(> img[hidden]):not(:has(.link:not([hidden]))) { display: none; }", self.page, "without that button the film still shows")
        self.assertEqual((broken[1], broken[-1]), ([], "It could not be saved. Try again"))


if __name__ == "__main__":
    unittest.main()
