"""The cards that wait for the person: questions, plans of experiments, picks. The page's own functions run in node, on a
page made of nothing but the few parts they use. What can be seen is judged by looking at the page.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE = (REPO / "dashboard" / "static" / "index.html").read_text(encoding="utf-8")
SCRIPT = PAGE.split("\n<script>\n")[1].split("\n</script>\n")[0]

# A page without a browser: an element knows its words, its parts and what is to happen when it is pressed.
FAKE = r"""
class El {
  constructor(tag, cls = "") { Object.assign(this, { tag, tagName: tag.toUpperCase(), className: cls, kids: [], dataset: {}, at: {}, on: {}, value: "", defaultValue: "" }); }
  get children() { return this.kids.filter((k) => k instanceof El); }
  get firstChild() { return this.kids[0]; }
  get textContent() { return this.kids.map((k) => k instanceof El ? k.textContent : k).join(""); }
  set textContent(words) { this.kids = [String(words)]; }
  append(...more) { for (const k of more.flat(Infinity)) if (k !== null && k !== undefined) { if (k instanceof El) k.up = this; this.kids.push(k); } }
  after(...more) { for (const k of more) k.up = this.up; this.up.kids.splice(this.up.kids.indexOf(this) + 1, 0, ...more); }
  replaceChildren(...more) { this.kids = []; this.append(...more); }
  setAttribute(name, value) { this.at[name] = value; }
  addEventListener(name, run) { this.on[name] = run; }
  matches() { return false; }
  closest() { return this; }
  scrollIntoView() {}
  getBoundingClientRect() { return { top: 0 }; }
  get classList() { return { toggle: (name, yes) => { this.className = this.className.split(" ").filter((c) => c !== name).concat(yes ? name : []).join(" "); } }; }
  all(test) { return this.children.flatMap((k) => [...(test(k) ? [k] : []), ...k.all(test)]); }
  querySelector(what) { return this.querySelectorAll(what)[0]; }
  querySelectorAll(what) { return this.all((k) => what[0] === "." ? k.className.split(" ").includes(what.slice(1)) : k.tag === what); }
}
const document = { createElement: (tag) => new El(tag) }, scrollBy = () => {};
const el = (tag, cls, ...kids) => { const e = new El(tag, cls); e.append(...kids); return e; };
const button = (cls, key, run, ...kids) => { const b = el("button", cls, ...kids); b.dataset.key = key; b.press = run; return b; };
const writer = (cls, key, label, run) => button(cls, key, run, label);
const icon = () => null, own = (t) => t, band = (stop, when, ...more) => el("header", "", stop.title, ...more), foot = (...kids) => el("footer", "", ...kids);
const part = (title, ...kids) => el("div", "", el("h3", "", title), ...kids), meaning = (b, words) => el("span", "", b, el("small", "", words));
const opened = new Set(), backInView = () => {}, fromItsTop = (x) => x, timed = (cls, say) => { const e = el("small", cls, say()); e.say = say; return e; };
const command = (words) => el("code", "", words), withFolder = (...words) => words, toPaste = command, pasteIt = () => "Paste it into Claude Code.", nameIt = () => "", COMMANDS = { "try-out": () => ["", "", ""] };
const askTwice = (row, question, yes, no) => row.replaceChildren(el("p", "", question), yes, no), results = () => el("table", ""), seenBox = () => null, tick = () => null, wordsFor = (t, v) => t[v] || "", unstarted = () => [], goOn = () => null;
const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s"), atTime = (t) => t, number = String, capital = (t) => t[0].toUpperCase() + t.slice(1), has = (o, k) => Object.hasOwn(o, k), whatGame = () => null, lookOnCard = () => null, gameOf = (slug) => studio.games.find((g) => g.slug === slug);
const experimentOf = (slug, id) => studio.experiments[id], keepNote = (key, words) => { drafts[key] = words; }, unchanged = (find, shown) => JSON.stringify(find()) === shown, drawAnew = () => {}, listed = () => true;
let larger = null; const showLarge = (...what) => { larger = what; }, syncWrites = () => {}, byKey = () => null, byId = () => null, focusOn = (e) => { focus = e; return true; }, onCard = "card", poll = () => {}, damaged = () => ({ said: [] });
const mendStop = () => ({ kind: "Mend" }), onPath = () => studio.waiting, MOVES = { build: () => [{ kind: "Move" }] }, stateOf = () => ({ tickets: { list: [] } }), gateStop = (w) => w, requestStops = (w) => w;
let drafts = {}, focus = null, just = null, past = [], since = "2026-12-30T00:00:00Z", sent = [], posted = [], reply = { ok: true };
const send = (path, body, done) => { sent.push([path, body]); told = done.title + ". " + done.text(reply); }, fetch = async (path, ask) => { posted.push([path, JSON.parse(ask.body)]); return { ok: reply.ok, json: async () => reply }; };
let told = "", studio = { screen: true, playing: null, run: { state: "none", paused: "" }, games: [{ slug: "frog", title: "Frog Pond" }], waiting: [], questions: [], experiments: {} };
const FIELDS = [
  { id: "idea", label: "What is it about?", help: "One sentence.", must: true, words: "may", now: "", suggest: "pond", choices: [{ id: "pond", label: "A pond", means: "Calm" }, { id: "cook", label: "A cook", means: "" }] },
  { id: "loop", label: "What do you do?", help: "", must: true, words: "must", now: "You hop.", suggest: "", choices: [] },
  { id: "look", label: "How does it look?", help: "", must: false, words: "no", now: "", suggest: "", choices: [{ id: "flat", label: "Flat", means: "" }] }];
const ask = (more = {}) => { const q = { id: "Q-1", project: "frog", title: "What shall it be?", state: "open", text: "Three questions.", fields: FIELDS, play: "", asked: "10:00", said: [], answered: "", outcome: "", closed: "", seen: "s1", shown: [], ...more };
  studio.questions = [q]; studio.waiting = [{ kind: "question", game: q.project, title: "Frog Pond", id: q.id, text: q.title, seen: q.seen }]; return q; };
const plan = (kind, more = {}) => { studio.experiments["E-1"] = { id: "E-1", question: "Is slower better?", status: "draft", seen: "e1", shortlist: ["a", "b"], tests: { a: "More time" }, table: null, ran: "", measures: [{ name: "rows_per_round" }],
  versions: [{ id: "a", tests: "More time", values: [["fall_speed", 250, 200]] }], ...more }; studio.waiting = [{ kind, game: "frog", title: "Frog Pond", id: "E-1", text: "Is slower better?" }]; };
const draw = (stop) => { const c = new El("section"); c.append(...stop.card(stop)); return c; };
const find = (c, key) => c.all((k) => k.dataset.key === key)[0], press = (c, key) => find(c, key).press();
const type = (c, words, name = "") => { const n = c.all((k) => k.tag === "textarea" && (k.name || "") === name)[0]; n.value = words; n.on.input(); };
const pressed = (c) => c.all((k) => k.at["aria-pressed"] === "true").map((k) => k.dataset.key), lack = (c) => c.querySelectorAll(".lack").map((k) => k.textContent);
const say = (x) => console.log(JSON.stringify(x));
"""


def taken(name):
    """One function of the page, or one line of it, as it stands there."""
    found = re.search(r"^(?:function %s\(.*?\n}|const %s = [^\n]*(?:\n[ }][^\n]*)*)$" % (name, name), SCRIPT, re.M | re.S)
    return found[0] if found else "throw Error('the page has no %s');" % name


PARTS = "\n".join([taken(n) for n in ("keyOf", "waits", "byItself", "goesOn", "spaced", "briefLines", "movesOf", "moves", "stops", "became", "unsent", "onTime", "byRun", "damage", "longText", "sketch", "playable", "playedAs", "knownAlready")]
                  + [SCRIPT.split("\n// ==== questions ====\n")[1].split("\n// ====")[0]]
                  + [taken(n) for n in ("experimentStop", "differs", "experimentCard", "trialStop", "trialCard", "STOPS")])

REQUEST = taken("AFTER_YES") + "\n];\n" + "\n".join(taken(n) for n in ("SAY", "plainly", "madeOf", "COUNT", "wishes", "wishIn", "decideRequest")) + """
    const requestOf = () => r;  // the one that the card is about
    reply.lines = ["R-0001: rejected", "R-0001: what was said with it is the wish W-0a1b2c: smaller"]; const r = { id: "R-0001", ready: true, seen: "r1", done_when: [] };
    const no = (where = onCard) => { const c = new El("section"); c.append(decideRequest("frog", r, () => r, JSON.stringify(r), () => {}, where)); return c; };"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestCards(unittest.TestCase):
    def run_page(self, steps):
        done = subprocess.run(["node", "--input-type=module", "-"], input=FAKE + PARTS + "\n" + steps, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return [json.loads(line) for line in done.stdout.splitlines()]

    def test_a_question_is_answered_with_all_its_fields_at_once(self):
        sent, = self.run_page("""ask(); const c = draw(questionStop(studio.waiting[0]));
            press(c, "answer/idea/cook"); type(c, "He is late.", "idea"); type(c, "You cook.", "loop"); press(c, "answer/send"); say(sent);""")
        self.assertEqual(sent, [["/api/answer", {"question": "Q-1", "seen": "s1", "answers": {
            "idea": {"choice": "cook", "words": "He is late."}, "loop": {"choice": "", "words": "You cook."}, "look": {"choice": "", "words": ""}}}]])

    def test_the_suggested_choice_is_marked_and_never_chosen_beforehand(self):
        words, before, one, none = self.run_page("""ask(); const c = draw(questionStop(studio.waiting[0])); say(find(c, "answer/idea/pond").textContent); say(pressed(c));
            press(c, "answer/idea/cook"); press(c, "answer/idea/pond"); say(pressed(c)); press(c, "answer/idea/pond"); say(pressed(c));""")
        self.assertEqual((words, before, one, none), ("A pondsuggestedCalm", [], ["answer/idea/pond"], []))

    def test_one_click_takes_what_is_suggested_only_where_the_person_said_nothing_and_sends_nothing(self):
        more = """const hint = (id, more = {}) => ({ ...FIELDS[0], id, words: "may", suggest: "pond", ...more });
            ask({ fields: [hint("one"), hint("two"), hint("three"), hint("four", { now: "Not sure yet." }), hint("five", { words: "must" }), FIELDS[1], FIELDS[2], { ...FIELDS[1], id: "six", now: "" }] });
            const c = draw(questionStop(studio.waiting[0])), there = () => !find(c, "answer/take").hidden, status = () => c.all((k) => k.at.role === "status").map((k) => k.textContent); """
        before, chosen, boxes, said, focus, there, sent = self.run_page(more + """press(c, "answer/two/cook"); type(c, "Late.", "three"); say([there(), pressed(c)]); press(c, "answer/take"); say(pressed(c));
            say(c.querySelectorAll("textarea").map((k) => k.value)); say(lack(c)); say(focus.dataset.key); say(there()); say(sent);""")
        self.assertEqual((before, chosen), ([True, ["answer/two/cook"]], ["answer/one/pond", "answer/two/cook", "answer/five/pond"]))
        self.assertEqual(boxes, ["", "", "Late.", "Not sure yet.", "", "You hop.", ""])
        self.assertEqual((said, focus, there, sent), (["", "", "", "2 chosen, 3 still need you.", "", "", "", ""], "answer/four/pond", False, []))  # four has older words of theirs
        kept, said, focus, sent, changed, again = self.run_page(more + """type(c, "x", "five"); type(c, "y", "six"); press(c, "answer/four/pond"); press(c, "answer/take"); say(pressed(draw(questionStop(studio.waiting[0]))).length); say(status()); say(focus.dataset.key); say(sent);
            press(c, "answer/one/cook"); say([pressed(c)[0], status()]); press(c, "answer/one/cook"); say(there());""")
        self.assertEqual((kept, said, focus, sent), (4, ["3 chosen, nothing else is needed."], "answer/send", []))
        self.assertEqual((changed, again), (["answer/one/cook", [""]], True))

    def test_older_words_of_the_person_wait_for_their_own_look_and_can_be_sent_as_they_are(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[0], { ...FIELDS[0], id: "two" }, { ...FIELDS[0], id: "old", now: "A tune." }] }); const c = draw(questionStop(studio.waiting[0]));
            press(c, "answer/take"); say(lack(c)[2]); press(c, "answer/send"); say(sent[0][1].answers.old);"""), ["2 chosen, 1 still needs you.", {"choice": "", "words": "A tune."}])

    def test_how_many_are_open_is_said_only_until_something_changes(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[0], { ...FIELDS[0], id: "two" }, { ...FIELDS[1], now: "" }, { ...FIELDS[1], id: "last", now: "" }] }); const c = draw(questionStop(studio.waiting[0]));
            press(c, "answer/take"); say(lack(c)); type(c, "Hop.", "last"); say(lack(c));"""), [["", "", "2 chosen, 2 still need you.", ""], ["", "", "", ""]])

    def test_a_second_press_of_enter_right_after_it_sends_nothing(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[0], { ...FIELDS[0], id: "two" }] }); const c = draw(questionStop(studio.waiting[0])); press(c, "answer/take"); focus.press(); say(sent.length);
            const later = performance.now() + 1001; performance.now = () => later; focus.press(); say(sent.length);"""), [0, 1])

    def test_the_second_press_of_a_double_click_on_it_takes_the_focus_from_nobody(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[0], { ...FIELDS[0], id: "two" }] }); const row = find(draw(questionStop(studio.waiting[0])), "answer/take").up;
            for (const detail of [1, 2]) { let kept = false; row.on.mousedown({ detail, preventDefault: () => { kept = true; } }); say(kept); }"""), [False, True])

    def test_the_game_comes_first_then_what_is_asked_and_the_rest_of_the_text_last(self):
        code = """globalThis.STILL_ASKED = ""; const order = (c, ...words) => words.map((w) => [c.textContent.indexOf(w), w]).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
            ask({ play: "game", text: "The village is there.\\n\\nThe sounds are new.\\n\\nTell it all.", fields: [FIELDS[0]] }); say(order(draw(questionStop(studio.waiting[0])), "Tell it all.", "What is it about?", "The village is there.", "Play the game"));
            ask({ play: "game", about: ["frog plan"], text: "The plan is this.\\n\\nThe frog hops.", fields: [{ ...FIELDS[0], id: "plan", label: "Yes or no?", choices: [{ id: "yes", label: "Yes, build it", means: "" }] }] });
            say(order(draw(questionStop(studio.waiting[0])), "The frog hops.", "Yes or no?", "Play the game"));"""
        self.assertEqual(self.run_page(code), [["Play the game", "The village is there.", "What is it about?", "Tell it all."], ["Play the game", "The frog hops.", "Yes or no?"]])  # a plan is read before the yes

    def test_above_what_is_asked_a_press_leads_to_the_rest_of_the_text(self):
        """There it may stand that nobody has heard the sounds yet, or what "good enough" means, and nobody scrolls past the last field to look for it."""
        there, at, none = self.run_page("""globalThis.STILL_ASKED = ""; let c; const open = (text) => { ask({ play: "game", text, fields: [FIELDS[0]] }); c = draw(questionStop(studio.waiting[0])); };
            open("The village is there.\\n\\nNobody has heard the sounds."); const all = c.textContent; say(all.indexOf("Read more about it") > 0 && all.indexOf("Read more about it") < all.indexOf("What is it about?"));
            press(c, "answer/more"); say(focus.textContent); open("The village is there."); say(!!find(c, "answer/more"));""")
        self.assertEqual((there, at, none), (True, "More about it", False))

    def test_that_a_click_goes_onto_the_map_is_said_once_beside_send(self):
        with_, without = self.run_page("""for (const decides of [["needed levels", "later saving"], ["give-up T-0004"]]) { ask({ fields: [1, 2].map((n) => ({ ...FIELDS[0], id: "f" + n, choices: [{ id: "yes", label: "Yes", means: "", decides }] })) });
            say(draw(questionStop(studio.waiting[0])).textContent.split("What you click here goes onto the list of what your game needs, and you can change it.").length - 1); }""")
        self.assertEqual((with_, without), (1, 0))

    def test_the_button_for_all_suggestions_is_there_only_where_there_are_two(self):
        self.assertEqual(self.run_page("""for (const some of [FIELDS, [FIELDS[0], { ...FIELDS[0], id: "two" }]]) { ask({ fields: some }); say(!!find(draw(questionStop(studio.waiting[0])), "answer/take")); }"""), [False, True])

    def test_the_click_that_takes_everything_says_that_the_studio_then_begins(self):
        begin = """ask({ fields: [FIELDS[0], { ...FIELDS[0], id: "begin", gate: "concept", suggest: "yes", choices: [{ id: "yes", label: "Yes, begin", decides: "approve" }, { id: "no", label: "Not yet", decides: "" }] }] });
            const c = draw(questionStop(studio.waiting[0])), beside = () => say(find(c, "answer/take").up.textContent); """
        before, taken_, other, sent, told = self.run_page(begin + """beside(); press(c, "answer/take"); beside(); press(c, "answer/begin/no"); beside(); press(c, "answer/begin/yes");
            performance.now = () => 1e9; press(c, "answer/send"); say(sent.length); say(told);""")
        yes = "Take what is suggestedYour yes is among them: when you send it, the studio begins with this game. You can still change each one."
        self.assertEqual((before, taken_, other, sent), (yes, yes, "Take what is suggestedYou can still change each one.", 1))
        self.assertTrue(told.startswith("You answered. It is written down, and your game begins. "), told)
        self.assertNotIn("begins", self.run_page(begin + """press(c, "answer/idea/pond"); press(c, "answer/begin/no"); press(c, "answer/send"); say(told);""")[0])

    def test_a_click_that_marks_a_part_says_nothing_of_a_game_that_begins(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[0], { ...FIELDS[0], id: "part", suggest: "yes", choices: [{ id: "yes", label: "Good enough", decides: ["done controls"] }, { id: "no", label: "Not yet", decides: "" }] }] });
            const c = draw(questionStop(studio.waiting[0])); say(find(c, "answer/take").up.textContent); press(c, "answer/take"); performance.now = () => 1e9; press(c, "answer/send"); say(told.includes("your game begins"));"""),
                         ["Take what is suggestedYou can still change each one.", False])

    def test_a_title_that_begins_with_the_name_of_the_game_does_not_say_it_a_second_time(self):
        self.assertEqual(self.run_page("""for (const title of ["Frog Pond: what is it about?", "Frog Pond", "Your pond: how deep?"]) { ask({ title }); say(questionStop(studio.waiting[0]).title); }
            ask({ title: "Frog Pond: what is it about?", state: "answered", answered: "11:00" }); remember(); say(settledLine(past[0]).head);"""),
                         ["What is it about?", "Frog Pond", "Your pond: how deep?", "You answered: What is it about?"])

    def test_beside_a_choice_it_is_said_once_what_becomes_of_own_words(self):
        """Two of five strangers wrote "one minute" beside a choice, and were asked whether that was meant in its place."""
        got = self.run_page("""const more = { ...FIELDS[0], id: "size", label: "How big?", choices: [{ id: "small", label: "Small", means: "" }], suggest: "small" }; ask({ fields: [...FIELDS, more] });
            const c = draw(questionStop(studio.waiting[0])), where = () => c.all((k) => k.className.split(" ").includes("ask")).map((row) => row.all((k) => k.textContent === ADDED && !k.children.length).length);
            say(where()); press(c, "answer/look/flat"); type(c, "I hop", "loop"); say(where()); press(c, "answer/idea/pond"); say(where()); press(c, "answer/size/small"); say(where());
            c.all((k) => k.name === "idea")[0].on.focus({}); say(where()); press(c, "answer/idea/pond"); say(where()); press(c, "answer/size/small"); say(where()); say(ADDED);""")
        self.assertEqual([[bool(n) for n in one] for one in got[:-1]], [[False] * 4, [False] * 4, [True, False, False, False], [False, False, False, True],
                                                                     [True, False, False, False], [False, False, False, True], [False] * 4])
        self.assertEqual(got[-1], "What you write here is added to what you chose. If only your words shall count, click your choice once more to take it back.")

    def test_the_button_that_takes_what_is_suggested_stands_above_all_there_is_to_read(self):
        """At the end of a long text the foot with Send lay over it when the card opened."""
        body, = self.run_page("""ask({ fields: FIELDS.map((f) => ({ ...f, now: "", suggest: (f.choices[0] || { id: "" }).id })) }); const c = draw(questionStop(studio.waiting[0]));
            say(c.all((k) => k.className === "now-body")[0].children.map((k) => k.textContent));""")
        self.assertTrue(body[0].startswith("Take what is suggested"), body)
        self.assertIn("Three questions.", body[1])

    def test_what_is_missing_is_said_beside_its_field_and_nothing_is_sent(self):
        lack, sent, focus, after = self.run_page("""ask(); const c = draw(questionStop(studio.waiting[0])); type(c, " ", "loop"); press(c, "answer/send");
            say(lack(c)); say(sent); say(focus.dataset.key); press(c, "answer/idea/pond"); say(lack(c));""")
        self.assertEqual([one.split(" Nothing is sent")[0] for one in lack], ["Choose one of these, or say it in your own words.", "Write something here.", ""])
        self.assertEqual((sent, focus, after), ([], "answer/idea/pond", ["", "Write something here.", ""]))

    def test_words_below_pictures_are_not_sent_before_one_knows_which_picture_they_mean(self):
        empty, wrote, before, sent = self.run_page("""ask({ fields: [{ ...FIELDS[0], id: "look", label: "Which one?", help: "", must: true, words: "may", choices: [
                { id: "a", label: "By day", means: "", text: "", picture: "docs/drafts/a.svg" }, { id: "none", label: "None of these", means: "", text: "", picture: "" }] }] });
            const c = draw(questionStop(studio.waiting[0])); press(c, "answer/send"); say(lack(c)[0]); type(c, "I love it.", "look"); press(c, "answer/send"); say(lack(c)[0]); say(sent);
            press(c, "answer/look/none"); press(c, "answer/send"); say(sent.map((one) => one[1].answers));""")
        self.assertEqual(empty, "Take one of the pictures, or \u201cNone of these\u201d.")
        self.assertEqual(wrote, "Take one of the pictures too, or \u201cNone of these\u201d. Your words alone do not say which one you mean.")
        self.assertEqual((before, sent), ([], [{"look": {"choice": "none", "words": "I love it."}}]))

    def test_who_sends_half_of_the_answers_is_told_that_nothing_went_out_and_what_is_kept(self):
        first, other, later, sent = self.run_page("""ask(); const c = draw(questionStop(studio.waiting[0])); type(c, " ", "loop"); press(c, "answer/send"); say(lack(c)[0]); say(lack(c)[1]);
            press(c, "answer/look/flat"); say(lack(c)); say(sent);""")
        self.assertEqual(first, "Choose one of these, or say it in your own words. Nothing is sent yet: 2 questions still need an answer, and all go out together. What you have so far is kept here.")
        self.assertEqual(other, "Write something here.")
        self.assertEqual((later, sent), (["Choose one of these, or say it in your own words.", "Write something here.", ""], []))  # the number was true until something changed

    def test_the_words_that_stand_there_now_are_in_the_box_and_are_not_called_unsent(self):
        box, before, after = self.run_page("""ask(); const c = draw(questionStop(studio.waiting[0])), note = c.querySelectorAll("textarea")[1];
            say(note.value); say(unsent(c, {})); type(c, "You swim.", "loop"); say(unsent(c, {}));""")
        self.assertEqual((box, before, after), ("You hop.", False, True))

    def test_what_is_chosen_and_typed_is_there_again_after_the_page_was_loaded_anew(self):
        chosen, words, broken = self.run_page("""ask(); let c = draw(questionStop(studio.waiting[0])); press(c, "answer/idea/cook"); type(c, "You cook.", "loop");
            c = draw(questionStop(studio.waiting[0])); say(pressed(c)); say(c.querySelectorAll("textarea")[1].value);
            drafts["wait/question/frog/Q-1"] = '{"idea":null,"look":{"choice":"gone"}}'; c = draw(questionStop(studio.waiting[0])); say(pressed(c));""")
        self.assertEqual((chosen, words, broken), (["answer/idea/cook"], "You cook.", []))

    def test_a_question_that_changed_meanwhile_is_not_answered(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[1]] }); const c = draw(questionStop(studio.waiting[0])); studio.questions = [{ ...studio.questions[0], title: "Another?" }];
            press(c, "answer/send"); say(sent);"""), [[]])

    def test_a_question_that_takes_no_answer_any_more_has_no_form_and_what_was_typed_goes_into_the_new_one(self):
        words, boxes, kept, fields, chosen = self.run_page("""ask({ about: ["frog plan"] }); studio.run.state = "resting"; let c = draw(questionStop(studio.waiting[0]));
            press(c, "answer/idea/cook"); type(c, "He is late.", "idea");
            const old = studio.questions[0]; old.changed = true; c = draw(questionStop(studio.waiting[0]));
            say(c.textContent); say(c.all((k) => ["textarea", "button"].includes(k.tag)).length); say(Object.keys(drafts));
            ask({ id: "Q-2", about: ["frog plan"], fields: FIELDS.map((f) => f.id === "loop" ? { ...f, now: "You swim." } : f) });
            studio.questions.unshift({ ...old, changed: false, state: "closed" });
            c = draw(questionStop(studio.waiting[0])); say(c.querySelectorAll("textarea").map((k) => k.value)); say(pressed(c));""")
        self.assertIn("so it takes no answer any more. The studio is changing the question, and asks you anew.What you have typed is kept for it.", words)
        self.assertEqual((boxes, kept, fields, chosen), (0, ["wait/question/frog/Q-1"], ["He is late.", "You swim."], []))

    def test_a_plan_that_does_not_fit_the_game_any_more_can_only_be_given_up(self):
        title, words, keys, sent = self.run_page("""plan("trial", { changed: true }); studio.run.state = "working"; const stop = trialStop(studio.waiting[0]), c = draw(stop); say(stop.title);
            say(c.textContent); say(c.all((k) => k.tag === "button").map((k) => k.dataset.key)); press(c, "trial/leave"); type(c, "It is old."); press(c, "trial/sure"); say(sent[0][1].decision);""")
        self.assertEqual((title, keys, sent), ("This cannot be tried any more", ["trial/leave"], "abandon"))
        self.assertIn("The studio asks you what is to become of it.", words)

    def test_a_plan_that_the_game_refused_says_why(self):
        words, = self.run_page(taken("tooLate") + "\n" + taken("experimentWords") + """
            say(el("p", "", experimentWords({ status: "draft", decision: { choice: "" }, shortlist: [], refused: { why: "variant a: too slow" } })).textContent);""")
        self.assertEqual(words, "The game did not take this plan, so it has to be mended before you can say yes to it.  The game said: variant a: too slow")

    def test_the_texts_of_a_question_stand_behind_folds_and_stay_text(self):
        folds, title, words = self.run_page("""ask({ shown: [{ name: "docs/spec.md", text: "# The rules\\n<b>One</b>\\n- two" }, { name: "docs/first-idea.md", text: "Three" }] });
            const f = draw(questionStop(studio.waiting[0])).querySelectorAll("details"); say(f.length); say(f.map((d) => d.kids[0].textContent)); say(f[0].kids[1].children.map((k) => [k.tag, k.textContent]));""")
        self.assertEqual((folds, title), (2, ["The rules", "First idea"]))
        self.assertEqual(words, [["p", "<b>One</b>"], ["ul", "two"]])

    def test_the_persons_own_text_of_a_choice_stands_below_its_label_and_a_long_one_behind_a_fold(self):
        short, inside, cut, whole, sent = self.run_page("""const choose = (text) => ask({ fields: [{ ...FIELDS[0], choices: [{ id: "yours", label: "Your own words", means: "", wish: "W-1", text }, FIELDS[0].choices[1]] }] });
            choose("<b>One</b>\\n- two"); let c = draw(questionStop(studio.waiting[0])); say(c.querySelectorAll(".own-text").map((k) => k.children.map((x) => [x.tag, x.textContent])));
            choose("frog ".repeat(100)); c = draw(questionStop(studio.waiting[0])); const text = c.querySelectorAll(".own-text")[0].children[1], more = c.all((k) => (k.dataset.key || "").startsWith("more/"))[0];
            say(c.querySelectorAll(".choice").map((k) => k.all((x) => x.tag === "button" || x === text).length)); say([text.textContent.length, text.className.includes("clamp")]);
            more.press(); say([text.className.includes("clamp"), more.textContent, pressed(c)]); press(c, "answer/idea/yours"); press(c, "answer/send"); say(sent[0][1].answers);""")
        self.assertEqual(short, [[["button", "Your own words"], ["p", "<b>One</b>\n- two"]]])
        self.assertEqual((inside, cut, whole), ([0, 0], [500, True], [False, "Show less", []]))
        self.assertEqual(sent, {"idea": {"choice": "yours", "words": ""}})

    def test_the_plan_of_an_experiment_says_what_changes_and_a_yes_is_one_click(self):
        rows, sent = self.run_page("""plan("trial"); const c = draw(trialStop(studio.waiting[0])); say(c.querySelectorAll("tr").map((r) => r.children.map((k) => k.textContent)));
            press(c, "trial/approve"); say(sent);""")
        self.assertEqual(rows, [["Version", "Now", "Then"], ["Version a  More time"], ["Fall speed", "250", "200"]])
        self.assertEqual(sent, [["/api/experiment", {"project": "frog", "experiment": "E-1", "decision": "approve", "seen": "e1"}]])

    def test_a_no_to_a_plan_is_asked_twice_and_needs_a_word(self):
        first, empty, sent = self.run_page("""plan("trial"); const c = draw(trialStop(studio.waiting[0])); press(c, "trial/leave"); say(sent); press(c, "trial/sure"); say([sent, lack(c)]);
            type(c, "Not now."); press(c, "trial/sure"); say(sent);""")
        self.assertEqual((first, empty), ([], [[], ["Say in a few words why."]]))
        self.assertEqual(sent, [["/api/experiment", {"project": "frog", "experiment": "E-1", "decision": "abandon", "reason": "Not now.", "seen": "e1"}]])

    def test_a_pick_needs_a_version_and_a_reason(self):
        lack, keys, sent = self.run_page("""plan("experiment", { status: "ran" }); const c = draw(experimentStop(studio.waiting[0])); press(c, "answer/send"); say([lack(c), sent]);
            say(c.all((k) => k.className === "choice").map((k) => k.dataset.key)); press(c, "answer/choice/none"); type(c, "It is good now.", "reason"); press(c, "answer/send"); say(sent);""")
        self.assertEqual(lack, [["Choose one of these.", "Write something here."], []])
        self.assertEqual(keys, ["answer/choice/a", "answer/choice/b", "answer/choice/none"])
        self.assertEqual(sent, [["/api/experiment", {"project": "frog", "experiment": "E-1", "decision": "decide", "choice": "none", "reason": "It is good now.", "seen": "e1"}]])

    def test_play_it_opens_one_version_and_decides_nothing(self):
        posted, sent, said, refused, none = self.run_page("""plan("experiment", { status: "ran" }); let c = draw(experimentStop(studio.waiting[0])); await press(c, "play-it/frog/E-1/b"); say(posted); say(sent);
            studio.playing = { project: "frog", variant: "E-1/b", state: "open", said: [] }; say([howPlayed("frog", "E-1/a"), howPlayed("frog", "E-1/b")]);
            reply = { ok: false, reason: "STOP: Close the other window first." }; await press(c, "play-it/frog/E-1/a"); say(c.querySelectorAll(".said").map((k) => k.textContent));
            studio.screen = false; studio.run.state = "working"; c = draw(experimentStop(studio.waiting[0])); say(c.all((k) => (k.dataset.key || "").startsWith("play-it")).length);""")
        self.assertEqual((posted, sent), ([["/api/play", {"project": "frog", "variant": "E-1/b"}]], []))
        self.assertEqual((said, refused, none), (["", "It is open in a window of its own. When something goes wrong in it, press F9 there (on some keyboards with Fn): the game keeps that moment."],
                                                 ["Close the other window first.", ""], 0))

    def test_while_the_studio_works_by_itself_only_what_waits_for_the_person_is_on_the_path(self):
        kinds = self.run_page("""ask(); for (const run of [undefined, { state: "none" }, ...["working", "resting", "asking", "failed", "silent"].map((state) => ({ state })), { state: "none", paused: "10:00" }]) { studio.run = run; say(stops().map((s) => s.kind)); }""")
        self.assertEqual(kinds, [["Question", "Mend", "Move"]] * 2 + [["Question"]] * 6)

    def test_no_card_names_claude_code_while_the_studio_works_by_itself(self):
        told, words = self.run_page("""studio.run = { state: "working" }; const all = [], done = []; const look = (stop) => { const c = draw(stop); all.push(c.textContent); return c; };
            ask({ fields: [FIELDS[1]] }); press(look(questionStop(studio.waiting[0])), "answer/send"); done.push(told); plan("trial"); press(look(trialStop(studio.waiting[0])), "trial/approve"); done.push(told);
            plan("experiment", { shortlist: [] }); look(experimentStop(studio.waiting[0])); plan("experiment"); const c = look(experimentStop(studio.waiting[0])); press(c, "answer/choice/a"); type(c, "Nice.", "reason"); press(c, "answer/send"); done.push(told);
            say(done); say(all.join(" "));""")
        self.assertEqual(told, [t + ". It is written down. The studio goes on with it by itself." for t in ("You answered", "You said yes to this plan", "You picked version a")])
        self.assertNotIn("Claude Code", words)

    def test_a_card_that_is_open_when_the_run_begins_has_no_line_to_copy_any_more(self):
        before, after, kept = self.run_page("""studio.screen = false; plan("experiment"); const c = draw(experimentStop(studio.waiting[0])); type(c, "Nice.", "reason"); say(c.textContent.includes("Claude Code"));
            studio.run.state = "resting"; onTime(c); say([c.textContent.includes("Claude Code"), c.querySelectorAll("code").length]); say(c.querySelectorAll("textarea")[0].value);""")
        self.assertEqual((before, after, kept), (True, [False, 0], "Nice."))

    def test_the_card_of_a_request_too_has_no_line_to_copy_once_the_run_begins(self):
        before, after = self.run_page(taken("change") + """
            const c = new El("section"); c.append(change("frog", "R-0001")); say(c.querySelectorAll("code").length);
            studio.run.state = "resting"; onTime(c); say([c.textContent, c.querySelectorAll("code").length]);""")
        self.assertEqual((before, after[1]), (1, 0))
        self.assertIn("Tell the studio", after[0])

    def test_a_no_to_a_request_takes_a_few_words_along_and_never_needs_them(self):
        first, bare, words, kept, name = self.run_page(REQUEST + """let c = no(); press(c, "request/reject"); say(sent); press(c, "request/sure"); say(sent.pop());
            c = no(); press(c, "request/reject"); type(c, "Not so, but <b>smaller</b>"); press(c, "request/sure"); say([sent.pop(), told]); press(c, "request/back"); press(c, "request/reject");
            say(c.querySelectorAll("textarea")[0].value); say(c.querySelectorAll("textarea")[0].id);""")
        self.assertEqual(first, [])
        self.assertEqual((bare[1]["decision"], bare[1]["reason"]), ("reject", ""))
        self.assertIn("What you said with it, and what becomes of that, stands under \u201cTell the studio\u201d.", words[1])
        self.assertEqual(words[0], ["/api/request", {"project": "frog", "request": "R-0001", "decision": "reject", "reason": "Not so, but <b>smaller</b>", "seen": "r1"}])
        self.assertEqual((kept, name), ("Not so, but <b>smaller</b>", "note"))

    def test_the_words_with_a_no_in_the_panel_leave_the_note_of_an_open_gate_alone(self):
        """written() goes by the id "note", and the first one on the page counts."""
        self.assertEqual(self.run_page(REQUEST + """const c = no("panel"); press(c, "request/reject"); say(c.querySelectorAll("textarea")[0].id || "");"""), [""])

    def test_a_yes_to_a_request_takes_no_words_along(self):
        sent, = self.run_page(REQUEST + """const c = no(); press(c, "request/approve"); say(sent[0][1]);""")
        self.assertEqual((sent["decision"], sent["reason"]), ("approve", ""))

    def test_a_request_says_what_was_chosen_in_plain_words_first_and_names_the_engine_last(self):
        chosen = self.run_page(taken("requestParts") + """
            const COST = { low: "a little extra work for the computer" }, r = (choice) => ({ goal: "", choice, ruled_out: [], done_when: [], answers: [] });
            say([{}, { name: "Lamps" }].map((more) => requestParts("frog", r({ technique: "t", engine_name: "ConfigFile", reason: "It is kept in a file.", cost: "low", ...more })).choice.children.map((c) => c.textContent)));""")
        self.assertEqual(chosen, [[["What was chosen", "It is kept in a file.", "A little extra work for the computer.", "In Godot: ConfigFile"],
                                   ["What was chosen", "Lamps (a little extra work for the computer)", "It is kept in a file.", "In Godot: ConfigFile"]]])

    def test_without_a_run_the_card_says_who_takes_the_answer_up(self):
        self.assertEqual(self.run_page("""ask({ fields: [FIELDS[1]] }); press(draw(questionStop(studio.waiting[0])), "answer/send"); say(told);"""),
                         ["You answered. It is written down. Claude Code takes it up the next time you write something there."])

    def test_what_was_decided_is_not_said_to_go_on_when_the_person_lets_it_while_no_conversation_runs(self):
        said = self.run_page("""for (const [state, paused] of [["working", "10:00"], ["silent", "10:00"], ["ended", "10:00"], ["failed", ""]]) { studio.run = { state, paused }; say(goesOn()); }""")
        self.assertEqual(said[0], "You hold the studio. It goes on with this when you let it go on.")
        self.assertEqual(said[1:3], ["The studio goes on with it as soon as it is at work again and you let it go on. How it stands is said at the top of this page."] * 2)
        self.assertEqual(said[3], "The studio goes on with it as soon as it is at work again. How it stands is said at the top of this page.")

    def test_the_reason_of_a_no_that_was_written_down_is_not_called_unsent_when_the_answer_got_lost(self):
        for kind in ("trial", "experiment"):
            with self.subTest(kind):
                self.assertEqual(self.run_page("""plan("%s", { status: "abandoned", abandon_reason: "Not now." }); const w = studio.waiting[0], b = became({ key: keyOf(w), slug: "frog", w }), c = el("section", "", noteBox("k", ""));
                    c.children[0].value = "Not now. "; say([b.head, unsent(c, b)]); c.children[0].value = "Something else"; say(unsent(c, b));""" % kind), [["This experiment was given up", False], True])

    def test_a_second_press_on_play_it_while_the_first_is_on_its_way_asks_for_no_second_window(self):
        there, posted, now = self.run_page("""ask({ play: "game" }); const c = draw(questionStop(studio.waiting[0])), status = () => c.all((k) => k.at.role === "status")[0].textContent;
            const one = press(c, "play-it/frog/"); say(status()); await press(c, "play-it/frog/"); await one; say(posted.length); say(status());""")
        self.assertEqual((there, posted, now), ("It is starting. That can take a moment.", 1, ""))

    def test_a_question_about_the_plan_has_the_button_of_the_sketch_beside_it_until_that_is_gone(self):
        posted, there, stands, gone, sent = self.run_page("""ask({ play: "sketch", fields: [FIELDS[2]] }); studio.games[0].sketch = { ticket: "T-0001", state: "there" };
            let c = draw(questionStop(studio.waiting[0])); await press(c, "play-it/frog/sketch"); say(posted); say(c.textContent.includes("Play the sketch"));
            studio.playing = { project: "frog", variant: "", sketch: true, state: "open", said: [] }; say([howPlayed("frog", "sketch"), howPlayed("frog", "")]);
            studio.games[0].sketch = null; c = draw(questionStop(studio.waiting[0])); say([!!find(c, "play-it/frog/sketch"), c.textContent.includes("The sketch is not there any more")]);
            press(c, "answer/send"); say(sent.length);""")
        self.assertEqual((posted, there), ([["/api/play", {"project": "frog", "sketch": True}]], True))
        self.assertEqual((stands, gone, sent), (["It is open in a window of its own.", ""], [False, True], 1))

    def test_why_a_game_did_not_start_is_said_in_sentences(self):
        self.assertEqual(self.run_page("""studio.playing = { project: "frog", variant: "", state: "failed", said: ["PROBLEM: the game crashed (exit code -4)", "PROBLEM: no window."] }; say(howPlayed("frog", ""));"""),
                         ["It could not be played. The game crashed (exit code -4). No window."])

    def test_pictures_are_chosen_on_their_whole_card_and_seen_larger_without_being_chosen(self):
        more = """const looks = [["a", "Paper"], ["b", "Lights"]].map(([id, label]) => ({ id, label, means: "", picture: "docs/drafts/" + id + ".svg" }));
            const q = ask({ fields: [{ ...FIELDS[0], id: "look", suggest: "b", choices: [...looks, { id: "none", label: "None of these", means: "", picture: "" }] }] }), c = draw(questionStop(studio.waiting[0])), img = (d, id) => find(d, "answer/look/" + id).querySelector("img");
            say(["a", "b", "none"].map((id) => (img(c, id) || { src: "" }).src)); press(c, "larger/look/b"); say([larger[0], larger[1].map((x) => x.id), larger[2], pressed(c)]); say(find(c, "larger/look/b").at["aria-label"]);
            press(c, "answer/look/a"); say(pressed(c)); const again = draw(questionStop(studio.waiting[0])); say([img(again, "a") === img(c, "a"), pressed(again)]); press(again, "answer/send"); say(sent[0][1].answers);"""
        addresses, larger, name, chosen, again, sent = self.run_page(more)
        key = "&at=wait%2Fquestion%2Ffrog%2FQ-1"
        self.assertEqual(addresses, ["/api/draft?project=frog&name=a" + key, "/api/draft?project=frog&name=b" + key, ""])
        self.assertEqual((larger, name, chosen), (["look", ["a", "b"], 1, []], "Larger: Lights", ["answer/look/a"]))
        self.assertEqual(again, [True, ["answer/look/a"]])  # drawn anew the picture would flicker
        self.assertEqual(sent, {"look": {"choice": "a", "words": ""}})

    def test_from_the_large_picture_one_goes_on_to_the_next_sees_which_is_suggested_and_chooses_on_the_card(self):
        steps = """const looks = ["a", "b", "c"].map((id) => ({ id, label: "Look " + id, means: "", picture: "docs/drafts/" + id + ".svg" }));
            ask({ fields: [{ ...FIELDS[0], id: "look", suggest: "b", choices: looks }] }); const c = draw(questionStop(studio.waiting[0]));
            for (const b of c.querySelectorAll("button")) { b.click = b.press; b.getAttribute = (name) => b.at[name]; }
            { const byKey = (key) => find(c, key), large = new El("dialog"), over = () => { large.open = true; }, heading = (id, words) => Object.assign(el("h2", "", words), { focus() {} });
              large.close = () => { large.open = false; };
              %s
              const stands = () => say([large.open, large.querySelector("h2").textContent, large.querySelector("img").src.split("&")[1], find(large, "large/take").textContent, pressed(c)]), key = (key) => large.onkeydown({ key, preventDefault() {} });
              showLarge("look", looks, 2); stands(); press(large, "large/Next"); stands(); find(large, "large/Next").on.dblclick(); key("ArrowLeft"); key("ArrowLeft"); key("x"); stands(); press(large, "large/Back"); press(large, "large/take"); stands();
              showLarge("look", looks, 1); stands(); press(large, "large/take"); stands(); }""" % taken("showLarge")
        self.assertEqual(self.run_page(steps), [
            [True, "Look c", "name=c", "Choose this one", []], [True, "Look a", "name=a", "Choose this one", []], [True, "Look c", "name=c", "Choose this one", []],
            [False, "Look b suggested", "name=b", "Choose this one", ["answer/look/b"]], [True, "Look b suggested", "name=b", "This one is chosen", ["answer/look/b"]],
            [False, "Look b suggested", "name=b", "This one is chosen", ["answer/look/b"]]])

    def test_an_answered_question_stays_as_a_line_with_what_became_of_it(self):
        lines = self.run_page("""const done = { state: "answered", answered: "11:00", said: [["What is it about?", "A pond"], ["The name", "Hop"]] }, show = () => { remember(); say(past.map(settledLine)); };
            ask(done); show(); ask({ ...done, state: "closed", closed: "2026-12-31T00:00:00Z", outcome: "It is built." }); show(); since = "2027-01-01T00:00:00Z"; show(); ask(); past = []; show();""")
        line = {"head": "You answered: What shall it be?", "game": "Frog Pond", "ts": "11:00", "about": "What is it about? A pond; The name: Hop"}
        self.assertEqual(lines, [[dict(line, outcome="")], [dict(line, outcome="It is built.")], [None], []])


class TestTheRest(unittest.TestCase):
    def test_the_line_of_a_decision_names_what_it_was_about(self):
        self.assertIn('about: stop.w.kind === "gate" ? "" : stop.w.kind === "question" ? stop.title : stop.text });', taken("putAway"))

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_an_answer_and_the_decision_in_it_are_one_line_of_what_happened(self):
        steps = taken("once") + """
            const e = (type, ts, summary = "", project = "frog") => ({ type, ts, summary, project }), yes = e("gate.decided", "2", "Human approved: concept gate, in the answer to Q-1a2b3c (Small)"), said = e("question.answered", "3");
            for (const list of [[said, yes], [yes], [e("question.answered", "3", "", "other"), yes], [e("question.answered", "1"), yes], [said, e("gate.decided", "2", "Human approved: concept gate")]]) console.log(once(list).length);"""
        done = subprocess.run(["node", "--input-type=module", "-"], input=steps, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual((done.stdout.split(), done.stderr), (["1", "1", "2", "2", "2"], ""))
        self.assertIn('"Human approved: %s gate, in the answer to %s%s"', (REPO / "tools" / "question.py").read_text(encoding="utf-8"), "the page knows it by these words")
        self.assertIn("events: once(all ? studio.recent : s.recent)", SCRIPT)

    def test_no_step_is_offered_while_the_studio_works_by_itself(self):
        for name in ("nextStep", "goOn"):
            self.assertRegex(taken(name).split("\n\n")[0], r"\n  if \(byItself\(\)(?: && !hasNoWork\(\))?\) return null;", name)  # but when nothing is left that it could do

    def test_on_a_wide_card_the_box_for_own_words_stands_beside_its_name(self):
        self.assertRegex(PAGE, r"@container \(min-width: 561px\) \{[^\n]*\n  \.choices \+ label:has\(textarea\) \{ grid-template-columns: auto ")

    def test_the_cards_of_the_questions_have_one_block_of_style_behind_the_other_cards(self):
        style = PAGE.split("</style>")[0]
        self.assertEqual(style.count("/* ==== questions ==== */"), 1)
        self.assertLess(style.index("/* ==== questions ==== */"), style.index("/* ==== the grove"))


if __name__ == "__main__":
    unittest.main()
