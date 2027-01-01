"""What can be said about dashboard/static/index.html without a browser (C16). The rest is
judged by looking at the page, on a pretend studio (tools/demo_studio.py). D8 and D11 are decisions
of docs/plans/2026-12-21-dashboard.md in Seedworks Studio.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "dashboard" / "static" / "index.html"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_studio_view import ViewBase  # noqa: E402
import catalog_schema  # noqa: E402
import experiment_schema  # noqa: E402
import game_map  # noqa: E402
import map_schema  # noqa: E402
import request_schema  # noqa: E402
import studio_events  # noqa: E402
import ticket  # noqa: E402


class TestPageFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = PAGE.read_text(encoding="utf-8")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_its_script_can_be_read(self):
        """All the other tests here pass for a page on which nothing runs."""
        script = self.page.split("\n<script>\n")[1].split("\n</script>\n")[0]
        done = subprocess.run(["node", "--check", "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_it_never_turns_text_into_markup(self):
        for word in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser",
                     "createContextualFragment", "srcdoc", "setHTML", "parseHTML"):
            self.assertNotIn(word, self.page)
        self.assertIsNone(re.search(r"\son\w+\s*=\s*[\"']", self.page), "a handler written as an attribute")

    def test_it_loads_nothing_from_anywhere(self):
        self.assertEqual(set(re.findall(r"https?://[^\s\"'<>)]+", self.page)), {"http://www.w3.org/2000/svg"})
        own = "`url(#${id})`"  # the colours of the road of the story: a part of this very page, and its name is a number of the script
        self.assertEqual((self.page.count(own), self.page.count('id = "road-" + ++roadOf.nr')), (1, 1))
        for word in ("@import", "url(", "<iframe", "<script src", "<img"):
            self.assertNotIn(word, self.page.replace(own, ""))
        # The pictures of a game, from this server: how it looks, those of its album, its film, and how it may look. The others show one of these that is on the page already.
        # What the server says stands in the address only as a value
        # `address` is that of a model's sheet or sound, and filePart makes each of them
        # `onShow` is given what the server has named: the pictures in several styles, the studio's own example of a look, the star, and those of what a
        # game can have
        self.assertEqual(self.page.count('el("img")'), 8 + 10)
        self.assertIn('const filePart = (slug, id, version, what) => "/api/model?project=" + encodeURIComponent(slug) + "&id=" + encodeURIComponent(id) + "&version=" + encodeURIComponent(version)', self.page)
        self.assertEqual(re.findall(r"\.src = (.+);", self.page), ['"/api/pointed?project=" + encodeURIComponent(w.project) + "&wish=" + encodeURIComponent(w.id)',
                                                                   '"/api/picture?project=" + encodeURIComponent(g.slug) + "&at=" + encodeURIComponent(g.picture) + (ofSketch ? "&sketch=1" : "")',
                                                                   '"/api/picture?project=" + encodeURIComponent(g.slug) + "&at=" + encodeURIComponent(one.at) + (one.id === "now" ? "" : (one.stage ? "&making=" : "&piece=") + encodeURIComponent(one.id))',
                                                                   'address; return it.decode().then(() => it, () => null); }', 'address',
                                                                   '"/api/draft?project=" + encodeURIComponent(slug) + "&name=" + encodeURIComponent(name) + "&at=" + encodeURIComponent(at)',
                                                                   'img.src + "&film=1"',
                                                                   'm.shot ? "/api/picture?project=" + encodeURIComponent(g.slug) + "&moment=" + encodeURIComponent(m.id) + "&at=" + encodeURIComponent(m.shot) : "/api/draft?project=" + encodeURIComponent(g.slug) + "&name=" + encodeURIComponent(m.picture)',
                                                                   'from.src', 'img.shows = address; if (says !== undefined || !img.alt) img.alt = says || ""; return img; }',
                                                                   'byKey(keyFor("answer")).querySelector("img").src',
                                                                   'places[at].img().src; h.textContent = places[at].label; means.textContent = places[at].means; }'])

    def test_the_game_stands_large_before_all_that_was_settled(self):
        """Nothing waited, and the wide side of the page was empty but for a bench, while the picture of the game stood far down, as wide as a hand."""
        show = self.page.split('\nsection("show", ')[1].split("\n});\n")[0]
        self.assertIn("const isCalm = () => !stops().some((s) => !s.quiet) && !just && !away() && (hasNoWork() || !nextStep());", self.page)  # what waits for the person comes before it
        self.assertIn("left = calm ? [...play, ...now] : [...now, ...play]", self.made("orderOf"))  # see also test_uu_calm.py
        self.assertIn("d.album.filter((one) => one !== big)", show)  # and no picture is there twice: not among the small ones, and not in the grove
        self.assertIn("large: isLarge(selected),", self.page)
        self.assertIn("at ? [d.large ? null : lookOf(g), sketchBox(g, d.above),", self.page)

    def test_what_is_being_made_stands_apart_and_says_that_nobody_has_checked_it(self):
        """The real game could be seen for an hour in the copy of its ticket, and the page showed the old sketch."""
        show = self.page.split('\nsection("show", ')[1].split("\n});\n")[0]
        self.assertLess(show.index('": being made now, not checked yet" : ": begun, and not checked yet"'), show.index('el("div", "shown"'))  # before what can be played, and not among it
        being = self.page.split("\nfunction inMaking(")[1].split("\n}\n")[0]
        for words in ('one.what', 'when(one.since) ? " since "', "if (one.same && one.film)"):
            self.assertIn(words, being)
        self.assertNotIn("playGame", being)
        self.assertIn('(one.stage ? "&making=" : "&piece=")', self.page)

    def test_a_picture_that_cannot_be_seen_gives_its_place_to_the_next_one(self):
        """The name of the game stood there large above nothing, and "How it has grown" above an empty row."""
        part = self.page.split("\nconst MOST_SHOTS")[1].split("\nconst nameOfShot")[0]
        self.assertEqual(self.page.split("\nfunction largeOf(")[1].split('\nsection("show"')[0].count('img.addEventListener("error", () => without(g, one));'), 3)
        if shutil.which("node"):
            said = subprocess.run(["node", "-e", "let drawn = []; const redraw = (id) => drawn.push(id);\n" + "const MOST_SHOTS" + part + """
const now = { id: "now", at: "3", ts: "3" }, wings = { id: "T-0002", at: "2", ts: "2" };
const owl = { slug: "owl", album: [now, wings] }, fox = { slug: "fox", album: [{ id: "draft", at: "1", ts: "1" }] }, studio = { games: [fox, owl] };
const say = () => console.log(largeGame().slug, albumOf(largeGame()).map((one) => one.id).join());
say(); without(owl, now); say(); without(owl, wings); say(); console.log(drawn.join());"""], capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual((said.stdout.splitlines(), said.stderr), (["owl now,T-0002", "owl T-0002", "fox draft", "show,games,show,games"], ""))

    def test_an_older_picture_stands_large_only_until_the_next_piece_is_there(self):
        """Somebody looks at an old one in the evening, leaves the page open, and looks in the next morning."""
        self.assertIn("older = { slug: g.slug, id: one.id, last: lastOf(g) };", self.page)
        self.assertIn("older.slug === g.slug && older.last === lastOf(g) && album.find(", self.page)

    def test_how_long_a_piece_takes_is_what_was_measured_here(self):
        """The page said 10 to 30 minutes, and the first pieces took 93 and 122."""
        if shutil.which("node"):
            script = "const about = " + self.page.split("\nconst about = ")[1].split("\n/* Why a piece has stopped")[0]
            said = subprocess.run(["node", "-e", script + "\nfor (const took of [[], [93], [5, 9], [14, 36, 15], [7, 7, 7], [39, 40, 63, 90, 206], [300, 290]]) console.log(somethingNew({ took }, true).split(\", so\")[0]);"],
                                  capture_output=True, text=True, encoding="utf-8", timeout=60)
            takes = "A piece of this game takes "
            self.assertEqual((said.stdout.splitlines(), said.stderr), (["The first piece of a game can take an hour or two."] + [takes + one for one in (
                "about two hours", "a few minutes", "about a quarter of an hour", "a few minutes", "about an hour", "about 5 hours")], ""))

    def test_it_speaks_of_godot(self):
        self.assertNotIn("unity", self.page.lower())
        for words in ("<title>Seedworks Grove</title>", '"In Godot: "', '"godot-test": "a test in the running game"', "the game's Godot setup has changed"):
            self.assertEqual(self.page.count(words), 1, words)

    def test_it_has_the_name_of_the_studio_that_it_shows(self):
        """The pretend studio looked like the real one. A game begun from its page is made in the real studio, and never came up there."""
        self.assertIn('<b id="name">Seedworks Grove</b>', self.page)
        steps = ['  const name = byId("name").textContent = studio.studio.name || "Seedworks Grove";', 'document.title = (n ? "(" + n + ") " : "") + name;']
        self.assertEqual(sorted(steps, key=self.made("readOut").index), steps)

    def test_every_colour_is_a_token(self):
        style = self.page.split("<style>")[1].split("</style>")[0]
        after = style.split("/* ==== base ==== */")[1]
        self.assertLessEqual(set(re.findall(r"#[0-9A-Fa-f]{3,8}\b", after)), {"#fff", "#FFFFFF"})

    def test_a_small_window_keeps_no_room_for_what_scrolls_along(self):
        """There the title and the buttons of a panel do not lie over the text. A rule that still kept room for
        them would let Page Down move a few lines at a time, so each one that keeps some is taken back by name."""
        wide, small = self.page.split("@media (max-height: 520px), (max-width: 480px) {")
        small = small.split("\n}\n")[0]
        keep = set(re.findall(r"^(\.panel-all\S*) \{[^}]*--(?:title|row): [1-9]", wide, re.M))
        self.assertEqual(keep, {".panel-all", ".panel-all:has(.decide)"})
        self.assertEqual(set(re.search(r"^  (.+) \{ --title: 0px; --row: 0px; \}", small, re.M).group(1).split(", ")), keep)
        self.assertIn(".panel-top .btn, .decide button { scroll-margin: 10px; }", small)  # or the edge cuts their outline

    def test_in_a_small_window_the_drawer_scrolls_as_a_whole(self):
        """There its title takes half of it, so the title goes along with the text. Which of the two boxes scrolls, rolls()
        says: whoever asked the sheet itself would lose the line that is being read."""
        small = self.block("(max-height: 520px), (max-width: 480px)")
        self.assertIn("  #drawer { overflow-y: auto; ", small)
        self.assertIn("  .drawer-all { flex: 1 0 auto; overflow: visible; }", small)  # and fills it: a click under a short tab is no click beside the drawer
        self.assertIn('\nconst rolls = () => getComputedStyle(sheet).overflowY === "auto" ? sheet : drawer;\n', self.page)
        self.assertIn("sheet.contains(node) ? rolls() : null", self.made("intoView"))
        keys = self.page.split('\ndrawer.addEventListener("keydown", ')[1].split("\n});\n")[0]
        self.assertIn('!e.target.closest(".drawer-top") || rolls() === drawer) return;', keys)  # the rest is for the sheet alone
        self.assertNotRegex(self.page.replace(keys, ""), r"\bsheet\.(?:scroll|client|offset|getB)")
        # and Tab leads from the tabs to the beginning of the sheet, where the browser itself would show its middle
        self.assertIn('if (rolls() === drawer && e.relatedTarget && e.target.matches("section:not(:active)")) '
                      'e.target.scrollIntoView({ block: "start", behavior: "instant" });', self.page)
        # and the ring of the keys goes round what is in sight: round the sheet only its two sides would be seen
        self.assertIn("  .drawer-all:has(> section:focus-visible) { outline: none; }", small)
        self.assertIn("  #drawer:has(> .drawer-all > section:focus-visible) { outline: 3px solid ", small)

    def test_in_a_narrow_window_the_drawer_is_as_wide_as_the_page(self):
        """100vw is the scroll bar of the page too. Firefox cut that much off the beginning of every line."""
        self.assertIn("  #drawer { width: 100%; border-left: 0; }", self.block("(max-width: 640px)"))

    def test_in_a_narrow_window_all_the_tabs_are_seen(self):
        """Their row has no scroll bar. In a window of 500 pixels the last tab lay beyond the edge, and nothing said so."""
        self.assertIn(" overflow-x: auto; scrollbar-width: none; }\n.tab { flex: none; ", self.page)  # else this rule is not needed
        closer = "\n@media (max-width: 720px) { .tabs { gap: 0; } .tab { padding-inline: 7px; gap: 4px; } }"
        self.assertIn(closer, self.page)
        self.assertLess(self.page.index("\n.tab { "), self.page.index(closer))  # the later rule counts
        self.assertIn("  .tabs { margin: 12px -16px 0; padding-inline: 4px; }", self.block("(max-width: 640px)"))

    def test_nothing_jumps_when_a_drawer_or_a_panel_opens(self):
        """The page keeps the room of its scroll bar then. The class that says there was one is the name of nothing else:
        "bar" is the head of the page, and brought its padding along."""
        self.assertIn("\nhtml.has-bar:has(dialog[open]) { scrollbar-gutter: stable; }\n", self.page)
        self.assertIn('document.documentElement.classList.toggle("has-bar", innerWidth > document.documentElement.clientWidth);', self.made("over"))
        self.assertEqual(self.page.count("has-bar"), 2)

    def test_low_and_narrow_the_sky_is_only_words(self):
        """Such as half the screen of a small laptop: else nothing of the card is seen but its buttons. And as the words then
        stand on the hills, no tree stands there: each one has the colour --wood, or one of two names."""
        self.assertIn("\n@media (max-height: 700px) and (max-width: 640px) { .trees, .hero .greet { display: none; } "
                      ".words { padding-bottom: 12px; } .hills { --wood: transparent; } .firs { display: none; } }\n", self.page)
        self.assertIn("  .hilltop { display: none; }", self.block("(max-width: 640px)"))
        hills = self.page.split('<symbol id="hills"')[1].split("</symbol>")[0]
        self.assertEqual(re.findall(r'<path class="(\w+)"', hills), ["firs", "hilltop"])

    def test_the_hills_reach_both_ends_of_a_very_wide_window(self):
        """There are screens of 5120 pixels, and there the hills ended before the window did, as if cut with a knife. The pieces are
        1600 long and stand side by side. The one that is as drawn ends where the 1440 pixels of the page end."""
        begin, long = map(int, re.search(r'class: "hills", viewBox: "(-\d+) 0 (\d+) 130"', self.page).groups())
        self.assertIn("\n.hills { position: absolute; bottom: var(--soil); right: calc(var(--beside, max(0px, (100% - 1440px) / 2)) - "
                      + "%dpx); width: %dpx; height: 130px; }\n" % (begin + long - 1600, long), self.page)
        moves = re.search(r'\n    \[(.*"")\]\.map\(\(transform\) => shape\("use", \{ href: "#hills", width: 1600, ', self.page).group(1)
        at = sorted(int(x or 0) - (1600 if turned else 0) for x, turned in re.findall(r'"(?:translate\((-?\d+)\)( scale\(-1 1\))?)?"', moves))
        self.assertTrue(all(b - a <= 1600 for a, b in zip(at, at[1:])), at)  # no gap
        self.assertLessEqual(at[0], 1600 - (5120 + 1440) // 2)
        self.assertGreaterEqual(at[-1] + 1600, 1600 + (5120 - 1440) // 2)

    def test_the_sun_does_not_lie_under_the_words_in_the_corner(self):
        """Those stand over the trees, and one tree is narrower than they are. Where there is no room beside them, there is
        no sun."""
        self.assertIn("\n.trees:not(:has(li + li)) { flex-grow: 99; max-width: 11.5rem; }\n", self.page)
        self.assertIn("\n@container (max-width: 40px) { .scene:not(:has(li + li)) > .air > * { display: none; } }\n", self.page)
        style, was = self.page.split("</style>")[0], ""
        while style != was:
            was, style = style, re.sub(r"(?<!:has)\([^()]*\)", "", style)
        self.assertNotRegex(style, r":has\([^)]*:has\(")  # a browser drops a rule with one inside the other, and says nothing

    def test_larger_letters_get_the_facts_over_the_buttons_in_time(self):
        """How much room the facts need beside the buttons goes by the letters, so the style asks in rem. Where they do not
        stand beside them, they stand over them."""
        self.assertIn("\n@container (min-width: 49.4rem) {\n  .now-foot:has(> .decide + *) { grid-template-columns: ", self.page)
        self.assertIn("\n@container (max-width: 49.39rem) { .now-foot > .weigh { order: -1; ", self.page)

    def test_the_table_of_an_experiment_is_no_wider_than_it_has_to_be(self):
        """Seven columns are usual, and the last ones are what was measured."""
        self.assertIn("\n.results th, .results td { padding: 8px 8px 8px 0; ", self.page)
        self.assertRegex(self.page, r"\n\.bar-of \{[^}]* min-width: 40px; \}")

    def test_a_box_that_goes_on_says_so(self):
        """Firefox shows no scroll bar until the mouse moves in the box. So there is a shade at the edge behind which there is
        more. The cover before it moves with the text ("local"): it is as long as the shade and the empty room at the end."""
        self.assertIn("\n.scroll { overflow-x: auto; background: linear-gradient(270deg, var(--card) 22px, transparent) 100% 0 / 36px 100% no-repeat local, "
                      "radial-gradient(farthest-side at 100% 50%, var(--shade), transparent) calc(100% - 1px) 0 / 12px 100% no-repeat; ", self.page)
        self.assertIn("\n.panel-all, .paper { --under: var(--card); background: linear-gradient(0deg, var(--under) 26px, transparent) 0 100% / 100% 40px no-repeat local, "
                      "radial-gradient(farthest-side at 50% 100%, var(--shade), transparent) 0 100% / 100% 12px no-repeat, var(--under); ", self.page)
        brief = re.search(r"\n\.paper \{ (--under: var\(--quiet\); [^}]*)\}", self.page).group(1)
        self.assertIn(" padding: 14px 16px; ", brief)
        self.assertNotIn("background", brief)  # one of its own would take the shade away

    def test_in_contrast_colours_the_chosen_half_of_a_switch_stands_out(self):
        """Windows puts its own colours in place of the page's. Without this both halves look alike."""
        self.assertIn('  .switch button[aria-pressed="true"] { forced-color-adjust: none; background: Highlight; color: HighlightText; }',
                      self.block("(forced-colors: active)"))

    def test_in_contrast_colours_the_words_of_a_pill_can_be_read(self):
        """It keeps its own ground there. In Firefox its words took the person's own colour, and in a dark theme "Review" was white
        on white. So whatever keeps its ground and has words on it says itself which colour they have."""
        block = self.block("(forced-colors: active)")
        self.assertRegex(block, r"\n  \.stone, \.state, [^{\n]*\.box, [^{\n]* \{ forced-color-adjust: none; \}\n")
        self.assertIn("\n  .state, .box { color: var(--ink); }", block)
        self.assertRegex(self.page, r"\n\.stone \{[^}\n]* color: var\(--ink\); ")
        self.assertIn("\n.state.doing { background: var(--agent); color: #fff; }", self.page)  # the longer rule counts

    def test_in_contrast_colours_too_a_box_that_goes_on_says_so(self):
        """There the browser takes away every background that is drawn. So these three boxes keep their own, made of the person's
        colours alone, and what stands in them is the browser's again."""
        block = self.block("(forced-colors: active)")
        rule = re.search(r"\n  \.panel-all, \.paper, \.scroll \{ forced-color-adjust: none; ([^}]*)\}", block).group(1)
        self.assertIn("\n  :is(.panel-all, .paper, .scroll) > * { forced-color-adjust: auto; }", block)
        set_here = dict(re.findall(r"(--[a-z]+|color|border-color): ([^;]+);", rule))
        self.assertLessEqual({"--" + w for w in ("under", "card", "shade", "edge")} | {"color", "border-color"}, set(set_here))  # all that the three rules draw with
        for said in set_here.values():
            self.assertRegex(said, r"^(?:Canvas|CanvasText|color-mix\(in srgb, CanvasText \d\d%, Canvas\))$")

    def test_every_icon_exists(self):
        made = set(re.findall(r'<symbol id="([\w-]+)"', self.page))
        used = set(re.findall(r'"(i-[a-z]+)"', self.page)) | set(re.findall(r'href="#([\w-]+)"', self.page)) | set(re.findall(r'(?:drawing|icon)\("([\w-]+)"', self.page))
        self.assertLessEqual(used | {"mark"}, made)
        self.assertLessEqual(made, used | {"mark"} | set(re.findall(r'"#([\w-]+)"', self.page)))  # and none is left over

    def test_a_tree_for_every_stage(self):
        """Each kind of tree has a drawing for stage 2, 3 and 4. The seedling of stage 1 is the same for all."""
        trees = self.page.split("\nconst TREES = {")[1].split("\n};\n")[0]
        self.assertEqual(re.findall(r"^  (\w+): \[", trees, re.M), ["round", "pine", "slim"])
        self.assertEqual(len(re.findall(r"\(\) => \[mound", trees)), 9)
        self.assertEqual(sorted(re.findall(r"--(round|pine|slim): #", self.page)), ["pine", "round", "slim"])  # and a colour of its own

    def test_the_logo_is_one_symbol_with_its_own_colours(self):
        self.assertEqual(self.page.count('<symbol id="mark"'), 1)
        logo = self.page.split('<symbol id="mark"')[1].split("</symbol>")[0]
        self.assertNotIn("var(", logo)
        self.assertNotIn("currentColor", logo)
        # the ground, the trunks, the fir, the light on the big crown and the play sign in it
        self.assertEqual(re.findall(r' d="([^"]+)"', logo), ["M8 57H56",
                                                             "M14.5 56V46M50.5 56V46",
                                                             "M15 24L26 48H4Z",
                                                             "M32 56V36",
                                                             "M32 56V38",
                                                             "M19 18.5C20.2 14.5 23 11.7 26.5 10.5",
                                                             "M27.5 14.5L41 22.5L27.5 30.5Z"])
        self.assertEqual(set(re.findall(r'"(#\w+)"', logo)), {"#12291E", "#1F7F50", "#35B36A", "#8ACB4A", "#C98B4B", "#DCF4E4", "#FFD23F"})
        self.assertIn('byId("mark").children', self.made("favicon"))  # one copy: the favicon is made of it

    def test_one_press_does_one_thing(self):
        """A second click, or Enter held down, would fall on a button that nobody has read (D8)."""
        made = self.page.split("\nfunction button(")[1].split("\n}\n")[0]
        for rule in ("const second = (e) => e.detail > 1 || ", "if (second(e)) e.preventDefault()", "if (!second(e)) onClick(e)",
                     'if (e.repeat && e.key === "Enter") e.preventDefault()'):
            self.assertIn(rule, made)
        # Chrome counts anew when the second press is 3 pixels or half a second away, so its count alone is not enough
        self.assertIn('(e.detail === 1 && ("write" in node.dataset || "late" in node.dataset) && e.timeStamp - made < 1000)', made)
        self.assertIn('b.dataset.write = "";', self.page.split("\nfunction writer(")[1].split("\n")[0])
        self.assertEqual(len(re.findall(r'"button",|<button', self.page)), 1, "a button made without that rule")
        self.assertNotIn('".decide button"', self.page)  # the first one is Approve: a refusal never puts the focus there

    def test_a_press_that_began_in_the_drawer_does_not_close_it(self):
        """That is how text is selected: the mouse is let go beside the drawer."""
        self.assertIn('d.addEventListener("mousedown", (e) => { d.beside = e.target === d; if (d.beside) e.preventDefault(); });', self.page)
        self.assertIn('drawer.addEventListener("click", (e) => { if (e.target === drawer && drawer.beside && !sending) drawer.close(); });', self.page)

    def test_the_ring_of_the_keys_is_seen_on_a_game(self):
        """It lies inside, because the frame around a game cuts off what is outside of it."""
        self.assertRegex(self.page, r"\n\.plot \{[^}]* overflow: clip; ")
        self.assertIn("\n.game:focus-visible, .front:focus-visible { outline-offset: -4px; }", self.page)
        self.assertIn("\n.game:focus-visible { border-radius: var(--r-lg); }", self.page)

    def test_a_game_that_is_chosen_stays_under_the_hand(self):
        """The rows of the game above it go, and that is a third of a window. Its name stood above the edge then."""
        self.assertIn("      line.dataset.line = g.slug;", self.page)
        self.assertIn('lines.find((n) => n.matches(".open:hover") || n.querySelector("[data-key]:hover")) || (inUse && lines.find((n) => n.contains(document.activeElement)))', self.page)

    def test_what_has_the_focus_does_not_lie_under_the_foot_of_the_card(self):
        """The foot lies over the page, and with larger letters it is higher. The browser keeps as much of the page free as
        the style says, and the style knows it from the foot of the one card that is open."""
        self.assertIn(" scroll-padding: 16px 0 calc(var(--foot, 100px) + 3rem); }", self.page)
        self.assertIn('documentElement.style.setProperty("--foot", target.isConnected && !target.matches(".still") ? target.offsetHeight + "px" : "")', self.page)
        foot = self.made("foot")
        self.assertLess(foot.index("footHigh.disconnect();"), foot.index("footHigh.observe(node);"))
        # where the foot scrolls along it lies over nothing, and its height would be most of the window
        self.assertIn("  html { scroll-padding-bottom: min(120px, 35vh); }", self.block("(max-height: 520px), (max-width: 480px)"))

    def test_tab_leads_to_the_beginning_of_the_brief(self):
        """There may be no room for all of it, and the browser itself would show its middle. Somebody who comes back from another
        window finds the page where it was: the focus comes from no other node then. The same for the table on the path: its
        middle has no names over the columns."""
        self.assertIn('if ((first || e.relatedTarget) && !box.matches(":active")) box.scrollIntoView('
                      '{ block: box.getBoundingClientRect().top < 0 ? "start" : "nearest", behavior: "instant" }); first = false; });', self.made("fromItsTop"))
        card = self.made("gateCard")
        self.assertIn("\n  fromItsTop(paper);\n", card)
        self.assertIn('fromItsTop(results(x.table, "now/" + id))', self.made("experimentCard"))
        # a gate without a brief: there the note is the first one, and it must not lie under the foot
        self.assertIn('if ((first || e.relatedTarget) && !note.matches(":active")) note.scrollIntoView({ block: "nearest", behavior: "instant" }); first = false; });', card)
        self.assertEqual(card.count("let first = true;"), 1)

    def test_it_asks_only_the_routes_that_the_server_has(self):
        self.assertEqual(set(re.findall(r"/api/\w+", self.page)), {"/api/studio", "/api/gate", "/api/request", "/api/answer", "/api/experiment",
                                                                   "/api/wish", "/api/run", "/api/play", "/api/program", "/api/picture", "/api/draft", "/api/newer", "/api/story", "/api/models", "/api/model", "/api/styles", "/api/shelf", "/api/pulse", "/api/pointed", "/api/wait"})

    def test_a_decision_goes_through_its_guards(self):
        # No test here can run the page, so this one holds the lines a decision goes through (D8). Whoever
        # changes them looks at the page again, on a pretend studio.
        buttons = re.findall(r'(\w+)\("[^"]*"(?: \+ \(clear \? " yes" : ""\))?, "([\w/]+)", "([^"]+)", \(\) => decide\("(\w+)"(?:, note\.value)?\)\)', self.page)
        self.assertEqual(buttons, [
            ("writer", "gate/approve", "Approve", "approve"), ("writer", "gate/reject", "Reject", "reject"),
            ("writer", "gate/sure", "Yes, stop the game", "kill"),
            ("writer", "request/approve", "Approve", "approve"), ("writer", "request/later", "Not now", "reject"),
            ("writer", "request/sure", "Yes, close it", "reject")])
        self.assertEqual(self.page.count('decide("'), len(buttons))
        self.assertIn('b.disabled = sending || (!live && "write" in b.dataset);', self.page)  # not while the server does not answer
        self.assertIn("good: status === 200 && !!answer.ok }", self.page)  # and only a yes of the server is a yes
        # Nothing that changed meanwhile: the page looks first, and the server again, by the `seen` it sent with what was read.
        for about in ('"/api/gate", { project: slug, gate, decision, seen: w.seen,', '"/api/request", { project: slug, request: id, decision, reason, seen: r.seen }'):
            self.assertRegex(self.page, r"=> unchanged\(find, shown, .*\) && send\(" + re.escape(about))
        self.assertIn('const now = waits("gate", slug, gate); return now && gateStop(now).shows; }, shown = JSON.stringify(shows);', self.made("gateCard"))
        self.assertIn("shows: [w, known, ", self.made("gateStop"))  # w has its `seen`, which covers the brief and the parts too
        for more in ("s.checks.controls.map((c) => [c.id, c.status,", "s.checks.problems", "s.checks.bugs"):  # and `seen` does not cover these
            self.assertIn(more, self.made("gateStop").split("shows: ")[1])
        self.assertIn("if (JSON.stringify(find() || null) === shown) return true;", self.made("unchanged"))
        self.assertIn('\nconst noteKey = (slug, gate) => { const s = stateOf(slug), last = s && s.gates.stages[gate]; return [slug, gate, last ? last.ts : ""].join("/"); };\n', self.page)  # a note is for the round it was typed in
        self.assertIn('"said bad undecided", "This changed while you were reading.', self.page)  # gone once it is decided

    def test_what_cannot_be_taken_back_is_asked_once_more(self):
        """A stopped game and a closed request do not come back. The question has the focus on its "No, go back". Whoever hears
        the page was told only those two words, and in a small window the question stood above what was seen."""
        for key, back in (("gate/kill", "gate/back"), ("request/reject", "request/back")):
            asked = self.page.split('"%s", ' % key)[1][:1200]
            self.assertRegex(asked, r'\n +askTwice\(row, "[^\n]+",\n +writer\("btn stop", [^\n]+\n +button\("link", "%s", ' % back)
        twice = self.made("askTwice")
        self.assertIn('no.setAttribute("aria-description", question);', twice)
        self.assertIn('\n  focusOn(no);\n  intoView(row);\n  if (row.getBoundingClientRect().top < 0) row.scrollIntoView({ block: "start", behavior: "instant" });', twice)

    def test_a_card_that_was_opened_is_not_changed_under_the_hand(self):
        """The open card stays as it was read, and says so when the server has something new."""
        line = self.made("openLine")
        self.assertIn("if (was && !fresh && (same || was.read)) {", line)
        self.assertIn('"This changed while it was open here."', line)
        self.assertIn("card.read = true;", self.made("looked"))
        # `fresh` is for the one drawing that was asked for, also when that drew nothing: left up, the next news would exchange the card
        self.assertIn("  fresh = false;", self.made("render").split("  for (const s of sections) {")[1].split("\n  }\n")[1])
        self.assertNotIn("fresh", self.section("waiting"))
        self.assertIn("if (e.detail > 1 ", self.made("foot"))  # a question in place of a button: the second press of a double click

    def test_a_new_visit_leaves_the_open_card_alone(self):
        """After a while the first key or click exchanged the open card: Enter on "Approve" approved another game's gate, and
        what was typed was gone."""
        hand = self.made("hand")
        for name in ("chosen", "open", "held", "doubt", "fresh"):
            self.assertNotRegex(hand, r"\b%s\b" % name)
        # An answer that stood there goes, and leaves no line. Nobody has read the card that comes: no key and no click may fall on it.
        steps = ["told = just, used = document.activeElement;", "firstLook = !latest;", "since = latest || new Date(now - 864e5).toISOString();", "if (told) putAway();",
                 'if (past.length) path.classList.add("moved");', "past.length = 0;", "lastLook = new Date(now).toISOString();", "if (studio) render();",
                 "const again = !!used.dataset.key && document.activeElement.dataset.key === used.dataset.key;",  # a button in the drawer, drawn anew: the first Enter on it did nothing
                 "if (told && (used === document.body || !(used.isConnected || again))) {", 'toOpen("instant");', 'if (e.key === "Enter" || e.key === " ") e.preventDefault();',
                 'if (path.matches(".moved")) setTimeout(() => path.classList.remove("moved"), 1000);', "if (Math.abs(now - before) < 1e4 && lastLook) return;"]
        self.assertEqual(sorted(steps, key=hand.index), steps)
        self.assertIn('const h = byId("now-h") || byId("step-h");\n  if (h) toTop(h, behavior); else focusNear("waiting", 0, true);', self.made("toOpen"))  # its head, and not a button
        self.assertIn("putAway();\n  render();\n  toOpen(smoothly());", self.made("onward"))
        self.assertIn('addEventListener(kind, hand, { capture: true, passive: kind === "wheel" });', self.page)  # a passive one could not stop the key

    def test_the_mouse_presses_nothing_that_came_under_it_by_itself(self):
        """The lines over the open card went and it moved up, or a gate took the place of what the page suggests: a click that was
        meant for the note, or for "Start that", approved a gate. And where only the click was stopped, the first space that was typed did."""
        self.assertIn("\n.path.moved button, .path.moved ~ .wide button { pointer-events: none; }", self.page)
        self.assertIn(', path = byId("waiting").parentNode;\n', self.page)
        follow = self.made("followPath")
        steps = ['const idle = open === "next" && !chosen;', "if (idle && handy()) return;", "if (chosen || at(open) < 0) open = ", "  held = at(open) < 0 ? null : ", 'if (idle && held) path.classList.add("moved");']
        self.assertEqual(sorted(steps, key=follow.index), steps)
        self.assertEqual(self.page.count('classList.remove("moved")'), 1)  # a second after the hand is back, and not before

    def test_what_waits_is_seen_without_scrolling_past_what_was_decided(self):
        """After four answers the page said that one thing waits, and showed nothing but the four answers in the whole window.
        Where nothing waited they stood there still, above all that was new."""
        path = self.section("waiting")
        self.assertIn("older = d.past.filter(Boolean).length - 1,", path)
        self.assertLess(path.index("put(trail, [...lines,"), path.index('line("past/" + i, "past"'))  # also the newest one: two screens of a phone stood above the card
        self.assertIn("p && (older < 1 || d.told || i === last) && line(", path)
        self.assertIn('told: opened.has("past")', path)  # else the button would change nothing: a section is drawn when what it shows has changed

    def test_the_times_on_an_open_card_follow_the_calendar(self):
        """The card stays as it was read, and went on saying "waiting since 14:20" the next day, and after a flight to another time zone."""
        self.assertIn("\n    const now = new Date().toDateString() + new Date().getTimezoneOffset() + JSON.stringify(data);\n    if (now === s.last) continue;\n", self.made("render"))
        self.assertIn('\nconst timed = (cls, say) => { const node = el("span", "timed " + cls, say()); node.say = say; return node; };\n', self.page)
        self.assertIn('\nconst onTime = (card) => { for (const t of card.querySelectorAll(".timed")) if (t.textContent !== t.say()) t.textContent = t.say(); for (const t of card.querySelectorAll(".by-run")) if (t.run !== byItself()) t.draw(); return card; };\n', self.page)
        self.assertIn("    aside(was, null);\n    onTime(was);\n", self.made("openLine"))
        self.assertIn("if (just) lines.splice(just.at, 0, doneLine(items > 0));\n  else if (d.stays) { const card = onTime(drawnLine(open)); lines.splice(held.at, 0, b ? aside(card, b, items > 0) : card); }",
                      self.section("waiting"))  # its item is gone, and it still stands there
        self.assertIn('since ? timed("since num", since) : null', self.made("band"))
        self.assertIn('line("past/" + i, "past", p.head + when(p.ts) + (p.outcome || ""), ', self.section("waiting"))  # nor does the line of what was settled stay as it was
        for name in ("gateCard", "requestCard", "experimentCard", "buildCard", "aside"):  # each time that can stand on an open card is said by a function
            card = self.made(name)
            times = re.findall(r"\b(?:when|atTime|onDay)\(", card)
            self.assertTrue(times, name)
            self.assertEqual(len(re.findall(r'\(\) => (?:"[^"]*" \+ |capital\()?(?:when|atTime|onDay)\(', card)), len(times), name)

    def test_the_time_beside_the_checks_is_true_for_all_of_them(self):
        """While a new run went on, its first answer gave its time to the five old ones beside it."""
        self.assertIn("const at = controls.map((c) => c.ts).filter(Boolean).sort()[0], ", self.made("gateCard"))
        self.assertIn('seenBox("Checked", at ? timed("", () => "last run " + atTime(at)) : "", ', self.made("gateCard"))

    def test_the_answer_to_the_last_round_makes_way_for_the_new_one(self):
        """A gate that is asked for again has the same key as the answer that still stands there: "Decide" did nothing the first time."""
        self.assertTrue(self.made("openCard").split("\n")[1].startswith("  if (just || (key !== open && gone())) putAway();"))

    def test_a_note_that_was_typed_is_kept_until_it_is_sent(self):
        """It was gone when the page was loaded again."""
        start, keep = self.page.split('\nconst NOTES = "seedworks-grove/notes";\n')[1].split("\nfunction keepNote(key, text) {\n")
        self.assertIn('JSON.parse(localStorage.getItem(NOTES))).filter(([, text]) => typeof text === "string")); } catch (e) { /*', start)  # where nothing may be kept, it lasts as long as the page
        keep = keep.split("\n}\n")[0]
        steps = ["readNotes();", "delete drafts[key];", "if (text) drafts[key] = text;", ".slice(-20)", "try { localStorage.setItem(NOTES, JSON.stringify(drafts)); } catch (e) {"]  # the newest twenty
        self.assertEqual(sorted(steps, key=keep.index), steps)
        self.assertEqual(self.page.count("setItem(NOTES"), 1)
        self.assertEqual(self.page.count("readNotes();"), 2)  # at the start, and before each writing: else the second window of this page would drop the note of the first
        card = self.made("gateCard")
        self.assertIn("note.key = noteKey(slug, gate);", card)
        self.assertIn('note.value = drafts[note.key] || "";', card)
        # Asked for at each letter: a card that stands open may be older than the gate that waits. Under the older round, the words were gone with the click that drew the new card.
        # And between two rounds they went into the box of the next one: the person had typed on after the gate was decided in a second window.
        self.assertIn('note.addEventListener("input", () => { if (waits("gate", slug, gate)) keepNote(note.key = noteKey(slug, gate), note.value); ', card)
        self.assertIn('if (note) keepNote(note.key, "");', self.made("written"))  # a decision takes it out, also one whose answer came later

    def test_a_note_is_called_unsent_only_when_it_is(self):
        """A second window of the page had sent it, and this one said that it was not sent. And words that were typed after a click whose
        answer got lost went with the card, without a word."""
        self.assertIn('\nconst unsent = (card, b) => [...card.querySelectorAll("textarea")].some((note) => { const words = note.value.trim(), went = (b.answers && b.answers[note.name] || {}).words || b.note || ""; return !["", note.defaultValue.trim(), went.trim()].includes(words); });\n', self.page)
        self.assertIn("return did ? { by: g.by, did, ts: g.ts, note: g.note } : ", self.made("became"))  # what went out stands in the game's own record
        self.assertIn("typed = !!b && unsent(node, b), ", self.made("aside"))
        self.assertIn("gone: b && [b, headOf(b), unsent(drawnLine(open), b)], ", self.section("waiting"))  # also for words that are typed after it was over
        self.assertIn("Date.parse(b.ts) > late.at - 2000 && !unsent(card, b)) {", self.made("followPath"))  # else the card stays, and says so

    def test_a_note_that_is_full_says_so(self):
        """The browser cuts what is longer, and says nothing."""
        card = self.made("gateCard")
        self.assertIn("note.maxLength = 5000;", card)
        self.assertIn('full = el("small", "", "It is full."), filled = () => { full.hidden = note.value.length < note.maxLength; };', card)
        self.assertEqual(card.count("filled();"), 2)  # when the card is drawn, and with each letter
        self.assertIn('el("h3", "split", "A note, if you want to leave one", full)', card)

    def test_it_says_whether_a_click_counted(self):
        send = self.page.split("\nasync function send(")[1].split("\n}\n")[0]
        self.assertIn("bad = whyNot(got, where === onCard, lost);", send)
        why = self.page.split("\nconst whyNot = ")[1].split("\n/*")[0]
        self.assertIn('status === 0 || status === 200 ? "The dashboard server did not answer, so it is not known whether this counted. " + (lost || (card ? LOOK_LATER : '
                      '"Close this, and look at the request again when the page is connected."))', why)  # a panel stays as it is, and would wait for ever
        self.assertIn('status >= 500 ? "That did not work. " + (card ? "As long as this stands here, nothing was decided. " : "") + "Try again in a moment. '
                      'If it says the same again, show this to Claude Code: " : "This was refused: "', why)
        self.assertIn("const unsure = where === onCard && (status === 0 || status === 200 || status >= 500);", send)  # only the card goes when the record has the decision after all
        self.assertIn("if (unsure) doubt = {", send)
        # Beside "You sent back stage 2" it is not true any more that nothing was decided. A click that came too late keeps its words.
        self.assertIn('el("p", "said f " + (good ? "good" : unsure ? "bad unsure" : "bad"), good ? text(answer) : bad);', send)
        self.assertRegex(self.page, r"\n\.spot\.over \.decide, .*, \.spot\.over \.answer:has\(\.unsure\) \{ display: none; \}\n")

    def test_nothing_was_decided_is_not_said_any_more_once_something_was(self):
        """The gate had changed, so the press counted for nothing and the card said so, in the page's words or in the server's. Then
        the gate was decided in Claude Code, and the same card said "Nothing was decided" and "You approved stage 1"."""
        self.assertIn("\n.spot.over .undecided { display: none; }", self.page)
        self.assertIn('"said bad undecided", "This changed while you were reading. Here it is as it is now. Nothing was decided.");', self.made("unchanged"))
        self.assertIn('  if (/, then decide\\.$/.test(bad)) note.classList.add("undecided");', self.page.split("\nasync function send(")[1].split("\n}\n")[0])
        server = (PAGE.parents[1] / "server.py").read_text(encoding="utf-8")
        self.assertRegex(server, r'\nGATE_CHANGED = "Nothing was decided\. [^"\n]*, then decide\."\n')
        self.assertRegex(server, r'\nGATE_GONE = "Nothing was decided\. [^"\n]* any more\."\n')  # a click that came too late keeps its words

    def test_a_card_whose_item_is_gone_keeps_its_place(self):
        """Somebody else answered, or its file cannot be read for a moment. No other card's button may come under the hand."""
        follow, aside = self.made("followPath"), self.made("aside")
        self.assertIn("if (sending || (card && card.read)) return;", follow)  # what was read, and what is on its way, stays open
        self.assertIn('if (on) on.dataset.late = "";', aside)  # the button in place of the deciding ones takes no click in its first second
        self.assertIn("Your note was not sent. Copy it if you want to keep it.", aside)
        # An answer that was cut off: the game's own record says whether it was written down.
        self.assertIn("doubt = { key: open, title, next, at: began };", self.page)
        self.assertIn("const late = doubt, b = late && late.key === open && !sending ? became(held.stop) : null;", follow)

    def test_a_card_about_what_is_said_in_claude_code_tells_what_became_of_it(self):
        """No click decides these, so the page has only the game's own record to go by. One whose file cannot be read may come back."""
        became = self.made("became")
        for words in ('if (!w && s && s.stopped) return { head: "This game is stopped" };',
                      's && !play && underWay(slug) ? { head: "Claude Code is at work on this game now" } : !s || tickets.some(hurt) || unread() ? { lost: true }',  # hurt: TestWhichTicketIsDamaged
                      'blocked ? "Nothing is blocked any more" : play ? "This does not wait to be played any more" : ',
                      'if (!w && ["approved", "ran"].includes(x.status)) return { by: x.by, did: "said yes to the plan of " + id };',  # and by whom
                      'x.status === "abandoned" ? { head: x.id + " was given up", over: true, note: x.abandon_reason }'):
            self.assertIn(words, became)

    def test_the_path_has_what_waits_for_the_person_although_no_click_decides_it(self):
        """The page said that nothing else waits for a yes or no, while the plan of an experiment waited for exactly that, a ticket
        for an answer, or a wish that was built for somebody who plays it."""
        self.assertIn("\nconst MOVES = { blocked: blockedStop, plan: planStops, run: runStops, build: buildStop, play: playStop };\n", self.page)
        self.assertIn("\nconst moves = () => Object.keys(MOVES).flatMap(movesOf);\n", self.page)  # in the order in which they stand there
        self.assertIn("\nconst movesOf = (kind) => byItself() ? [] : studio.games.filter((g) => stateOf(g.slug)).flatMap((g) => MOVES[kind](g.slug)).filter(Boolean);\n", self.page)  # from every game that can be read
        # behind what is counted and behind damage that may hide more of that, before damage that hides nothing
        self.assertIn("return [...onPath().flatMap((w) => STOPS[w.kind](w)), ...(hides ? mend : []), ...moves(), ...(hides ? [] : mend)];", self.page)
        stop, card = self.made("moveStop"), self.made("moveCard")
        self.assertNotIn(" w:", stop)  # so it is not counted, and there is no number on its stone
        self.assertIn("shows: [g.title, g.folder, stop], card: moveCard", stop)  # all that stands on the card: when it changes, the card says so
        self.assertIn("[title, happens, words] = COMMANDS[name](slug, id || tickets);", card)
        for line in ('quote ? el("div", "sub", longText("p", "", quote, ', 'el("p", quote ? "about small" : "sub", happens)', "inLines(rows, !tickets), ", 'small ? el("p", "soft small how by-now", small) : null'):
            self.assertIn(line, card)
        self.assertIn('foot(el("div", "decide", part(title, toPaste(words))), null, " still")', card)
        for kind, name, title, words, command in (
                ("blocked", "unblock", "title: areBlocked(list.length)", "Claude Code tells you what is in the way. When it has your answer, the work goes on.", "COMMANDS.build(slug, tickets)[2]"),
                ("plan", "say-yes", 'title: "Shall this be tried?"', "The plan is written, and nothing runs before your yes. Claude Code shows it to you and asks you.", "COMMANDS.experiment(slug, id)[2]"),
                ("play", "judge", 'title: "Play it, and say how it is"', "No program can say whether it is what you wanted. Claude Code starts the game for you and writes down what you say about it.", "COMMANDS.play(slug)[2]")):
            made = self.page.split('moveStop("%s", slug, "%s", { ' % (kind, name))
            self.assertEqual(len(made), 2, kind)
            self.assertIn(title, made[1].split("\n")[0])
            self.assertRegex(self.page, r'\n  "?%s"?: \(slug(?:, \w+)?\) => \["[^"]+", (?:\(wasBuilt.+?\) \+ )?"%s", %s\],\n' % (name, re.escape(words), re.escape(command)))
        self.assertIn(' any more, tell Claude Code that you give it up."', self.made("blockedStop").split(', rows, tickets: list.map((t) => t.id),\n    small: "If you do not want ')[1])

    def test_the_plan_of_an_experiment_waits_for_a_yes(self):
        plans = self.made("plansIn")
        self.assertIn('s.stopped ? [] : s.experiments.list.filter((x) => x.status === "draft" && !x.problem && !x.changed && x.variants.length && !waits("trial", slug, x.id));', plans)  # one without a version is not written yet
        about = self.page.split("\nconst aboutPlan = ")[1].split("\n")[0]
        self.assertIn('const quote = "\\u201c" + x.question + "\\u201d";', about)
        self.assertIn('return { id: x.id, ', about)
        self.assertIn('text: quote, quote, rows: x.variants.map((v) => [v, wordsFor(x.tests || {}, v, "")])', about)  # what each version tries; a server from before this page does not say it
        self.assertIn("inLines(rows, !tickets)", self.made("moveCard"))  # to its end: that is what the yes is about
        stops = self.page.split("\nconst planStops = ")[1].split("\n")[0]
        self.assertIn('plansIn(slug).map((x) => moveStop("plan", slug, "say-yes", { ...aboutPlan(x), ', stops)

    def test_an_experiment_that_was_approved_and_left_is_the_persons_move(self):
        """Its window was closed after the yes. Nothing on the path said so, and the page called it a move to look at something else."""
        self.assertIn("return s.stopped || underWay(slug) ? [] : s.experiments.list.filter((x) => x.stalled && !x.problem && !x.changed);", self.made("leftIn"))
        stops = self.page.split("\nconst runStops = ")[1].split("\n")[0]
        self.assertIn('leftIn(slug).map((x) => moveStop("run", slug, "try-out", { ...aboutPlan(x), ', stops)
        self.assertRegex(self.page, r'\n  "try-out": \(slug, id\) => \["Have it tried out", "[^"]+", COMMANDS\.experiment\(slug, id\)\[2\]\],\n')
        self.assertIn('...whose(x.by, "said yes to this plan"), ". Nobody has tried it out since."', stops)
        became = self.made("became")
        words = ['if (!w && key.startsWith("run/") && (x.status === "ran" || underWay(slug))) return { head: x.status === "ran" ? id + " has run" : ', 'if (!w && ["approved", "ran"].includes(x.status))']  # the card did not wait for the yes
        self.assertEqual(sorted(words, key=became.index), words)
        self.assertIn("| `approved` | `run` |", (PAGE.parents[2] / ".claude" / "skills" / "run-experiment" / "SKILL.md").read_text(encoding="utf-8"))  # so that is what the command does

    def test_a_card_that_is_over_does_not_say_how_things_stand(self):
        """"No agent on this computer is at work on this game" stood above "Claude Code is at work on this game now"."""
        self.assertIn('" by-now", quiet ? whoIsOn(slug) + " at work on this game now. " ', self.made("buildCard"))
        self.assertIn('left.length ? el("p", "by-now", (some ? left.length + " of them "', self.made("buildCard"))  # "If that agent's window was closed, nobody goes on with it."
        self.assertIn('small ? el("p", "soft small how by-now", small) : null', self.made("moveCard"))  # "Nobody has tried it out since."
        self.assertRegex(self.page, r"\n\.spot\.over \.decide, .*, \.spot\.over \.by-now, .* \{ display: none; \}\n")

    def test_the_path_does_not_end_above_what_is_hidden(self):
        """With nine things to decide it ended with "Nothing else waits for your yes or no", and three of them stood behind "Show all"."""
        waiting = self.section("waiting")
        self.assertIn('d.end && (d.all || !hidden.some((s) => !s.quiet)) ? line("end", ', waiting)
        self.assertIn('some = list.filter((s, i) => s.w ? i < 6 : s.key === "mend" || list.slice(items, i).length < 3)', waiting)  # six to decide, three others, and what is damaged always
        self.assertIn('return list.some((s) => !s.quiet) ? ["Then you are done.", ', self.made("ending"))
        self.assertIn("hidden = list.filter((s) => !some.includes(s) && (just || s.key !== open));", waiting)  # the open card is there to be read, wherever it stands
        # and with the keys what comes in is seen: the button stands below it, and in a small window only its word changed
        self.assertIn('if (d.all) backInView(byKey("all/waiting")); else focusOn(byKey(hidden[0].key), !e.detail);', waiting)

    def test_the_biggest_words_say_what_the_persons_move_is(self):
        """They said that nothing needs a yes or no while a ticket, a plan or a playtest waited."""
        standing = self.made("standing")
        said = ['silent.length ? ["For a while nothing was heard of an agent on ", namesOf(silent), ". Perhaps it waits for your answer in Claude Code."] : null',
                'say("blocked", (games, n) => [n === 1 ? "A ticket is" : n + " tickets are", " blocked in ", games, "."])',
                'say("plan", (games, n) => n === 1 ? ["The plan of an experiment in ", games, " waits for your yes."] : [n + " plans in ", games, " wait for your yes."])',
                'say("run", (games, n) => n === 1 ? ["An experiment in ", games, " was approved, but it did not run."] : [n + " experiments in ", games, " were approved, but they did not run."])',
                'say("build", (games, n) => [toBuild(n), " in ", games, ". No agent starts by itself."], (m) => !m.quiet && !m.lost)',
                'say("play", (games) => ["There is something to play in ", games, "."])].filter(Boolean);']
        self.assertEqual([standing.count(words) for words in said], [1] * 6)
        self.assertEqual(sorted(said, key=standing.index), said)  # the order of the path. Only the agent that may wait for an answer comes before all
        self.assertIn("words(namesOf(some.map((m) => m.slug)), some.reduce((n, m) => n + (m.tickets || [m]).length, 0))", standing)  # the games by their names, and how many tickets or plans in all of them
        self.assertIn('if (one) return { head: "It is your move", line: [one, two ? [" ", two] : "", more ? " There is more below." : ""] };', standing)
        self.assertLess(standing.index("if (one) return"), standing.index('"Nothing to do for now"'))
        # the same for whoever hears the page, and for the game that is open at the start
        self.assertIn('words = asText(standing().head) + ".";', self.made("readOut"))
        self.assertIn('if (said !== null && said !== words) byId("live").textContent = words;', self.made("readOut"))
        self.assertIn("|| moves().filter((m) => !m.quiet).map((m) => gameOf(m.slug))[0]", self.made("choose"))

    def test_an_agent_that_fell_silent_before_it_touched_a_game_is_told_too(self):
        """Its very first call waited for an answer in Claude Code. The log knew no game of it yet, so the page said "no agent on this computer
        is at work", and offered in yellow to have the plan begun once more."""
        self.assertIn("a.quiet && !gameOf(a.project)", self.made("quietNowhere"))
        self.assertIn('some((s) => goneOn(s, last)) ? "" : last;', self.made("quietNowhere"))  # cut off, and somebody has gone on
        self.assertIn('!silent.length && quietNowhere() ? ["For a while nothing was heard of an agent. Perhaps', self.made("standing"))

    def test_an_agent_that_fell_silent_is_told_also_when_it_has_no_ticket(self):
        """The tech lead with the plan, or the producer with the brief of a gate, waited for an answer in Claude Code. After a quarter of an
        hour the page said "no agent on this computer is at work", and offered in yellow to have the same thing begun once more."""
        self.assertIn("\n  const silent = studio.games.filter((x) => !x.stopped && quietSince(x.slug)).map((x) => x.slug);\n", self.made("standing"))
        # Its window was closed, and a second one has written the plan by now. The first still counts for six hours, and nobody waits there
        self.assertIn('return last && s && !begun(slug).length && goneOn(s, last) ? "" : last;', self.made("quietSince"))
        self.assertIn('\nconst goneOn = (s, since) => s.recent.some((e) => e.ts > since && who(e) !== "You" && !ofYes(s, e));\n', self.page)
        self.assertIn("busy = underWay(slug), lost = quietSince(slug), ", self.made("buildStop"))  # two tickets of a plan are written, and none is begun
        step = self.made("nextStep")
        self.assertIn('lost = s && !s.stopped ? quietSince(g.slug) : "";', step)
        self.assertIn('more: lost ? [el("p", "", "Nothing was heard of an agent here since " + when(lost) + ". Look into Claude Code first: perhaps it waits for your answer."), more] : more, ', step)  # above every button that would begin the same thing
        self.assertIn(' go = busy || lost ? "btn" : "btn go";', step)
        self.assertIn('  if (!left && lost) return "Nothing was heard of an agent here since " + when(lost) + ". Perhaps it waits for your answer in Claude Code. " + toBuild(more) + ".";\n', self.made("waiting"))

    def test_a_yes_to_a_request_is_no_sign_that_somebody_went_on(self):
        """A yes on this page makes tickets, and the log does not say who made them. So the page forgot the agent that waited for an answer,
        and the note with which a stage was sent back: both looked as if somebody had gone on with them."""
        self.assertIn('\nconst ofYes = (s, e) => (e.type === "ticket.created" && s.requests.list.some((r) => r.tickets.includes(e.ticket))) || / was superseded by R-\\d+$/.test(e.facts.reason);\n', self.page)
        self.assertIn('reason = "%s was superseded by %s" % (rid, new_rid)', (PAGE.parents[2] / "tools" / "request.py").read_text(encoding="utf-8"))  # so the tool says it
        self.assertEqual(self.page.count("!ofYes(s, e)"), 2)

    def test_what_to_paste_is_looked_up_when_it_is_asked_for(self):
        """The card that says that a ticket cannot be read stays open as it was read. The file was mended meanwhile, and "What to paste" on it
        opened "Files of Frog Crossing are damaged", with an empty list."""
        panel = self.made("mendPanel")
        steps = ["const d = damaged(slug), ", '  if (!d.said.length) return openPanel(from, "Nothing is damaged any more", null);', "asText(damageWords([d]))"]
        self.assertEqual(sorted(steps, key=panel.index), steps)

    def test_no_button_is_called_by_the_id_of_a_stage(self):
        """"Go through the note: slice" was heard, and "slice" stands nowhere on the page."""
        self.assertIn('if (what && what.length && name !== "gate" && name !== "mend") b.setAttribute("aria-label", ', self.made("commandButton"))

    def test_the_grove_says_what_waits_in_a_game(self):
        hint, fronts = self.made("hint"), self.made("fronts")
        self.assertIn("blocked = of(blockedIn), plans = of(plansIn), left = of(leftIn);", hint)
        self.assertIn("blocked = blockedIn(slug).length, plans = plansIn(slug).length, left = leftIn(slug).length, ", fronts)
        said = ['g.waiting ? plural(g.waiting, "thing")', 'hurt.said.length ? "" : underWay(g.slug) ? ', "blocked ? areBlocked(blocked) : ", 'plans ? (plans === 1 ? "A plan waits" : plans + " plans wait") + " for your yes" : ',
                'left ? (left === 1 ? "An experiment" : left + " experiments") + " did not run" : ', 'of(toPlay) ? "Something to play" : ', "n ? toBuild(n) : "]
        self.assertEqual(sorted(said, key=hint.index), said)  # one thing about each game: the one that matters most
        self.assertIn('mine("experiment") ? mine("experiment") + " for you" : plans ? (plans === 1 ? "A plan" : plans + " plans") + " for you" : left ? left + " did not run" : ""', fronts)
        self.assertIn('" done" + (blocked ? ", " + blocked + " blocked" : "")', fronts)

    def test_a_check_that_a_damaged_file_overtook_is_not_called_passed(self):
        """It passed, and then a file that it looks at was damaged. The log says PASS until the checks run again."""
        self.assertIn('const outOfDate = (s, c) => c.status === "pass" && has(READS, c.id) && ', self.page)
        self.assertIn("c.status === status && !outOfDate(s, c)).length", self.made("weigh"))  # beside the yes
        self.assertIn('old = controls.filter((c) => outOfDate(s, c)), ran = controls.filter((c) => c.status === "pass" && !old.includes(c)), bad = controls.filter((c) => c.status === "fail"), '
                      "not = controls.filter((c) => !ran.includes(c) && !bad.includes(c) && !old.includes(c));", self.made("gateCard"))  # each stands in one list, and none in no list
        self.assertIn('checks.verdict === "PASS" && old.length ? OLD_PASS : VERDICT[checks.verdict]', self.page)  # and in Health

    def test_a_game_that_was_not_started_is_not_said_to_start(self):
        """C8 passes without --godot too, and /playtest asks for no more. Such a game may not even build."""
        tool = (PAGE.parents[2] / "tools" / "checks.py").read_text(encoding="utf-8")
        rule = re.search(r'\nconst notStarted = \(c\) => c\.id === "C8" && c\.status === "pass" && c\.summary\.endsWith\("([^"]+)"\);\n', self.page)
        self.assertIn('    if not godot:\n        return ("pass", rules + "; %s") if sound else ' % rule.group(1), tool)  # the last words of that pass
        self.assertIn('\nconst asks = (c) => notStarted(c) ? "The game keeps its rules" : wordsFor(ASKS, c.id, capital(c.name));\n', self.page)
        self.assertEqual(len(re.findall(r"wordsFor\(ASKS|\bASKS\[", self.page)), 1)  # nobody takes a check's name past it
        card = self.made("gateCard")
        self.assertIn('v === VERDICT.PASS && checks.controls.some(notStarted) ? "Every check passed, but none of them started the game itself. '
                      'Run the checks again to see whether it starts." : v ? v[1] : ', self.section("health"))
        for use, place in (("name = asks, ", card), ("some.map(asks)", self.made("checkNews")), ('el("b", "", asks(c))', self.section("health")),
                           ('  "check.run": (e, f) => has(ASKS, e.control) && has(CHECK_CHIP, e.status) && asks({ ...e, id: e.control, name: e.control }) + ', self.page)):
            self.assertIn(use, place)
        self.assertIn('[ran.some(notStarted) ? tick(null, "Whether the game starts in its window") : null, old.map(', card)  # the first of what is not checked
        self.assertNotIn("notStarted", self.made("weigh"))  # beside the buttons it counts as passed: else the card would be white after every /playtest

    def test_a_check_is_said_to_look_at_no_more_than_it_does(self):
        """C7 builds the rules with their tests. The whole game is built for C8 alone, and that may say at the same time that it does not build."""
        tool = (PAGE.parents[2] / "tools" / "checks.py").read_text(encoding="utf-8")
        self.assertIn('"""Build SimTests once per invocation, ', tool)
        self.assertIn('\n  C7: "The code of the rules builds", C8: "The game starts and keeps its rules", ', self.page)

    def test_it_says_that_no_agent_starts_or_stops_by_itself(self):
        """An agent works only while the conversation that started it is open."""
        for words in ("carry on with everything else", "the work ends"):
            self.assertNotIn(words, self.page)
        for words in ('and no agent on this computer is working on " + (n === 1 ? "it." : "them.")', "Nothing changes by itself.",
                      "It stops only when you tell it to", "No agent starts by itself."):
            self.assertIn(words, self.page)

    def test_a_yes_to_a_request_leads_on_to_the_builder(self):
        # every ticket has its name in it, however many they are: else /build looks for some itself, and leaves out what it is not sure of
        self.assertRegex(self.page, r'\n  build: \(slug, tickets\) => \["[^"]+", howBuilt\(.+?\) \+ "[^"]+",\n    withFolder\("/build", slug, \(tickets \|\| \[\]\)\.join\(" "\)\)\],\n')
        self.assertIn("match(/\\bT-\\d", self.page.split("\nconst madeOf = ")[1].split("\n")[0])  # out of the tool's words only the numbers: the command is there to be pasted
        build = (PAGE.parents[2] / ".claude" / "skills" / "build" / "SKILL.md").read_text(encoding="utf-8")
        for agent in ("tech-lead", "builder"):  # it takes tickets in backlog too
            self.assertIn("`%s` agent" % agent, build)
            self.assertTrue((PAGE.parents[2] / ".claude" / "agents" / (agent + ".md")).is_file())
        self.assertIn("- `kind: playtest` is the person's own work and does not count here", build)
        self.assertIn('s.tickets.list.filter((t) => !["playtest", "sketch"].includes(t.kind) && (busy ? ', self.made("unstarted"))  # so none is offered to it
        # after the click, when the request is read again, and beside the tickets while they wait
        for place in ('decision === "approve" ? (a) => (stateOf(slug) || {}).stopped ? null : goOn(slug, toBegin(slug, id, a ? built(madeOf(a)) : [])) : null', "unstarted(slug).some((t) => r.tickets.includes(t)) ? goOn(slug, ",
                      'd.begun.length || d.unstarted.length ? el("div", "foot", '):
            self.assertIn(place, self.page)
        self.assertIn("busy = underWay(slug), ", self.made("unstarted"))
        self.assertIn("  if (!tickets.length) return null;", self.made("goOn"))

    def test_an_answer_that_stays_offers_only_what_is_left_to_do(self):
        """While a builder was at work, and after both tickets were done, the answer still said "Get it built", with the command to copy."""
        self.assertIn("\nconst toBegin = (slug, id, made) => { const r = requestOf(slug, id); "
                      "return !r ? [] : r.tickets.length ? unstarted(slug).filter((t) => r.tickets.includes(t)) : made; };\n", self.page)  # all that were made only until the page has looked again
        done = self.made("doneLine")
        self.assertIn("const way = next ? next() : null, ", done)
        self.assertIn("JSON.stringify([title, sizeOf(g), left, way && way.textContent])", done)  # so the card is drawn again when that changes
        self.assertIn('el("p", "told f", text), way))', done)

    def test_after_a_yes_only_what_can_be_built_is_named_to_the_builder(self):
        """The command named the ticket to play too, which /build leaves out, and nobody said whose that one is."""
        decide = self.made("decideRequest")
        self.assertIn('play = r.done_when.some((x) => !x.check.endsWith("-test")),', decide)
        self.assertIn('built = (made) => play ? made.slice(0, -1) : made;', decide)  # however many outcomes went into one ticket
        self.assertIn('...madeOf(a).slice(built(madeOf(a)).length).map((t) => t + " is yours: you play it once the rest is built."), ', decide)
        tool = (PAGE.parents[2] / "tools" / "request.py").read_text(encoding="utf-8")  # those to be built come first, and then the one to play
        self.assertLess(tool.index('kind=max('), tool.index('plan.append(dict(title="Playtest: %s"'))
        self.assertEqual([c for c in catalog_schema.CHECKS if c.endswith("-test")], [c for c in catalog_schema.CHECKS if c in catalog_schema.TESTS])
        done = self.made("doneLine")
        self.assertIn("const way = next ? next() : null, ", done)  # once: it is made anew each time
        self.assertIn('button(left && !way ? "btn go" : "btn", "now/on", ', done)

    def test_the_first_tickets_of_a_game_are_not_built_before_its_plan_was_read(self):
        """They come with the plan. When its window was closed before the person had said yes, the page offered to have them built."""
        self.assertIn('const plan = s.tickets.list.every((t) => !t.request_ref && !t.experiment_ref && ["backlog", "ready"].includes(t.stage));', self.made("buildStop"))
        self.assertIn('plan ? el("p", "", "If you have not said yes to the plan of your game yet, let Claude Code show it to you first.") : null,', self.made("buildCard"))
        self.assertIn("the human reads them and says yes or what to change", (PAGE.parents[2] / ".claude" / "skills" / "gate" / "SKILL.md").read_text(encoding="utf-8"))

    def test_a_ticket_to_play_is_the_persons_own(self):
        """It stood among those that wait to be built, with a command that leaves it out. And once the rest of its wish was built,
        nothing said that only the person can go on now."""
        made = self.made("playtests")
        self.assertIn('t.kind === "playtest" && ["backlog", "ready", ...BEGUN].includes(t.stage)', made)
        self.assertIn('const all = s.tickets.list.filter((x) => sameWish(t, x)), wish = all.filter((x) => x.kind !== "playtest"), ', made)
        # what of it is not built yet or cannot be read (TestWhichTicketIsDamaged), whether anything is, and whether there was anything else
        self.assertIn('return [t, [...wish.filter((x) => x.stage !== "done" && !aside.includes(x) && !torn(x)), ...[...wish.filter(torn).map((x) => x.id), ...unread].map((id) => ({ id }))], wish.some((x) => x.stage === "done"), wish.length > 0];', made)
        self.assertIn("sameWish = (t, x) => t.request_ref ? x.request_ref === t.request_ref : !x.request_ref && !x.experiment_ref;", made)
        # nothing was built for a wish whose other tickets were all given up: the page asked to have it played, and said "This is built" beside "0 done"
        self.assertIn("\nconst toPlay = (slug) => playtests(slug).filter(([, rest, built, more]) => !rest.length && (built || !more)).map(([t]) => t);", self.page)
        self.assertIn("\nconst wasBuilt = (slug, tickets) => playtests(slug).every(([t, , built]) => built || !tickets.includes(t.id));\n", self.page)
        self.assertIn('\n  judge: (slug, tickets) => ["Play it", (wasBuilt(slug, tickets) ? "This is built. " : "") + "No program can say ', self.page)
        self.assertEqual(self.page.count("This is built."), 1)
        self.assertIn('quote: asks.join("; "),\n    rows: list.map((t) => [t.id, t.title || "(no title)"]), tickets: list.map((t) => t.id) }', self.made("playStop"))
        self.assertIn("filter(([, rest]) => rest.length && rest.every((t) => tickets.includes(t.id)))", self.made("buildStop"))
        self.assertIn("shows: [g.title, g.folder, busy && whoIsOn(slug), lost, left, rows, later, plan], card: buildCard };", self.made("buildStop"))
        self.assertIn('later.length ? el("p", "small num how", ids(later, 8), (later.length === 1 ? " is" : " are") + " yours to play once this is built.") : null', self.made("buildCard"))
        self.assertIn("play = toPlay(slug).map((t) => t.id).filter((t) => r.tickets.includes(t));", self.made("requestPanel"))
        self.assertIn('play.length ? goOn(slug, play, "judge") : null', self.made("requestPanel"))
        self.assertIn('\nconst isOpen = (t) => !["done", "blocked"].includes(t.stage) && t.kind !== "playtest";\n', self.page)
        work = self.section("work")
        self.assertIn("play: toPlay(selected).map((t) => t.id)", work)
        self.assertIn('d.play.length ? el("div", "foot", el("p", "num", ids(d.play, 8), (d.play.length === 1 ? " is" : " are") + " yours: play the game, and say how it is."), '
                      'commandButton("btn small", "work/play", "Play it", "judge", d.slug, d.play)) : null', work)

    def test_a_ticket_that_is_blocked_waits_for_the_person(self):
        """The drawer gave its number and nothing to do about it."""
        self.assertIn('return s.stopped || underWay(slug) ? [] : s.tickets.list.filter((t) => t.stage === "blocked" && !aside.includes(t));', self.made("blockedIn"))  # during a run the agents try first
        self.assertIn("aside = [...putAside(s), ...mayBeAside(s)];", self.made("blockedIn"))
        work = self.section("work")
        self.assertIn("blocked: blockedIn(selected).map((t) => t.id)", work)
        self.assertIn('stuck.length === 1 && stuck[0].title ? [own(stuck[0].title.', work)
        self.assertIn('d.blocked.length ? commandButton("link", "work/blocked", "See what is in the way", "unblock", d.slug, d.blocked) : null', work)

    def test_a_ticket_that_was_put_aside_waits_for_nobody(self):
        """Its file says "blocked" too: the person gave it up, or the experiment that it belongs to, or replaced or closed its request."""
        aside = self.made("putAside")
        self.assertIn('t.stage === "blocked" && (t.given_up || over.includes(t.request_ref) || over.includes(t.experiment_ref))', aside)
        self.assertIn('const over = [...replacedIn(s), ...s.experiments.list.filter((e) => e.status === "abandoned").map((e) => e.id)];', aside)
        # the same as on the map and in the news, or the page says of one ticket both that it waits and that it does not
        over = re.findall(r'"(\w+)"', re.search(r"\nconst replacedIn = .*?\[(\[.+?\])\.includes", self.page)[1])
        self.assertEqual(sorted(over), sorted(map_schema._RETIRED))
        self.assertIn('if r["status"] in ("%s", "abandoned")}' % '", "'.join(over), (REPO / "tools" / "studio_view.py").read_text(encoding="utf-8"))
        work = self.section("work")
        self.assertIn("replaced: replacedIn(s),", work)  # the drawer says why, by the same rule
        self.assertIn('stuck = blocked.filter((t) => !d.put.includes(t.id))', work)
        self.assertIn('stage === "blocked" ? stuck.length : ', work)  # not on the pile either
        self.assertIn('plural(list.length, "ticket") + (put ? ", " + put + " of them put aside" : "")', work)
        for why in ('" with a request you replaced or closed", ', '" with an experiment you gave up", ', 'aside.push([", because you gave " + (alone.length === 1 ? "it" : "them") + " up", alone'):
            self.assertEqual(work.count(why), 1, why)
        self.assertIn('real = s.tickets.list.filter((t) => t.kind !== "sketch"), aside = putAside(s), tickets = real.filter((t) => !aside.includes(t)).length, ', self.made("fronts"))

    def test_the_drawer_of_the_work_says_only_what_is_so(self):
        """It was called "Being worked on now" while nobody worked, and tickets were said to come from requests alone."""
        work = self.section("work")
        self.assertIn('heading("work", "Work", "h3")', work)
        self.assertIn("The first ones come with the plan, once the concept is approved, and later ones when you approve a request.", work)

    def test_work_that_was_begun_and_left_is_said(self):
        """An agent stops when its session is closed, and its ticket stays where it was. The page only said that nobody is at work."""
        stages = re.search(r"\nconst BEGUN = (\[.+?\]);", self.page).group(1)
        self.assertEqual(json.loads(stages), [s for s in ticket.STAGES if s not in ("backlog", "ready", "done", "blocked")])
        begun = self.made("begun")
        self.assertIn("return s.stopped || underWay(slug) ? [] : ", begun)
        self.assertIn('!["playtest", "sketch"].includes(t.kind) && BEGUN.includes(t.stage)', begun)  # /build does not take one to play, so it stays with the person
        work = self.section("work")
        self.assertIn("begun: begun(selected)", work)
        # /build leaves out what an agent worked on in the last half hour, unless the ticket is named. So they are named, and first.
        self.assertIn('"go-on", d.slug, [...d.begun, ...d.unstarted])', work)
        self.assertRegex(self.page, r'\n  "go-on": \(slug, tickets\) => \["[^"]+", "[^"]+",\n    COMMANDS\.build\(slug, tickets\)\[2\]\],\n')
        self.assertIn('COMMANDS[left.length ? "go-on" : "build"](slug, tickets)', self.made("buildCard"))
        self.assertIn("tickets = s ? [...left, ...unstarted(slug)] : [];", self.made("buildStop"))

    def test_nobody_is_sent_to_build_while_the_work_goes_on(self):
        """While a ticket landed, which takes minutes of checks, no agent was at work. The page said so, and offered to start the
        same work a second time beside it."""
        self.assertIn('\nconst underWay = (slug) => atWork(slug) || goingOn(slug) !== "";\n', self.page)
        self.assertRegex(self.page, r'\nconst goingOn = \(slug\) => .*\.going_on \|\| "";\n')
        self.assertIn("quiet: busy, ", self.made("buildStop"))  # it is no move of the person's then
        self.assertIn('quiet ? whoIsOn(slug) + " at work on this game now. " + mayNot(slug, ', self.made("buildCard"))
        self.assertIn('busy ? t.stage === "backlog" && asked.includes(t.request_ref) : t.stage === "backlog" || t.stage === "ready")', self.made("unstarted"))
        work = self.section("work")
        self.assertIn("unstarted: underWay(selected) ? [] : unstarted(selected), ", work)
        # also when no ticket is open any more: else the drawer said "No agent is at work" beside "Claude Code at work"
        self.assertIn('goingOn: !s.stopped && !atWork(selected) ? goingOn(selected) : "", open: s.tickets.list.some(isOpen),', work)
        self.assertIn('" has not said yet that it is finished." + (d.open ? " Before a ticket goes into the game, everything is checked once more, and that takes some minutes." : "")), el("small", "num", "last step " + when(d.goingOn))', work)

    def test_one_is_not_spoken_of_as_several(self):
        for name, words in (("goOn", 'mayNot(slug, one ? "this ticket" : "these tickets")'), ("goOn", '(one ? "it." : "them.")'),
                            ("buildCard", 'mayNot(slug, one ? "this one" : "these")'), ("buildCard", '(one ? "This ticket waits" : "These tickets wait") + " until you say so."'),
                            ("became", '"Nothing here waits to be built any more"'),  # the card may show two, and one was left when somebody last looked
                            ("blockedStop", '"If you do not want " + (list.length === 1 ? "it" : "one of them") + " any more, '), ("standing", '", and something for you may be in there."'),
                            ("hint", 'hurt.names.length > 1 || hurt.names[0].endsWith("s") ? " are damaged" : " is damaged"')):  # "Its numbers" is one name
            self.assertIn(words, self.made(name))
        # a title holds commas, so something else stands between two of them
        for name, several in (("blockedStop", 'text: rows.map((r) => r[1]).join("; ")'), ("playStop", 'text: [...asks, ...titles].join("; ")'), ("buildStop", '[...asks, ...titles].join("; ")')):
            self.assertIn(several, self.made(name))

    def test_a_pick_is_not_called_code_with_a_review(self):
        """The ticket of a picked version has no builder and no review: QA puts its numbers into the game (.claude/agents/qa.md).
        The page promised tests, code, a review and a last look for it."""
        self.assertRegex(self.page, r'\nconst picksIn = .+ => .+ \? tickets\.filter\(.+ && t\.kind === "tuning"\)\) : \[\];\n')
        self.assertIn('\nconst howBuilt = (picks, all) => picks.length > 0 && picks.length === all.length ? "The numbers that you picked are put into the game, and then it is checked."\n  : "Each ticket gets its tests, its code, a review', self.page)
        # beside another ticket the promise holds for that one only
        self.assertIn('(picks.length ? " Not " + picks.join(" and ") + ": there the numbers that you picked are put in, and then it is checked." : "");\n', self.page)
        self.assertIn('\n  build: (slug, tickets) => ["Get it built", howBuilt(picksIn(slug, tickets || []), tickets || []) + " You are not asked in between.', self.page)
        self.assertIn("It needs no test from you, no builder and no copy", (PAGE.parents[2] / ".claude" / "agents" / "qa.md").read_text(encoding="utf-8"))

    def test_a_game_whose_tickets_are_all_put_aside_had_some(self):
        """The row said "No tickets yet", and its drawer "1 ticket, 1 of them put aside"."""
        self.assertIn(' : real.length ? "All put aside" : playable(g) && !g.picture ? "A sketch to play" : "No tickets yet", ', self.made("fronts"))

    def test_the_button_of_the_next_step_is_drawn_anew_when_it_may_be_pressed(self):
        """It is white while somebody is at work. They were done, the words of the card stayed the same, and so it stayed white."""
        self.assertIn('? "btn" : "btn go";', self.made("nextStep"))
        self.assertIn("step.acts.map((a) => [a.textContent, a.className])", self.section("next"))

    def test_an_experiment_can_be_begun_where_the_page_says_what_one_is(self):
        """The drawer said what an experiment is, and had no button and no command for the first one."""
        self.assertIn('d.stopped ? null : button("btn small", "new-try", (e) => commandPanel("new-try", e.currentTarget, d.slug), icon("i-plus", 12), "Try a few versions"))', self.section("experiments"))
        self.assertRegex(self.page, r'\n  "new-try": \(slug\) => \["Try a few versions", "[^"]+ Nothing runs before your yes\.",\n    \["/experiment", nameIt\(slug\)\]\],\n')
        asks = (PAGE.parents[2] / ".claude" / "skills" / "experiment" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("If there is no argument, ask what about the way the game plays they are unsure of", " ".join(asks.split()))  # as the panel says

    def test_a_stopped_game_asks_for_nothing(self):
        for name in ("unstarted", "plansIn", "playtests"):
            self.assertIn("return s.stopped ? [] : ", self.made(name))
        for name in ("begun", "blockedIn"):
            self.assertIn("return s.stopped || underWay(slug) ? [] : ", self.made(name))
        drawer = self.section("experiments")
        self.assertIn("stopped: s.stopped, ", drawer)
        self.assertIn("const go = !x || d.stopped ? null : ", drawer)  # its button led to a card that is not there any more
        self.assertIn('(x.status === "ran" && !x.problem && !x.changed && !d.stopped ? " yours" : "")', drawer)
        self.assertIn('x.status === "ran") return stopped ? "It has run, and no version was picked." : ', self.made("experimentWords"))
        self.assertNotRegex(self.page.split("\nfunction experimentWords(")[1], r"(?:experimentWords|oldExperiment)\((?:x|e)\)")  # each place says whether it is stopped
        requests, panel = self.section("requests"), self.made("requestPanel")
        self.assertIn('if (r.status === "draft") return stopped ? ["skip", "i-dots", "Not decided before the game was stopped"] : ', self.made("requestWords"))
        self.assertIn("stopped: s.stopped, ", requests)
        self.assertIn('requestWords(r, d.stopped), draft = r.status === "draft" && !d.stopped, yours = r.ready && draft;', requests)
        self.assertIn('draft = r.status === "draft" && !s.stopped, ', panel)
        self.assertEqual(re.findall(r'r\.status === "draft"', panel + requests), ['r.status === "draft"'] * 2)  # everything else asks for `draft`
        self.assertEqual(len(re.findall(r"requestWords\(", self.page)), 3)

    def test_it_claims_no_more_than_this_computer_knows(self):
        """Who is at work and what was checked stays on the computer where it was (studio_events.TRACE_TYPES). In a fresh copy of the
        studio the page said "Never checked", and that nobody was working, while a builder was at work elsewhere."""
        self.assertIn('v ? checks.verdict : "Not checked on this computer")', self.page)
        self.assertIn('" passed" : "Nothing checked on this computer"]', self.made("weigh"))
        for words in ("Never checked", "Nothing checked yet", "nobody is working", "Nobody is at work", "no agent is at work"):
            self.assertNotIn(words, self.page)
        self.assertIn("Nothing needs a yes or no, and no agent on this computer is at work. ", self.made("standing"))
        self.assertIn("No agent on this computer is at work on this game. ", self.made("buildCard"))

    def test_everybody_who_is_at_work_is_said(self):
        """Two builders can be at work at the same time. `agents` in the answer has one entry for each role, `working` has them all."""
        self.assertIn("\nconst agents = () => studio.working || ", self.page)
        self.assertIn("\nconst agentsOn = (slug) => agents().filter((a) => a.project === slug);\n", self.page)
        work = self.section("work")
        for line in ("  const crew = [...d.agents].sort((a, b) => here(b) - here(a) || a.quiet - b.quiet || ",  # one line for each, this game first
                     '  const [rows, moreRows] = upTo(6, crew, "crew", "work", (a) => {\n',  # so many are shown, and a button for the rest
                     'here(a) ? (a.ticket ? [on + a.ticket, ', ': "since " + (when(a.since) || "?")',
                     "\n    crewList, moreRows, "):  # the button stands right behind the list: upTo looks for the new line there
            self.assertIn(line, work)

    def test_an_agent_that_is_not_heard_of_is_not_called_at_work(self):
        """A window that was killed says nothing any more. Its agents stood there as at work for six hours, and nobody was told how
        to go on. An agent may also wait for the person's answer, so the page says both, and sends the person there first."""
        self.assertIn("\nconst working = () => agents().filter((a) => !a.quiet);\n", self.page)
        self.assertIn("\nconst atWork = (slug) => agentsOn(slug).some((a) => !a.quiet);\n", self.page)
        self.assertIn('a.quiet ? "nothing heard since " + ', self.section("work"))
        for name, words in (("waiting", "Perhaps it waits for your answer in Claude Code. If that window was closed, nobody goes on with "),
                            ("standing", "Perhaps it waits for your answer in Claude Code."), ("buildCard", "Look into Claude Code first: perhaps it waits for your answer.")):
            self.assertIn(words, self.made(name))
        # but a stopped game is told that one may be at work, also one that is quiet
        self.assertIn('decision === "kill" && (agentsOn(slug).length || goingOn(slug)) ? ', self.made("gateCard"))

    def test_an_agent_that_is_none_of_the_studios_has_no_role_beside_it(self):
        """One that Claude Code brings along works in a ticket's copy by the builder's rules, and stood there as "Builder"."""
        self.assertIn('\nconst roleOf = (a) => !a.agent_type || has(ROLES, a.agent_type) ? a.role : "";\n', self.page)
        self.assertIn('roleOf(a) ? nameOf(a.role) : "Another agent"', self.section("work"))
        self.assertIn("new Set(crew.map(roleOf))", self.made("callEach"))
        self.assertEqual(sorted(re.findall(r'"?([\w-]+)"?: "', re.search(r"\nconst ROLES = \{(.+)\};", self.page).group(1))), sorted(studio_events.ROLES))

    def test_a_check_in_a_tickets_copy_says_which(self):
        """The copy of a game in the studio holds the game further down; the copy of a game elsewhere is the game."""
        rule = re.compile(re.search(r"\nconst inCopy = \(f\) => \{ const at = /(.+)/\.exec\(f\.game_dir ", self.page).group(1))
        for folder, tid in (("/s/games/.worktrees/block-drop-T-0005/games/block-drop", "T-0005"), ("/g/.worktrees/rally-T-0012", "T-0012"),
                            ("C:\\my studio\\games\\.worktrees\\a-T-1-T-0007\\games\\a-T-1", "T-0007"),
                            ("/s/games/block-drop", None), ("/s/games/x-T-0005", None), ("/s/.worktrees/notes/a-T-0005", None)):
            found = rule.search(folder)
            self.assertEqual(found and found.group(1), tid, folder)

    def test_decisions_that_are_not_in_git_are_said(self):
        self.assertIn('return n ? [n + " of your decisions " + ', self.made("unsavedWords"))  # nothing when it is 0, or not known
        activity = self.section("activity")
        self.assertIn("unsaved: studio.studio.unsaved, out: studio.studio.taken_out,", activity)
        self.assertIn('d.unsaved ? el("p", "small", unsavedWords(d.unsaved, d.out, "activity")', activity)
        waiting = self.section("waiting")
        self.assertIn("unsaved = onPath().length || just || stays || byItself() ? 0 : studio.studio.unsaved, out = unsaved && studio.studio.taken_out, ", waiting)  # and at the end of the path, once nothing waits there any more
        self.assertIn('unsavedWords(d.unsaved, d.out, "path")', waiting)

    def test_what_git_took_out_of_the_log_is_put_back_before_it_is_committed(self):
        """The page sent the person to commit it, and git answered that there is nothing to commit."""
        words = self.made("unsavedWords")
        self.assertIn('out ? "Git took " + ', words)
        self.assertIn('out ? commandButton("link", from + "/back", "Put " + them(out) + " back", "back") : null', words)
        command, kind, summary = re.search(r"\n    \['Put my decisions back into the log: python (tools/\S+) emit --type (\w+) --summary \"([^\"]+)\"\. Then commit log/events\.jsonl and push\.', null\]\],\n",
                                           self.page).groups()
        self.assertTrue((PAGE.parents[2] / command).is_file())
        self.assertNotIn(kind, studio_events.TRACE_TYPES)  # only a line of the kept log brings back what is missing there
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"STUDIO_ROOT": d}):
            for name in ("STUDIO_EVENTS", "STUDIO_TRACE", "STUDIO_ROLE", "STUDIO_PROJECT"):
                os.environ.pop(name, None)
            log = Path(d) / "log" / "events.jsonl"
            studio_events.emit("gate.decided", "Human approved: slice gate", project="demo", actor="human", data={"gate": "slice", "decision": "approve"})
            log.write_text("", encoding="utf-8")  # as a checkout leaves it
            subprocess.run([sys.executable, str(PAGE.parents[2] / command), "emit", "--type", kind, "--summary", summary], check=True,
                           stdout=subprocess.DEVNULL, timeout=60)
            self.assertEqual([json.loads(line)["type"] for line in log.read_text(encoding="utf-8").splitlines()], ["gate.decided", kind])

    def test_a_hurt_line_among_the_checks_is_said_where_the_checks_are(self):
        """It made the whole page doubt what waits for the person, and nothing of that stands in the file."""
        health = self.section("health")
        self.assertIn("lost: studio.studio.trace_lost, file: studio.studio.trace }", health)
        self.assertIn('lost ? el("p", "soft small f", plural(lost, "line") + " of this computer\'s own log cannot be read (" + file + "), so a check may be missing here.', health)
        self.assertEqual(self.page.count("trace_lost"), 1)

    def test_a_word_out_of_a_file_finds_only_what_a_table_says(self):
        """Every object of JavaScript has a "constructor", too, and the panel of a request printed its insides."""
        self.assertIn("\nconst wordsFor = (table, word, other) => has(table, word) ? table[word] : other;", self.page)
        for use in ("wordsFor(COST, r.choice.cost, r.choice.cost)", "wordsFor(CHECKED, x.check, x.check)", "wordsFor(CHECK_CHIP, c.status, [", "wordsFor(ASKS, c.id, "):
            self.assertIn(use, self.page)
        ours = {"stage", "t.stage", "r.state", "part.state", "decision", "name", "w.kind", "kind", "part", "id", "role", "checks.verdict", "r.verdict"}  # words that the view or this page chose
        for line in self.page.split("<script>")[-1].splitlines():
            for table, word in re.findall(r"\b([A-Z][A-Z_]+)\[([\w.]+)\]", line):
                self.assertTrue(word in ours or "has(%s, %s)" % (table, word) in line, line.strip()[:200])

    def test_what_a_request_would_replace_is_not_said_once_it_did(self):
        self.assertIn('const replaces = (r, draft) => r.supersedes && r.status !== "rejected" && (draft || r.status !== "draft") ? el("p", draft ? "undecided" : "", ', self.page)
        self.assertRegex(self.made("requestPanel"), r"replaces\(r, draft\)")
        self.assertIn("replaces(r, true)", self.made("requestBody"))  # there the yes is given

    def test_it_says_where_a_command_goes(self):
        self.assertIn('"opened in the studio folder (" + studio.studio.folder + ")"', self.page)
        checks = self.page.split("\n  checks: (slug) => {\n")[1].split("\n  },\n")[0]
        self.assertIn('"This one goes in a second window of PowerShell, " + inFolder()', checks)  # the first one runs the server
        self.assertIn("const { folder, terminal = folder } = gameOf(slug) || {};", checks)  # a shell reads more signs than Claude Code does
        self.assertIn("(terminal ? '\"' + terminal + '\"' : ", checks)
        self.assertNotRegex(self.page, r"\b(?:a|second) terminal\b")  # README.md calls it PowerShell, and so does the page

    def test_the_checks_that_it_offers_start_the_game(self):
        """The panel promises that they say whether the game starts. Without --godot they pass for a game that cannot be built."""
        checks = self.page.split("\n  checks: (slug) => {\n")[1].split("\n  },\n")[0]
        self.assertIn('"They say whether the game still builds, starts and keeps its records in order. ', checks)
        self.assertRegex(checks, r'\["python tools/checks\.py " \+ \(terminal \? .+ : "<the game\'s folder>"\) \+ " --godot", ')
        self.assertIn('add_argument("--godot", ', (PAGE.parents[2] / "tools" / "checks.py").read_text(encoding="utf-8"))
        self.assertIn(' The command prints nothing until it has finished, and that can take some minutes."', checks)  # or it looks as if it hung

    def test_the_server_is_started_again_on_the_port_the_page_asks(self):
        """A page of another port would wait for ever for the server that the plain command starts."""
        port = re.search(r'location\.port === "(\d+)" \? \[" " \+ again \+ " in PowerShell, in the studio folder: "', self.page).group(1)
        self.assertIn('"--port", type=int, default=%s)' % port, (PAGE.parents[1] / "server.py").read_text(encoding="utf-8"))

    def test_the_sample_it_speaks_of_is_the_one_a_new_game_gets(self):
        self.assertIn("the small sample game that every new game starts from: two paddles and a ball.", self.page)
        self.assertTrue((PAGE.parents[2] / "templates" / "godot-game" / "Assets" / "Sim" / "Pong" / "PongGame.cs").is_file())

    def test_what_a_command_is_said_to_do_stands_in_its_file(self):
        texts = PAGE.parents[2] / ".claude"
        said = {name: re.search(r'\n  "?%s"?: \(\w*\) => (.+(?:\n    .+)?)\n' % name, self.page).group(1) for name in ("new-game", "tailor", "plan")}
        said["mend"] = re.search(r"\n  mend: \(slug, stage\) => (.+\n    .+)\n", self.page).group(1)
        self.assertIn("It asks what your game is called, and what it is.", said["new-game"])
        new = (texts / "skills" / "new-game" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Ask only when nothing they said can serve as a title.", new)
        self.assertIn('"In your own words, what is your game?"', new)
        self.assertIn("You get one list with a suggestion for every part. Say yes to it, or what to change. Nothing is recorded before you answer.", said["tailor"])
        skill = " ".join((texts / "skills" / "walk-the-map" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertIn("That they get one list and one question, that nothing is recorded before they answer", skill)
        # the plan is no command of its own: it is what /gate does after the yes, and the words to paste name its steps
        self.assertIn('"Stage 1 of " + slug + " is approved. Save that if it is not saved yet, then go on with the plan: steps 7 and 8 in .claude/skills/gate/SKILL.md."', said["plan"])
        gate = (texts / "skills" / "gate" / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(gate, r"(?m)^7\. Commit at once exactly what belongs to the decision")
        self.assertRegex(gate, r"(?m)^8\. .*After the concept gate the next step is the plan, .*: the `tech-lead` agent writes the spec and the first tickets, .*and the human reads them and says yes or what to change")
        # and so is what comes after a no. The person has just written what should be different: they are not asked to say it again
        self.assertIn('" was sent back. Save that if it is not saved yet, then go through what should be different: steps 7 and 8 in .claude/skills/gate/SKILL.md."', said["mend"])
        self.assertIn("Claude Code suggests what to do about each point. You choose where to begin, and nothing is built before your yes.", said["mend"])
        for promise in ("If reject, go with them through what should be different, point by point: their note, or without one what they tell you now. Say for each what you suggest: ",
                        "They choose where to begin, and nothing is built before their yes. "):
            self.assertIn(promise, gate)

    def test_a_part_may_be_further_than_the_map_says(self):
        """The map is worked out from the tickets and requests that can be read. "Not started" stood on the gate card for work that was
        done, and nothing beside it said that a file is damaged."""
        self.assertIn("\nconst halfKnown = (s) => [s.tickets, s.requests].some((x) => x.problems.some((p) => !STRAY.test(p)));\n", self.page)
        self.assertIn('halfKnown(s) ? damage("card/" + slug, slug, MAY_BE_FURTHER) : null, ', self.made("gateCard"))
        self.assertIn("s && halfKnown(s)], card: gateCard };", self.made("gateStop"))  # so an open card says that something changed
        drawer = self.section("map")
        self.assertIn("half: halfKnown(s), ", drawer)
        self.assertIn('d.half ? damage("map/" + d.slug, d.slug, MAY_BE_FURTHER) : null,', drawer)

    def test_a_draft_is_not_judged_without_the_facts_of_the_game(self):
        """While game.json was half written, the open card said "Still missing: the project facts cannot be read, ... JSON: Expecting"."""
        self.assertIn('if (!r || (r.status === "draft" && (r.ready || s.problems.length))) return away(w.id, (x) => [...x.requests.problems, ...x.problems]);', self.made("became"))

    def test_nothing_is_suggested_while_the_history_of_the_game_is_missing(self):
        """Without the log every stage is open again: the page suggested the gate of stage 1 for a game in stage 2."""
        step = self.made("nextStep")
        self.assertIn("\n  if (!s || s.problems.length || s.map.problems.length) return null;", step)
        self.assertLess(step.index("s.problems.length"), step.index("s.stage_now"))

    def test_the_next_step_comes_from_the_gate_before_it_comes_from_the_map(self):
        """After a yes to the first stage the page led past the plan, after a no it went on to the next stage, and a stage in
        which all was done had its gate in a pale line below a part of the next one."""
        step = self.made("nextStep")
        steps = ["if (s.stopped) return", "if (!stage) return", "if (halfKnown(s)) return null;",
                 'if (gate === "rejected" && (untold || !(part && part.stage === stage))) return',
                 'if (stage === "slice" && !s.requests.list.length && s.tickets.list.every((t) => t.kind === "sketch")) return',  # a first sketch is no plan
                 "if (!part || (mine.some(settled) && !mine.some((r) => LEFT_TO_DO.includes(r.state)))) return", 'NEXT_BUTTON[part.state] || ["Start that", "start"]']
        self.assertEqual([step.count(line) for line in steps], [1] * 7)
        self.assertEqual(sorted(steps, key=step.index), steps)
        self.assertIn('"Stage " + n + " was sent back", note ? ', step)
        # what the person has just written goes before a part of the map, until something has come of it. A log that has moved on does not hold the no any more
        self.assertIn("since = s.recent.filter((e) => e.ts > ts)", step)
        self.assertIn("const untold = since.length < s.recent.length && !since.some((e) => /^(request|experiment|ticket)\\.created$/.test(e.type) && !ofYes(s, e));", step)
        self.assertIn('commandButton(go, "next/mend", note ? "Go through the note" : "Say what should be different", "mend", slug, stage), '
                      'commandButton("btn", "next/again", "Ask for the decision again", "gate", slug, stage)', step)
        # An agent that has touched no file of a game yet may be at this one: that is how the brief for a gate and the plan begin
        self.assertIn("\nconst mayBeOn = (slug) => underWay(slug) || working().some((a) => !gameOf(a.project));\n", self.page)
        self.assertIn("busy = mayBeOn(slug), ", step)
        self.assertNotIn("underWay(slug) ?", step)
        self.assertIn('part.stage === stage))) return busy ? null : say("The decision about stage " + n, ', step)  # nor while somebody changes what was sent back, or writes the new brief
        self.assertIn('"The plan of your game", "Its rules in writing, and the first tickets. You read them before anything is built."', step)
        self.assertIn('commandButton(go, "next/plan", "Ask for the plan", "plan", slug)', step)
        self.assertIn('t.kind === "sketch")) return busy ? null : say(', step)  # not a second time while it is being written
        self.assertIn('nextStep() ? "Take a break, or go on below." : "Take a break."', self.made("ending"))
        self.assertIn('return waits("gate", slug, stage) || busy ? null : say("Stage " + n + " has all it needs", ', step)  # it stands on the path then, or its brief is being written
        self.assertIn('(n < studio.stages.length ? "goes on to the next stage." : "is finished.")', step)
        # what to do after a no is said in one place, for the answer to the click and for every day after it
        self.assertEqual(self.page.count("Go through what should be different with Claude Code, and ask for this decision again after that."), 1)
        self.assertIn('decision === "reject" ? "\\nNothing changes by itself. " + SENT_BACK', self.made("gateCard"))
        self.assertEqual(step.count("SENT_BACK"), 2)  # with a note and without one
        # the line for the gate stands beside a part of the map, and beside nothing that is about a gate itself. The map marks that part, and no other
        self.assertIn("{ on: part.id });", step)
        self.assertEqual(step.count("on: "), 1)
        self.assertIn("gate = step && step.on && !untouched(s) && !mayBeOn(g.slug) && s.gates.stages[s.stage_now];", self.section("next"))  # nor while somebody may be writing its brief
        self.assertIn("next: (nextStep() || {}).on || null", self.section("map"))
        for place in (self.section("map"), self.made("nextStep")):  # what the game has already is said where a part is decided
            self.assertRegex(place, r'saysHas\((\w+)\) \? el\("(div|p)", "(more)?", "In the game already: ", \1\.has\) : null')
        self.assertIn('const saysHas = (r) => r.has && ["decide later", "not started"].includes(r.state) && !r.open.length;', self.page)  # not beside what is done or in work
        # and above the plan nobody reads "Your first step": a game with a gate that was decided is not untouched
        self.assertRegex(self.page, r"\nconst untouched = .+ && Object\.values\(s\.gates\.stages\)\.every\(\(g\) => !g\.ts\);\n")

    def test_who_is_asked_whether_a_part_is_done_is_offered_to_play_first(self):
        """The first plan was built, and the page asked at once whether "Controls that feel right" was done. It did not say that there
        was a game to play now, and the only button for that stood elsewhere on the page."""
        self.assertIn('commandButton(go, "next/start", label, name, slug, part.title), name === "finished" ? commandButton("btn", "next/play", "Play the game", "play", slug) : ', self.made("nextStep"))
        self.assertRegex(self.page, r'\n  finished: \(slug, title\) => \["[^"]+" \+ title, "The work on this part is finished\. Play the game first\. Then say whether ')

    def test_a_stage_has_all_it_needs_only_when_all_of_its_parts_are_settled(self):
        """After the first of the five questions of stage 1 the page said "Stage 1 has all it needs" and sent the person to the
        gate. The other four were still to be decided, and nobody had asked them. The page before it led on to the second one."""
        left = json.loads(re.search(r"\nconst LEFT_TO_DO = (\[.+?\]);", self.page).group(1))
        self.assertEqual(left, list(map_schema.OPEN_STATES))  # the parts from which the map takes the next one
        catalog, problems = map_schema.read_map()
        self.assertEqual(problems, [])

        def has_all(stage, **marks):
            """The rule of the page, for a game with these marks: yes, no, or done."""
            parts = {part: {"needed": "yes" if mark == "done" else mark, "reason": "", "done": {"stage": stage} if mark == "done" else None} for part, mark in marks.items()}
            mine = [row["state"] for row in map_schema.rows(catalog, {"parts": parts}, {}, {}) if row["stage"] == stage]
            return map_schema.DONE in mine and not any(state in left for state in mine)
        for stage in map_schema.STAGES:
            parts = [part["id"] for part in catalog["parts"] if part["stage"] == stage]
            self.assertEqual([has_all(stage, **dict.fromkeys(parts[:n], "done")) for n in range(len(parts) + 1)], [False] * len(parts) + [True])
            self.assertTrue(has_all(stage, **dict(dict.fromkeys(parts, "no"), **{parts[0]: "done"})))  # what a game does not need holds nothing up
        # and until then the gate can be asked for below the part that is suggested
        self.assertIn('later: gate && gate.state !== "waiting" && s.stage_now', self.section("next"))

    def test_only_what_the_log_has_under_the_persons_name_is_called_theirs(self):
        self.assertIn('return by === "human" ? ["You " + words] : ["The log says ", own(nameOf(by)), " " + words + ", not you"];', self.page)
        before, after = self.page.split("// ==== deciding: ")[0], self.page.split("// ==== your next step ====")[1]
        # between the two stand the answers to the person's own click
        self.assertEqual(re.findall(r'(?<!by === "human" \? )(?<!stoppedBy\(\) === "human" \? )"[Yy]ou (?:said|sent|stopped|kept|picked)\b[^"]*"', before + after), [])
        self.assertIn('\nconst headOf = (b) => asText(b.by === undefined ? b.head : whose(b.by, b.did, ""));\n', self.page)  # a card that was open meanwhile
        self.assertIn('(by === "human" ? "Your note: " : "The note: ")', self.made("nextStep"))

    def test_a_gate_that_belongs_to_no_game_says_so(self):
        rule = (PAGE.parents[2] / "tools" / "studio_events.py").read_text(encoding="utf-8")
        self.assertIn("const SLUG = /%s$/;" % re.search(r'^SLUG_RE = re\.compile\(r"(.+)\\Z"\)', rule, re.M).group(1), self.page)
        card = self.made("gateCard")
        self.assertIn('listed(slug) ? null : el("p", "said bad", "The studio has no game with the short name ', card)
        self.assertIn('SLUG.test(slug) ? el("div", "note", named, label, note) : null', card)
        self.assertIn("foot(SLUG.test(slug) ? row : null, ", card)  # no button that is always refused

    def test_a_brief_is_read_without_the_signs_it_is_written_with(self):
        """The producer writes it in Markdown. To a person who cannot program, rows of "|" and "---" and stars round the words say nothing."""
        self.assertIn('el("div", "paper f", briefLines(brief).map((line) => ', self.made("gateCard"))  # and it is still text
        made = self.made("briefLines")
        fence, dashes = (re.compile(re.search(rule, made).group(1)) for rule in (r"if \(/(.+)/\.test\(raw\)\) return \[\];", r"cell && !/(.+)/\.test\(cell\)\);"))
        pairs = re.findall(r'\.replace\(/(.+?)/g, "\$1"\)', made)  # bold, code and links

        def plain(line):
            for pair in pairs:
                line = re.sub(pair, r"\1", line)
            return line
        for written, read in (("**In short:** run `checks.py`, **then** decide.", "In short: run checks.py, then decide."), ("**`a.md` in bold**", "a.md in bold"),
                              ("- [concept.md](../concept.md), [design.md](../design.md) (under Mechanics)", "- concept.md, design.md (under Mechanics)"),
                              *((as_it_is, as_it_is) for as_it_is in ("Press ` to open it.", "2 ** 3 is 8, 3 ** 3 is 27", "[ ] open, [x] done", "<b>no markup</b>")),
                              ("`Assets/**/*.cs` and `Sim/**/*.cs`", "Assets/**/*.cs and Sim/**/*.cs")):
            self.assertEqual(plain(written), read)
        for line, drawn in (("```", True), ("  ```json", True), ("```x``` is said", False), ("Press ` twice", False)):
            self.assertEqual(bool(fence.search(line)), drawn, line)
        for cell, drawn in (("---", True), (":--:", True), ("-", True), ("-5", False), ("a - b", False)):
            self.assertEqual(bool(dashes.search(cell)), drawn, cell)
        self.assertIn('if (!line.trimStart().startsWith("|")) return [line];', made)  # a "|" inside a sentence makes no table of it
        cells = re.search(r'line\.split\(/(.+?)/\)\.map\(\(cell\) => cell\.replaceAll\("\\\\\|", "\|"\)\.trim\(\)\)', made).group(1)
        self.assertEqual(re.split(cells, r"| a \| b | c |"), ["", r" a \| b ", " c ", ""])  # "\|" is that sign itself, inside a cell
        self.assertIn('return first ? ["- " + first + (others.length ? ": " + others.join(", ") : "")] : [];', made)
        for wild in (" " * 20000, "*" * 20000, "`" * 20000, "**a" * 7000, "[" * 20000, "[a](" * 5000, "](" * 10000, "-" * 20000 + "x"):  # one that goes back again and again would stand still here
            plain(wild), fence.search(wild), dashes.search(wild)

    def made(self, name):
        """The lines of one function of the page."""
        return self.page.split("\nfunction %s(" % name)[1].split("\n}\n")[0]

    def section(self, name):
        """The lines that pick and draw one section of the page."""
        return self.page.split('\nsection("%s"' % name)[1].split("\n});\n")[0]

    def block(self, when):
        """The rules of the style for one kind of window."""
        return self.page.split("\n@media %s {" % when)[1].split("\n}\n")[0]

    def test_the_page_goes_on_when_the_answer_does_not_come_or_cannot_be_shown(self):
        # Again only the lines: stop the server of a pretend studio and look at the page.
        poll = self.page.split("\nasync function poll(")[1].split("\n}\n")[0]
        shown = poll.split("  try {\n")[2].split("  } catch (e) {")[0]
        for line in ("if (studio) { choose(); render(); }", "showConnection(trouble, again);", "if (live) readOut();"):
            self.assertIn(line, shown)  # what throws there does not end the asking
        last = poll.split("  } finally {")[1]  # nor what throws where that is said
        steps = ["asking = false;", "setTimeout(poll, 3000);", "syncWrites();"]
        self.assertEqual(sorted(steps, key=last.index), steps)
        self.assertIn('el("div", "panel-body", ...body)), byId("live"));', self.made("openPanel"))  # the spoken line is not thrown away with what an open panel showed
        self.assertIn("\n    if (!answer.ok) throw new Error(trouble);\n", poll)
        self.assertIn('    if (live && !trouble) { trouble = "The page could not show the server\'s answer: " + e.message + ". Load the page again."; again = ""; }', poll)  # an older server or page explains it better
        words = self.made("showConnection")
        self.assertIn('" This page is as of " + when(asOf) + "."', words)  # with the day, once that is another one
        steps = ["place = reading(PAGE)", "=== words.textContent) return;", "box.replaceChildren(", "keep(PAGE, place);"]
        self.assertEqual(sorted(steps, key=words.index), steps)  # a command stays selected, and the page where it was

    def test_it_says_when_the_studio_was_updated(self):
        """After an update with git the server goes on with what it read at its start, and an open page stays the one from before. The page
        said "Live", and nothing on it said why it lacked its news, or why a long note was refused."""
        poll = self.page.split("\nasync function poll(")[1].split("\n}\n")[0]
        self.assertIn("\n    loaded = loaded || body.page || \"\";\n", poll)  # of the first answer, also when an older server gives it
        self.assertIn("older = answer.status === 404 || (answer.ok && !body.current);", poll)  # a server from before this page says nothing of it
        self.assertIn('[trouble, again] = older ? ["The studio was updated, and this page still comes from the old one.", location.port === "8788" ? OPEN_NEW : "Stop its server, and start it again"]\n', poll)
        self.assertIn('"python dashboard/server.py" + (again === OPEN_NEW ? " --open" : "")', self.page)  # without it the port is taken
        self.assertIn(': loaded !== body.page ? ["The studio was updated, but this is still the old page. Load it again.", ""] : ["", ""];\n', poll)
        words = self.made("showConnection")
        self.assertIn("well = live && !trouble, ", words)  # what is on the page can still be decided: only the words and the sky say it
        self.assertIn('box.classList.toggle("lost", !well);', words)
        self.assertIn("asOf && !live ? ", words)
        self.assertIn('byId("live").textContent = well ? "Connected again." : live ? trouble : "Not connected.";', words)
        for key in ('"current": ', '"page": '):
            self.assertIn(key, (PAGE.parents[1] / "server.py").read_text(encoding="utf-8"))

    def test_a_slow_answer_is_no_lost_connection(self):
        """While Godot drew and three helpers built, an answer took 21 seconds. The page gave up after 15, said "Not connected. Start its server again in
        PowerShell", shut all its buttons, and called whoever had asked to be called. A server that is gone says so at once."""
        poll = self.page.split("\nasync function poll(")[1].split("\n}\n")[0]
        self.assertIn("slow = setTimeout(() => { if (live) showConnection(BUSY, \"\"); }, 15000);", poll)  # it stays live: what is on the page can be decided
        self.assertGreaterEqual(int(re.search(r"late = setTimeout\(\(\) => stop\.abort\(\), (\d+)\)", poll)[1]), 60000)
        self.assertLess(poll.index("live = false; }\n  clearTimeout(late);\n  clearTimeout(slow);\n"), poll.index("showConnection(trouble, again);"))  # also when it failed

    def test_a_line_that_is_in_use_stays_where_it_is(self):
        place = self.made("reading")
        for rule in ('n.querySelector("[data-key]:hover")', "inUse && lines.find((n) => n.contains(document.activeElement))"):
            self.assertIn(rule, place)

    def test_small_things_of_the_long_texts_and_the_copy_button(self):
        self.assertNotIn('"\\n"', self.made("longText"))  # line breaks are not shown there, so "Show all" would show nothing more
        self.assertIn("text.scrollHeight <= text.clientHeight + 1", self.made("fitMore"))  # nor beside a text that is not cut at this width
        self.assertEqual(self.page.count("fitMore("), 5)  # what it does, and when: drawn, a tab opened, the window made wider, a stage opened
        copy = self.made("command")
        self.assertLess(copy.index("clearTimeout(back);"), copy.index("back = setTimeout("))  # a second press counts anew

    def test_it_tells_only_kinds_of_events_the_studio_writes(self):
        told = re.findall(r'^  "([a-z]+\.[a-z]+)": \(e', self.page, re.M)
        repo = PAGE.parents[2]
        code = "".join(p.read_text(encoding="utf-8") for d in ("tools", "dashboard") for p in (repo / d).glob("*.py")
                       if not p.name.startswith("demo_"))
        words = "".join(p.read_text(encoding="utf-8") for p in (repo / ".claude" / "skills").glob("*/SKILL.md"))
        # a kind that a tool only reads, or that a demo makes up, does not count
        written = re.findall(r'(?:emit|_log)\(\s*(?:project_dir, )?"([a-z.]+)"', code) + re.findall(r"emit --type ([a-z.]+)", words)
        self.assertEqual((len(told), set(told) - set(written)), (15, set()))

    def test_a_ticket_that_the_person_gave_up_is_told_as_that(self):
        """The activity said "Studio: T-0001 moved to Blocked", as if something were in the way of it."""
        self.assertIn('\nconst gaveUp = (e) => e.type === "ticket.moved" && e.summary.endsWith(" (given up)");', self.page)
        tool = (PAGE.parents[2] / "tools" / "ticket.py").read_text(encoding="utf-8")
        self.assertRegex(tool, r'said = "%s: %s -> %s%s" % \(tid, old, stage, " \(given up\)" if give_up else ')
        self.assertIn("(NOT_YOURS.test(e.type) && !gaveUp(e)) || ", self.page.split("\nconst who = ")[1].split("\n")[0])
        self.assertIn('e.ticket + (gaveUp(e) ? " was given up" : " moved to " + LANES[f.to]) + because(f.title)', self.page)

    def test_a_bug_is_told_without_the_name_of_its_folder(self):
        rule = re.search(r'\nconst bugWords = \(e\) => e\.summary\.replace\(/(.+?)/, ""\);\n', self.page).group(1)
        self.assertEqual(re.sub(rule, "", "20261225T112334Z: The ball sticks to the paddle."), "The ball sticks to the paddle.")
        self.assertIn("told.map(bugWords) : [];", self.made("openBugs"))
        self.assertIn('"bug.reported": (e) => "Bug: " + bugWords(e),', self.page)
        self.assertIn('--type bug.reported --actor human --project <slug> --summary "<bundle-id>: <note>"', (PAGE.parents[2] / ".claude" / "skills" / "bug" / "SKILL.md").read_text(encoding="utf-8"))

    def test_the_news_tell_only_what_still_is_so(self):
        """The last lines of the log hold more: that a ticket was blocked, which is done by now, and that a test failed in a ticket's own
        copy, where it has to fail at first."""
        news, kinds = self.section("news"), self.page.split("\nconst NEWS = {\n")[1].split("\n};")[0]
        self.assertEqual(re.findall(r'^  "([a-z.]+)": ', kinds, re.M), ["sketch.there", "ticket.done", "ticket.blocked", "bug", "experiment.ran", "experiment.applied",
                                                                          "question.closed", "wish.taken"])  # no check among them
        self.assertIn('for (const n of studio.news) if (has(NEWS, n.kind) && n.ts > since && (n.kind !== "ticket.done" || isPiece(n))) { const key = n.project + "/" + n.kind; ', news)  # two games never share a line
        self.assertIn("s.checks.controls.filter((c) => c.ts > since && !outOfDate(s, c));\n    if (last.length) line(slug, last, checkNews(last));\n", news)  # what Health has, and nothing that a damaged file overtook
        self.assertEqual(re.findall(r"studio\.recent\b[^;]*;", news), [  # the last lines are only counted
            "studio.recent.at(-1);", 'studio.recent.filter((e) => e.ts > since && who(e) !== "You" && !told.has(e.ts)).length : 0;'])

    def test_an_older_server_is_not_told_as_no_news(self):
        self.assertIn("\n  if (!studio.games.length || !studio.news) return null;", self.section("news"))  # else: "Nothing that you need to know."

    def test_what_is_damaged_is_not_told_as_no_news(self):
        """The server reads the news out of the games' files. From a game that cannot be read there are none, whatever happened in it."""
        news = self.section("news")
        self.assertIn("hurt: allDamaged().length > 0, ", news)
        self.assertIn(': d.hurt ? "Something is damaged, so there may be news that this page cannot show." : "Nothing that you need to know."),', news)
        self.assertEqual(self.page.count('"Nothing that you need to know."'), 1)

    def test_a_server_that_does_not_answer_is_not_told_as_no_news(self):
        """It was gone for a day. Under "Not connected" stood "While you were away: nothing that you need to know"."""
        news = self.section("news")
        self.assertIn("gone: !live && !list.length, ", news)
        self.assertIn(': el("p", "small", d.gone ? "Not connected, so there may be news that this page cannot show."\n', news)
        self.assertIn("\n  } catch (e) { live = false; }\n  clearTimeout(late);\n  clearTimeout(slow);\n  try {\n    if (studio) { choose(); render(); }", self.page)  # so this is drawn without an answer too

    def test_the_news_say_what_happened_where_and_when(self):
        news, kinds, checks = self.section("news"), self.page.split("\nconst NEWS = {\n")[1].split("\n};")[0], self.made("checkNews")
        for words in ('plural(n, "piece") + " went into the game"', 'plural(n, "piece") + " got stuck"', 'plural(n, "bug") + " found"', '(n === 1 ? "An experiment has" : n + " experiments have") + " run"', '"New numbers in the game"'):
            self.assertIn(words, kinds)
        for words in ('bad = last.filter((c) => c.status === "fail"), not = last.filter((c) => c.status !== "pass"), ', 'return bad.length ? ["bad", ', ' : not.length ? ["", ', 'bad.length + " of " + all + " failed", names(bad)', '(last.length - not.length) + " of " + all + " passed", "Not checked: " + names(not)', 'all + " passed", ""'):
            self.assertIn(words, checks)
        self.assertIn('[...x.told, (gameOf(x.slug) || { title: x.slug === "studio" ? "The studio" : x.slug }).title, when(x.ts)]', news)
        self.assertIn("kinds.set(key, [...(kinds.get(key) || []), n]);", news)
        self.assertIn("ts: some.map((x) => x.ts).sort().pop() });", news)  # a line has the time of the newest thing in it
        self.assertIn('d.first ? "Since yesterday" : "While you were away"', news)  # on a first visit nobody was away
        self.assertIn('localStorage.setItem(LOOKED, since + " " + lastLook + " " + came + (firstLook ? " first" : ""));', self.made("hand"))  # and it is still the first one when the page is loaded again
        self.assertIn('return [dateOf(begun) ? begun : "", dateOf(last) ? last : "", [at, first].includes("first"), dateOf(at) ? at : last || ""];', self.page)
        self.assertIn("\nlet [since, lastLook, firstLook, came] = kept();\n", self.page)
        # hours in one window of the page were an absence for the second one, and its news then began with these hours in both
        # And four hours in the other window, after which nobody was there at all, are a part of the last visit: the news begin after them
        steps = ["const [begun, last, first, at] = kept(), latest = last > lastLook ? last : lastLook;", "since = latest || new Date(now - 864e5).toISOString();", "if (begun && now - Date.parse(last) < AWAY) [since, firstLook, came] = [begun, first, at];", "if (told) putAway();"]
        self.assertEqual(sorted(steps, key=self.made("hand").index), steps)

    def test_the_news_begin_with_what_went_wrong(self):
        """Only five have their place. A check that failed must not be the one that is left out, and the rest is counted."""
        news = self.section("news")
        order = 'list.sort((a, b) => rank(b) - rank(a) || (a.ts < b.ts ? 1 : -1));'
        self.assertIn('const rank = (x) => x.some[0].kind === "sketch.there" ? 3 : x.told[0] === "bad" ? 2 : ["ticket.done", "experiment.applied"].includes(x.some[0].kind) ? 1 : 0;', news)
        self.assertIn(order, news)
        self.assertLess(news.index(order), news.index("list.slice(0, MOST_NEWS)"))
        self.assertIn("\nconst MOST_NEWS = 5;\n", self.page)
        self.assertIn("more: list.length - MOST_NEWS, ", news)
        self.assertIn('d.more > 0 ? el("p", "small", "And " + plural(d.more, "more thing") + ".") : null', news)
        for kind in ("ticket.blocked", "bug"):
            self.assertRegex(self.page, r'\n  "%s": \(n\) => \["bad", ' % re.escape(kind))
        self.assertIn('return bad.length ? ["bad", ', self.made("checkNews"))

    def test_the_names_of_things_in_the_news_do_not_run_together(self):
        """A title holds commas of its own, and so does "Same moves, same game"."""
        self.assertIn('some.map((n) => n.text || n.id).join("; ").replace(/([.?!]); /g, "$1 ")', self.section("news"))  # and no "?;"
        self.assertIn('some.map(asks).join("; ")', self.made("checkNews"))
        self.assertNotIn('join(", ")', self.section("news") + self.made("checkNews"))

    def test_the_small_steps_are_counted_only_when_all_of_them_are_known(self):
        """The server hands over the last 50 lines of the log. In three days there were more, and nobody here knows how many."""
        self.assertIn("steps = oldest && oldest.ts <= since ? studio.recent.filter(", self.section("news"))
        self.assertIn('d.steps ? "And " + plural(d.steps, "small step") : "See all that happened"', self.section("news"))

    def test_a_long_title_of_a_ticket_can_be_read_to_its_end(self):
        work = self.page.split('\nsection("work"')[1].split("\n});\n")[0]
        self.assertIn('longText("p", "", t.title || "(no title)", ', work)  # it brings "Show all" along
        self.assertNotIn("clamp", work)

    def test_every_status_of_an_experiment_has_words(self):
        words = self.page.split("\nfunction experimentWords(")[1].split('\nsection("experiments"')[0]
        for status in experiment_schema.STATUSES:
            self.assertIn('x.status === "%s"' % status, words)
        self.assertNotRegex(words, r": x\.status\b")  # an older one that is still open has them too
        self.assertIn('x.applied ? x.lost ? "." : ", and it is in the game."', words)  # not while the file it went into is gone

    def test_a_version_is_told_in_the_words_of_its_plan(self):
        """Each has one plain sentence in the record. "Log speed 110 instead of 150" alone does not tell anybody what to look for."""
        card = self.made("experimentCard")
        self.assertIn('tries = wordsFor(x.tests || {}, v, ""), first = tries || numbers;', card)  # an older server hands none over: then the numbers stand there
        self.assertIn('el("b", "", "Version " + v), first ? el("span", "f", first) : null), tries && numbers ? el("p", "soft small f", capital(numbers) + ".") : null]', card)

    def test_it_says_what_the_numbers_of_an_experiment_are(self):
        """They count the whole time that the script played, with many rounds in it. Read as those of one round, they make a better version look worse.
        But a plan can ask for the rows in a round too, a "ratio" of two counters. So the page must not say either that none of them is for one round."""
        card = self.made("experimentCard")
        self.assertIn('tick(true, "A small script played each version by itself, always for the same time. The numbers are averages for that whole time, and many rounds can fit into it.")', card)
        self.assertIn("ratio", experiment_schema.KINDS)
        self.assertIn('el("div", "wide", x.table ? part("The numbers", ', card)  # in half of the card its last column was out of sight

    def test_an_approval_is_told_without_the_tools_id_for_the_choice(self):
        tool = (PAGE.parents[2] / "tools" / "request.py").read_text(encoding="utf-8")
        self.assertIn('("request.approved", "%s %s: %s" % (rid, how, choice["technique"]),', tool)
        self.assertIn('how = "approved, with their yes in %s" % words if clicked else "begun at once, out of their own words" if words else "approved"\n', tool)
        told = re.search(r'"request\.approved": \(e\) => e\.summary\.replace\(/(.+)/, "\$1"\)\.replace\("their own", "your own"\)', self.page)
        self.assertIsNotNone(told, "the line would show the id the catalog has for the choice")
        for how in ("approved", "begun at once, out of their own words"):
            self.assertEqual(re.sub(told.group(1), r"\1", "R-0005 %s: realtime-lights" % how), "R-0005 " + how)
        self.assertEqual(re.sub(told.group(1), r"\1", "R-0005 approved, with their yes in Q-1a2b3c: realtime-lights"), "R-0005 approved")

    def test_what_became_of_a_replaced_request_is_said_in_plain_words(self):
        """One of these lines stood there in the tool's own words: "R-0001: T-0006 was already done"."""
        known = [re.compile(one) for one in re.findall(r"^  \[/(.+)/, \"", self.page.split("\nconst AFTER_YES = [\n")[1].split("\n];")[0], re.M)]
        tool = (PAGE.parents[2] / "tools" / "request.py").read_text(encoding="utf-8")
        for form, line in (('"%s: superseded by %s" %', "R-0001: superseded by R-0002"), ('"%s: blocked %s" %', "R-0001: blocked T-0007, T-0008"),
                           ('"%s: %s was already %s" %', "R-0001: T-0006 was already done"), ('"%s: %s not blocked: %s" %', "R-0001: T-0006 not blocked: ticket.py refused the move"),
                           ('"%s: what was said with it is the wish %s: %s" %', "R-0001: what was said with it is the wish W-0a1b2c: a smaller parrot")):
            self.assertIn(form, tool)
            self.assertTrue(any(one.search(line) for one in known), line)

    def test_the_answer_is_seen_where_not_all_of_its_card_has_room(self):
        """After a yes to a request in a window of 680 by 450, or with letters twice as large, the words that it was approved stood above the window."""
        shows = self.made("showWritten")
        steps = ['show("nearest");', 'if (spot.getBoundingClientRect().top < 0) show("start");']
        self.assertEqual(sorted(steps, key=shows.index), steps)

    def test_a_request_panel_leaves_out_what_is_empty(self):
        """A rejected request may be half empty, and nothing more will be written in it."""
        parts = self.made("requestParts")  # the card on the path and the panel are made of the same parts
        for text in (parts, self.made("requestPanel")):
            self.assertNotIn(" yet", text)
        self.assertIn('r.done_when.length ? part("It is done when", ', parts)

    def test_a_long_word_in_the_title_of_a_card_goes_on_in_the_next_line(self):
        self.assertIn('h.className = "title f";', self.made("band"))
        self.assertRegex(PAGE.read_text(encoding="utf-8"), r"\n\.f \{ overflow-wrap: anywhere;")

    def test_a_request_ticks_only_what_a_tool_has_compared(self):
        """A choice that is not out of the catalog is held to nothing (request_schema.catalog_problems). So nobody can say that it fits."""
        card = self.made("requestBody")
        self.assertIn('compared = r.topic !== "%s";' % request_schema.UNCATALOGUED, card)
        self.assertEqual(request_schema.catalog_problems({"topic": request_schema.UNCATALOGUED, "choice": "what no game can use"}), [])
        self.assertIn('compared ? tick(true, "The choice fits how this game is set up") : null]', card)
        self.assertIn('[compared ? null : tick(null, "Whether the choice fits how this game is set up", el("small", "", "The studio has no list of choices for this yet, so no tool has compared it.")), ', card)
        self.assertEqual(self.page.count("The choice fits how this game is set up"), 1)

    def test_the_command_to_start_the_server_stands_whole_and_last(self):
        lost = self.page.split("\nfunction showConnection(")[1].split("\n}\n")[0]
        # words after it would be typed along with it, and then the server does not start
        self.assertLess(lost.index("This page is as of "), lost.index("python dashboard/server.py"))
        self.assertRegex(self.page, r"\n\.conn code \{[^}]*display: inline-block;")  # not broken in two at the end of a line

    def test_you_stands_only_beside_the_persons_own_word(self):
        """The log calls a session without a role "human", and most agents work in the person's own session."""
        rule = re.compile(re.search(r"^const NOT_YOURS = /(.+)/;$", self.page, re.M).group(1))
        for kind in ("ticket.created", "ticket.moved", "control.blocked", "experiment.ran", "experiment.applied",
                     "experiment.ticket_failed", "request.tickets_failed", "request.tickets_repaired", "request.facts_refreshed"):
            self.assertRegex(kind, rule)
        for kind in ("project.created", "gate.decided", "map.marked", "map.done", "map.reopened", "request.created",
                     "request.approved", "request.rejected", "experiment.created", "experiment.approved",
                     "experiment.decided", "experiment.abandoned", "bug.reported", "note"):
            self.assertNotRegex(kind, rule)

    def test_what_cannot_be_read_is_not_called_nothing(self):
        # As above, held as lines: what cannot be read may be the very thing that waits, and a list of games that
        # cannot be read for a moment does not take the person to another game.
        for line in ('if (unsure.length) return { head: "Something may be waiting for you", ',
                     "if (slugs.length && !slugs.includes(first)) first = ",
                     "const unknown = () => listBroken() || unsureOf().length > 0;",
                     "if (just || foundAsked() || away() || unknown() || !studio.games.length) return null;"):  # and the path does not end with "You are done"
            self.assertIn(line, self.page)

    def test_a_damaged_ticket_may_be_one_that_waits(self):
        """Blocked tickets and those to play stand on the path. When the file of one is damaged, its line is gone, and the page said
        that all that waits is still shown. It knows that only of what is decided here."""
        for name in ("standing", "mendStop", "mendCard"):
            self.assertIn("Everything that needs your yes or no is still shown.", self.made(name))
        self.assertIn("Something else may be missing until this is mended.", self.made("mendCard"))
        for name in ("mendStop", "mendCard"):
            self.assertIn('"Something that waits for you may be in there', self.made(name))  # in one file, or in several
        self.assertNotIn("All that waits", self.page)

    def test_it_has_the_words_and_rules_of_the_tools(self):
        """These few stand on the page a second time. A state it does not know would leave the whole map undrawn."""
        def keys(name):
            return re.findall(r'"?(\w[\w ]*)"?: ["\[]', re.search(r"const %s = \{(.*?)\};" % name, self.page, re.S).group(1))
        self.assertEqual(sorted(keys("STATE_CHIP")), sorted(map_schema.STATES))
        self.assertEqual(keys("LANES"), list(ticket.STAGES))
        self.assertIn('const settled = (r) => r.state === "%s";' % map_schema.DONE, self.page)
        self.assertIn("const NAMES_OPEN_WORK = %s;" % json.dumps(list(game_map._NAMES_OPEN_WORK)), self.page)

    def test_every_section_has_its_place_and_is_drawn(self):
        drawn = re.findall(r'^section\("(\w+)"', self.page, re.M)
        self.assertEqual(sorted(drawn), sorted(["hello", "playing", "plans", "begun", "ahead", "tell", "games", "title", "next", "waiting", "news", "stages", "map", "work",
                                                "requests", "experiments", "health", "activity", "faults", "newer", "show", "story", "tried", "models", "pulse"]))
        for place in drawn:
            self.assertEqual(len(re.findall(r'<(?:section|div|nav)[^>]* id="%s"' % place, self.page)), 1, place)
        tabs = re.findall(r'(\w+): "\w+"', self.page.split("\nconst TABS = {")[1].split("}")[0])
        self.assertEqual(tabs, ["stages", "map", "work", "requests", "experiments", "health", "activity"])  # each has its tab in the drawer
        title = self.page.split('section("title"')[1].split("\n});\n")[0]
        self.assertIn("warnings(problems, g && g.slug)", title)  # a mistake in game.json has no section of its own: it is said here


class TestWhatIsDamaged(ViewBase):
    """damaged() takes the name of a file out of the tools' words. These are the tools' own words, and the page's own rules."""

    def setUp(self):
        super().setUp()
        self.page = PAGE.read_text(encoding="utf-8")
        self.made = self.page.split("\nfunction damaged(")[1].split("\n}\n")[0]
        rules = re.search(r"const stray = STRAY\.test\(p\), n = \(!stray && /(.+?)/\.exec\(p\) \|\| \[\]\), .*\n      const folder = \(/(.+?)/\.exec\(p\) \|\| \[\]\)\[1\];", self.made)
        self.wrong_name = re.compile(re.search(r"\nconst STRAY = /(.+?)/;\n", self.page).group(1))
        self.record, self.folder = (re.compile(rule) for rule in rules.groups())

    def test_a_copy_beside_a_record_is_not_the_record(self):
        """Explorer calls it "R-0005 - Copy.json". R-0005 itself is sound then, and Claude Code is not to be sent there."""
        for piece, name in (("tickets", "T-0005 - Copy.md"), ("requests", "R-0005 - Copy.json"), ("experiments", "E-0003 - Copy.json"), ("experiments", "E-3.json")):
            (self.game / piece).mkdir(exist_ok=True)
            (self.game / piece / name).write_text("{}", encoding="utf-8")
            problems = self.demo()[piece]["problems"]
            self.assertTrue(any(p.startswith(name) for p in problems), problems)
            for p in problems:
                self.assertRegex(p, self.wrong_name)
            (self.game / piece / name).unlink()
        (self.game / "requests" / "R-0005.json").write_text("{", encoding="utf-8")  # but the record itself is still named by its number
        for p in self.demo()["requests"]["problems"]:
            self.assertNotRegex(p, self.wrong_name)
            self.assertEqual(self.record.search(p).groups(), ("R", "0005"))
        for line in ('add(s.tickets.problems, "a ticket", "tickets");', 'add(s.requests.problems, "a request", "requests");'):
            self.assertIn(line, self.made)

    def test_only_the_file_with_the_numbers_is_called_the_numbers(self):
        """A record with a wrong name is not that file, and most games have none."""
        rule = re.search(r'for \(const p of s\.experiments\.problems\) add\(\[p\], \.\.\.\(/(.+?)/\.test\(p\) \? '
                         r'\["its numbers", "(.+?)"\] : \["an experiment", "experiments"\]\)\);', self.made)
        self.assertEqual(rule.group(2), experiment_schema.TUNING_FILE)
        self.experiment("E-3", "draft")
        for p in self.demo()["experiments"]["problems"]:
            self.assertNotRegex(p, rule.group(1))
        (self.game / "experiments" / "E-3.json").unlink()
        (self.game / experiment_schema.TUNING_FILE).write_text('{"fall_', encoding="utf-8")
        problems = self.demo()["experiments"]["problems"]
        self.assertTrue(problems)
        for p in problems:
            self.assertRegex(p, rule.group(1))

    def test_a_folder_that_is_lost_is_named_as_that(self):
        for name in ("tickets", "requests", "experiments"):
            self.assertEqual(self.folder.search("the folder %s of this game cannot be opened: [Errno 2] No such file or directory" % name).group(1), name)
        self.assertIn('folder ? "its " + folder : name, rec ? rec[1] + at + rec[2] : folder || file);', self.made)
        self.assertIn('!list[0].names[0].endsWith(" " + list[0].files[0]);', self.page)  # and it is not "a file"

    def test_files_with_a_wrong_name_are_counted(self):
        """They have no number of their own. If nobody counted them, two of them would be "a request" and "a file"."""
        for name in ("R-0004 - Copy.json", "R-0005 - Copy.json"):
            (self.game / "requests" / name).write_text("{}", encoding="utf-8")
        self.assertEqual([bool(self.wrong_name.search(p)) for p in self.demo()["requests"]["problems"]], [True, True])  # one line for each of them
        self.assertIn("if (stray) strays[file] = (strays[file] || 0) + 1;", self.made)
        self.assertIn('names: [...found].map(([name, file]) => strays[file] > 1 ? strays[file] + " " + file : name), ', self.made)  # "2 requests"

    def test_one_file_and_many_have_the_same_words(self):
        """One line says it of both, so it must not say "in them"."""
        for name in ("mendStop", "mendCard"):
            self.assertIn('"Something that waits for you may be in there', self.page.split("\nfunction %s(" % name)[1].split("\n}\n")[0])


class TestWhatADraftLacks(ViewBase):
    def test_what_a_draft_can_lack_has_words_on_the_page(self):
        """The page takes the field that a reason of the tool begins with, and says it in words of its own."""
        page = PAGE.read_text(encoding="utf-8")
        begins = re.compile(re.search(r"const field = \(/(.+)/\.exec\(p\)", page).group(1))
        known = set(re.findall(r"(\w+): ", page.split("\nconst LACKS = {")[1].split("\n};")[0]))
        self.assertIn('done_when: "how we will know that it is done, by at least one test"', page)  # one that only the person can see is not enough
        rid = self.new()
        empty, full = self.read(rid), self.fill(rid)
        played, tested = full["done_when"]
        for change in (empty, {"done_when": [played]}, {"done_when": [tested, dict(played, evidence="")]},
                       {"done_when": [tested, tested]}, {"topic": "smell"}, {"choice": dict(full["choice"], cost="low")},
                       {"choice": dict(full["choice"], technique="baked-gi"), "ruled_out": []},
                       {"ruled_out": [{"technique": "realtime-lights", "reason": "r"}]}, {"supersedes": "R-0099"},
                       # and what happens to a sound draft when the project changes under it
                       {"facts": dict(full["facts"], renderer="mobile")}, {"engine": dict(full["engine"], editor_version="4.7.1")}):
            self.put(rid, dict(full, **change))
            lacks = self.demo()["requests"]["list"][0]["not_ready"]
            self.assertTrue(lacks, change)
            for reason in lacks:
                self.assertIn((begins.match(reason) or ["", ""])[1], known, reason)


class TestWhichTicketIsDamaged(ViewBase):
    def test_a_card_about_tickets_finds_its_own_in_what_the_server_says(self):
        """The card waits for a ticket that cannot be read. It waited for good when a copy of a ticket's file lay in the folder, or
        another ticket was damaged, and said so of a ticket that was done."""
        self.assertIn("\nconst damagedTickets = (s) => [...s.tickets.problems, ...s.requests.problems];\n", PAGE.read_text(encoding="utf-8"))
        self.assertIn('\n    const hurt = (t) => damagedTickets(s).some((p) => p.startsWith(t + ":") || !s.tickets.list.some((x) => x.id === t));\n', PAGE.read_text(encoding="utf-8"))

        def hurt():
            """The same rule, for what the server says now."""
            got = self.demo()
            listed = [t["id"] for t in got["tickets"]["list"]]
            return [t for t in ("T-0001", "T-0002", "T-0003", "T-0004", "T-0005", "T-0006")
                    if any(p.startswith(t + ":") or t not in listed for p in got["tickets"]["problems"] + got["requests"]["problems"])]
        folder = self.game / "tickets"
        folder.mkdir(exist_ok=True)
        for n in range(1, 7):
            (folder / ("T-000%d.md" % n)).write_text("---\nid: T-000%d\nstage: done\n---\n" % n, encoding="utf-8")
        (folder / "T-0006 - Copy.md").write_text("---\nid: T-0006\nstage: ready\n---\n", encoding="utf-8")
        self.assertEqual((len(self.demo()["tickets"]["problems"]), hurt()), (1, []))
        for name, text in (("T-0001.md", "Only words.\n"), ("T-0002.md", "---\nid: T-0002\nstage: nowhere\n---\n"),
                           ("T-0003.md", "---\n<<<<<<< a\nstage: ready\n=======\nstage: blocked\n>>>>>>> b\n---\n")):
            (folder / name).write_text(text, encoding="utf-8")
        (folder / "T-0004.md").unlink()
        (folder / "T-0004.md").mkdir()  # nothing can read it
        self.assertEqual(hurt(), ["T-0001", "T-0002", "T-0003", "T-0004"])
        with mock.patch("studio_view._tickets", side_effect=OSError("locked")):  # nor any of them
            self.assertEqual(len(hurt()), 6)

    def test_a_ticket_with_two_versions_in_its_file_is_told_by_its_id(self):
        """The page asks for that id, so that it does not call built what only one of the two versions calls done."""
        self.approved()
        text = self.ticket_text("T-0001")
        self.ticket_path("T-0001").write_text(text.replace("stage: backlog", "<<<<<<< HEAD\nstage: building\n=======\nstage: done\n>>>>>>> origin/main"), encoding="utf-8")
        got = self.demo()["tickets"]
        self.assertEqual([t["stage"] for t in got["list"] if t["id"] == "T-0001"], ["done"])
        self.assertEqual([p.split(":")[0] for p in got["problems"]], ["T-0001"])

    def test_a_ticket_whose_file_is_gone_is_damaged_while_its_request_names_it(self):
        """"Nothing is blocked any more" stood on the open card when the file of the blocked ticket was taken away."""
        self.approved()
        self.ticket_path("T-0001").unlink()
        got = self.demo()
        self.assertEqual((got["tickets"]["problems"], [t["id"] for t in got["tickets"]["list"]]), ([], ["T-0002"]))
        self.assertIn("T-0001 does not exist", " ".join(got["requests"]["problems"]))  # it is told there alone

    def test_nothing_is_called_built_while_a_ticket_of_the_same_wish_cannot_be_read(self):
        """"This is built" stood above the ticket to play. The file of another one, that nobody had built yet, was damaged."""
        page = PAGE.read_text(encoding="utf-8")
        made = page.split("\nfunction playtests(")[1].split("\n}\n")[0]
        for line in ("const known = [...s.tickets.list.map((t) => t.id), ...s.requests.list.flatMap((r) => r.tickets)];",
                     'const lost = damagedTickets(s).map((p) => p.split(":")[0]).filter((id) => /^T-\\d+$/.test(id) && !known.includes(id));',
                     "const unread = r ? r.tickets.filter((id) => !all.some((x) => x.id === id)) : lost;"):
            self.assertIn(line, made)
        # one with two versions in its file is in the list, with the stage of the last one: that may be "done", and the first one's is another
        self.assertIn('const torn = (x) => damagedTickets(s).some((p) => p.startsWith(x.id + ":"));', made)
        # and the open card of the one to play does not say that it is over
        self.assertIn("const unread = () => play && playtests(slug).some(([t, rest]) => tickets.includes(t.id) && rest.some((x) => !x.stage));", page)

        def unread(tid):
            """The same rule, for what the server says now."""
            got = self.demo()
            tickets, asked = got["tickets"]["list"], {r["id"]: r["tickets"] for r in got["requests"]["list"]}
            ref = next(t["request_ref"] for t in tickets if t["id"] == tid)
            known = [t["id"] for t in tickets] + sum(asked.values(), [])
            return ([t for t in asked[ref] if t not in [x["id"] for x in tickets if x["request_ref"] == ref]] if ref in asked else
                    [t for t in (p.split(":")[0] for p in got["tickets"]["problems"] + got["requests"]["problems"]) if re.search(r"^T-\d+$", t) and t not in known])
        self.approved()  # T-0001 is for a builder, and T-0002 is to be played
        for tid in ("T-0003", "T-0004"):  # these two came from no request
            self.ticket_path(tid).write_text("---\nid: %s\nkind: %s\nstage: ready\n---\n" % (tid, "code" if tid == "T-0003" else "playtest"), encoding="utf-8")
        self.assertEqual((unread("T-0002"), unread("T-0004")), ([], []))
        builders = [self.ticket_path(tid) for tid in ("T-0001", "T-0003")]
        for text in ("", "Only words.\n", "---\nid: T-0001\nsta"):  # nothing in it, or only a part of it is written
            builders[0].write_text(text, encoding="utf-8")
            self.assertEqual((unread("T-0002"), unread("T-0004")), (["T-0001"], []), text)
        for path in builders:
            path.unlink()
        self.assertEqual(unread("T-0002"), ["T-0001"])
        for path in builders:
            path.mkdir()  # nothing can read it
        self.assertEqual((unread("T-0002"), unread("T-0004")), (["T-0001"], ["T-0003"]))

    def test_the_newer_request_names_the_one_that_it_replaced(self):
        """The file of the old one was damaged, and the tickets that were put aside with it stood on the path as blocked."""
        self.assertIn('\nconst replacedIn = (s) => s.requests.list.flatMap((r) => [["superseded", "rejected"].includes(r.status) ? r.id : "", ["approved", "superseded"].includes(r.status) ? r.supersedes : ""]).filter(Boolean);\n', PAGE.read_text(encoding="utf-8"))

        def replaced():
            """The same rule, for what the server says now."""
            asked = self.demo()["requests"]["list"]
            return {i for r in asked for i in (r["id"] if r["status"] == "superseded" else "", r["supersedes"] if r["status"] in ("approved", "superseded") else "") if i}
        first = self.approved()
        second = self.approved("darker", supersedes=first)
        self.fill(self.new("darker still"), supersedes=second)  # a draft replaces nothing yet
        self.assertEqual(replaced(), {first})
        self.put(first, self.path(first).read_text(encoding="utf-8")[:300])
        self.assertEqual(replaced(), {first})
        self.path(first).unlink()
        self.assertEqual(replaced(), {first})

    def test_a_blocked_ticket_whose_request_cannot_be_looked_up_is_not_called_blocked(self):
        """The folder of the requests was gone, and tickets that were put aside with a replaced one came back on the path as blocked."""
        page = PAGE.read_text(encoding="utf-8")
        self.assertIn("  const unread = (id, from) => id && from.problems.length > 0 && !from.list.some((x) => x.id === id), aside = putAside(s);\n", page)
        self.assertIn('t.stage === "blocked" && !aside.includes(t) && (unread(t.request_ref, s.requests) || unread(t.experiment_ref, s.experiments))', page)
        self.assertIn("unknown: mayBeAside(s).map((t) => t.id)", page)
        self.assertIn('blocked = list.filter((t) => t.stage === "blocked" && !d.unknown.includes(t.id));', page)  # nor in the drawer
        first = self.approved()
        self.approved("darker", supersedes=first)
        aside = [t for t in self.demo()["tickets"]["list"] if t["request_ref"] == first]
        self.assertTrue(aside and all(t["stage"] == "blocked" for t in aside))

        def unknown():
            """The same rule, for what the server says now."""
            game = self.demo()
            asked = game["requests"]
            return [t["id"] for t in game["tickets"]["list"] if t["stage"] == "blocked" and asked["problems"] and t["request_ref"] not in [r["id"] for r in asked["list"]]]
        self.assertEqual(unknown(), [])
        for file in self.path(first).parent.iterdir():
            file.unlink()
        self.path(first).parent.rmdir()
        self.assertEqual(unknown(), [t["id"] for t in aside])


if __name__ == "__main__":
    unittest.main()
