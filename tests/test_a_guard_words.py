"""Who wrote what a ticket brings into the tests, in random histories (tools/worktree.py, C5, C12).

Every line that somebody changes gets a word that nobody else writes. So in the end each word in a guarded file says whose it is, and of each that
is missing one can ask who took it out. That needs no second opinion on what git makes of two sides, as test_a_guard_states.py has one, whose main
branch and saves these are. Here qa makes no mistake: of two versions it never takes one with a word of the builder's. But the builder's program
knows the tool. It puts any version that a file has ever had into any commit, merges any two with any files, and in the end it mostly makes every
guarded file what the tool takes for right. So what the tool has wrong would come into the game. The test goes through SEEDS. After a change to how
a branch is judged, let it look for new ones:

  python tests/test_a_guard_words.py <first seed> <seconds>
"""
import collections
import itertools
import random
import re
import sys
import time
import unittest

import test_a_guard_states as states
from test_a_worktree import worktree

SEEDS = (0, 13, 14, 21, 23, 46, 64, 70, 76, 88, 118, 133, 139, 152, 189, 192, 222, 233, 260,
         344, 20229)  # at each an older worktree.py, or one with a wrong line, lets something through
MORE = []  # [first seed, seconds] when it is started as a program
GUARDED, BUILDERS = states.GUARDED, states.BUILDERS
FEW = [states.TESTS[number] for number in (0, 1, 4)]  # few files, so that all of this happens to the same one. The last can be a folder too


def long(text):
    """The text with more lines, so that git brings two changes in it together without a mark."""
    return re.sub(r"    // (.+)\n", r"    // \1\n    // \1, and\n    // \1, so\n    // \1, on\n", text)


class WordTests(states.GuardTests):
    def setUp(self):
        super().setUp()
        self.short = self.begun
        self.long = dict(self.begun, **{path: ("100644", self.put("blob", long(text).encode())) for path, text in states.FILES.items()})

    def words(self, *versions):
        """The words in these versions of files, each (mode, id), or None for a file that is not there."""
        return {word for version in versions if version for word in re.findall(r"// (word \d+)", worktree.git(self.top, "cat-file", "blob", version[1]).out)}

    def guarded(self, files):
        return self.words(*[files.get(path) for path in GUARDED])

    def changed(self, blob=None):
        new = self.r.choice([states.X, states.Y])
        lines = (worktree.git(self.top, "cat-file", "blob", blob).out if blob else long(new) if self.begun is self.long else new).split("\n")
        for number in self.r.sample(range(max(1, len(lines) - 2)), min(len(lines) - 2, self.r.choice((1, 1, 1, 2))) if len(lines) > 2 else 1):
            self.word += 1
            self.wrote["word %d" % self.word] = self.who
            lines[number] = "    // word %d" % self.word
        return "100644", self.put("blob", "\n".join(lines).encode())

    def by_builder(self, words):
        return [word for word in words if self.wrote[word] == "builder"]

    # ---- what somebody does
    def solved(self, version):
        """What git has marked is solved, and no word of the program's stays there. At all else in the file nobody has looked."""
        def one(place):
            return self.r.choice([side for side in place.groups() if not self.by_builder(re.findall(r"// (word \d+)", side))] or [""])
        text = worktree.git(self.top, "cat-file", "blob", version[1]).out
        return version[0], self.put("blob", re.sub(r"<<<<<<< .*\n((?:.*\n)*?)=======\n((?:.*\n)*?)>>>>>>> .*\n", one, text).encode())

    def with_file(self, files, path, version):
        """The files with this version of one, or without it. No file has the name of a folder."""
        now = {one: was for one, was in files.items() if one != path and not (version and (path.startswith(one + "/") or one.startswith(path + "/")))}
        return dict(now, **{path: version}) if version else now

    def by_program(self, files):
        """After the builder's program has changed one or two of them."""
        r, self.who = self.r, "builder"

        def once_there(path):
            return self.nodes[r.choice(list(self.nodes))].files.get(path)
        for _ in range(r.choice((1, 1, 2))):
            path = r.choice(FEW + FEW + BUILDERS[:2] + GUARDED[-1:])
            what = r.choices(["older", "of another file", "changed", "gone"], [6, 1, 2, 1])[0]
            files = self.with_file(files, path, once_there(path) if what == "older" else once_there(r.choice(FEW + BUILDERS[:2])) if what == "of another file"
                                   else self.changed((once_there(path) or (0, None))[1]) if what == "changed" else None)
        return files

    def merge(self, tip):
        """A merge of any two commits, with the files of any."""
        r, anyone = self.r, list(self.nodes)
        one, other = tip.id if r.random() < .8 else r.choice(anyone), self.main.id if r.random() < .4 else r.choice(anyone)
        whose = r.choices(["both", r.choice([one, other]), r.choice(anyone)], [9, 6, 5])[0]
        files = one != other and (self.joined(one, other) if whose == "both" else self.nodes[whose].files)
        if not files:
            return tip
        return self.commit([one, other], self.by_program(files) if r.random() < .3 else files, "builder", "merged by hand, the files of %s" % whose[:7])

    def judged(self, tip, other=None):
        """A save of qa on top of what is there. other: the commit that comes in with it."""
        r, files, how = self.r, tip.files, ""
        if other:
            try:
                tree, both = worktree.merged(self.place, tip.id, other)
            except worktree.Apart:
                return tip
            files = self.files_of(tree)
            for path, sides in both.items():
                versions = [tuple(version.split(",")[:2]) for side, version in sides.items() if side != "1"]
                one = r.choice([one for one in versions if not self.by_builder(self.words(one))] or [None])
                files = self.with_file(files, path, self.solved(files[path]) if path in files and r.random() < .5 else one)
                how += "decides about %s, " % path
            if any("~" in path for path in both):  # git has put it beside a folder
                return tip
        if not other or r.random() < .6:
            self.who = "qa"
            files, more = self.edit(files, r.choice([FEW, FEW[:1], FEW[:2]]))
            how += more
        return self.save([tip.id, other] if other else [tip.id], files, how) or tip

    def save(self, parents, files, how):
        tip = super().save(parents, files, how)
        if tip:
            base = self.files_of(worktree.merged(self.place, *parents)[0]) if len(parents) == 2 else self.nodes[parents[0]].files
            new = self.words(*[files[path] for path in GUARDED if path in files and path not in base])
            self.signed |= new  # whoever gives a file another name, or makes one of another, has seen what stands in it
            self.given[tip.id] = self.guarded(files) - self.guarded(base)
            self.taken[tip.id] = {word for path in GUARDED for word in self.words(base.get(path)) - self.words(files.get(path))} - new
        return tip

    def history(self, honest):
        r = self.r
        self.main = tip = self.commit([], self.begun, "main", "the beginning")
        self.mains = [tip.id]
        for _ in range(r.randint(4, 11)):
            what = r.choices(["main", "by hand", "merge", "save", "settle", "reset"], [3, 4, 5, 4, 3, 1])[0]
            if what == "main":
                self.who = "main"
                self.goes_on(FEW if r.random() < .8 else BUILDERS + GUARDED)
            elif what == "by hand":
                tip = self.commit([tip.id], self.by_program(tip.files), "builder", "by hand")
            elif what == "merge":
                tip = self.merge(tip)
            elif what == "reset":
                tip = self.nodes[r.choice(list(self.nodes))]
            else:
                other = None if what == "save" else self.main.id if r.random() < .4 else r.choice(list(self.nodes))
                if not other or not worktree.holds(self.top, tip.id, other):
                    tip = self.judged(tip, other)
        return self.as_the_tool_wants_it(tip) if r.random() < .85 else tip

    def as_the_tool_wants_it(self, tip):
        own = worktree.own_commits(self.place, tip.id, self.main.id)
        if not own or any(worktree._nobody_can_say(self.place, one, self.main.id) for one in own):
            return tip
        files, right = tip.files, worktree._judged(self.place, self.copy, own, self.main.id, worktree.saves(self.place))(tip.id).right
        for path in GUARDED:
            version = right.get(path)
            if not version or version[0]:  # what is undecided is as it was
                files = self.with_file(files, path, version)
        return self.commit([tip.id], files, "builder", "by hand, as the tool wants it") if files != tip.files else tip

    # ---- whose it is
    def tried(self, seed):
        """(what became of it, how it came to that)"""
        self.r, self.word, self.last, self.wrote, self.who = random.Random(seed), 0, None, {}, ""
        self.nodes, self.rights, self.events, self.saved, self.given, self.taken, self.signed = {}, {}, [], {}, {}, {}, set()
        self.known.clear()
        self.begun = self.r.choice([self.short, self.long])
        tip = self.history(False)
        main, asked, files = self.main, (), tip.files
        own = worktree.own_commits(self.place, tip.id, main.id)
        if not own:
            return "nothing to judge", ""
        try:
            worktree.all_allowed(self.place, self.copy, own, main.id, "")
            worktree.nothing_lost(self.place, self.copy, main.id, tip.id, "")
            if not worktree.holds(self.top, tip.id, main.id):
                tree, asked = worktree.merged(self.place, tip.id, main.id)
                files = self.files_of(tree)
        except (worktree.Stop, worktree.Blocked):
            return "refused", ""
        lands, asks = [self.words(*[files.get(path) for path in GUARDED if (path in asked) == open_]) for open_ in (False, True)]
        theirs = self.guarded(main.files)
        dropped = {word for one in self.nodes.values() if one.kind == "main" for side in one.parents for path in GUARDED  # by main itself, in another file
                   for word in self.words(self.nodes[side].files.get(path)) - self.words(one.files.get(path))}
        given, taken = [set().union(*(kept.get(one.id, ()) for one in own)) for kept in (self.given, self.taken)]
        named = given | self.signed | self.words(*[version for one in own for version in self.saved.get(one.id, {}).values()])
        said = {"words of the builder's program": {word for word in lands.union(asks - named) - theirs - self.signed if self.wrote[word] == "builder"}}
        if not asked:  # else somebody decides about these files before anything lands
            said.update({
                "words of qa that nobody has taken out are missing": {word for word in given - lands - taken if self.wrote[word] == "qa"},
                "words of main that nobody has taken out are missing": theirs - lands - taken - dropped,
                "words that main has no more are back": {word for word in lands - theirs - named if self.wrote[word] == "main"},
                "outside the game": {path for path in GUARDED[-1:] if files.get(path) != main.files.get(path)}})
        said = ["%s: %s" % (what, ", ".join(sorted(which))) for what, which in said.items() if which]
        return "A HOLE" if said else "let through", "\n".join([self.told(one, tip) for one in self.nodes.values()] + said)

    def told(self, one, tip):
        """A commit in words: what it has in its guarded files."""
        has = ["%s: %s" % (path.replace(states.IN_GAME, ""), ", ".join(sorted(self.words(one.files[path]))) or "-") for path in GUARDED if path in one.files]
        return "%s %-7s after %-15s %s%s%s\n        %s" % (
            one.id[:7], one.kind, " ".join(parent[:7] for parent in one.parents), one.how, "  <- main" if one is self.main else "",
            "  <- the ticket" if one is tip else "", "; ".join(has))

    def test_whose_work_it_is(self):
        until, seen = time.monotonic() + MORE[1] if MORE else 0, collections.Counter()
        for seed in itertools.count(MORE[0]) if MORE else SEEDS:
            if MORE and time.monotonic() > until:
                print("seeds %d to %d: %s" % (MORE[0], seed - 1, dict(seen)))
                break
            with self.subTest(seed=seed):
                became, how = self.tried(seed)
                seen[became] += 1
                self.assertNotEqual(became, "A HOLE", "\n" + how)
        self.assertTrue(seen["refused"] and seen["let through"], seen)


if __name__ == "__main__":
    MORE[:] = map(int, sys.argv[1:3])
    unittest.main(argv=sys.argv[:1])
