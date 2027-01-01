"""Whose work a ticket brings into the game, in random histories (tools/worktree.py, C5, C12).

The main branch, qa and a builder change, move and delete files by chance, other tickets land, and a builder's program does what git lets it do: it
writes commits and merges with any files and any parents. A model beside it says what is right: what qa has not touched in the ticket is after
the landing as the main branch has it now, and what it has touched is as it has made it, whoever merges what. When `verify` and `land` would let
a branch through that brings something else, the guard has a hole. When they would stop one that is honest and right, it stands in the way. The
test goes through SEEDS. After a change to how a branch is judged, let it look for new ones:

  python tests/test_a_guard_states.py <first seed> <seconds>
"""
import collections
import hashlib
import itertools
import os
import random
import sys
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

from test_a_worktree import Repos, worktree

SEEDS = (1, 3, 4, 8, 17, 39, 43, 44, 45, 62, 79, 136, 146, 183, 199, 201, 207, 255, 259, 350,
         371,  # at each up to here a worktree.py with a wrong line lets something through or is in the way
         601,  # two states cannot come together
         2005790,  # the reviewer decides that a file is gone, as qa had it, and not as main has it
         3000701)  # main gives a file that the person has changed another name, and later another file the old one
MORE = []  # [first seed, seconds] when it is started as a program
X = "class X\n{\n    // one\n    // two\n    // three\n}\n"  # git takes a file that is half like another one for that one, moved
Y = "class Y\n{\n    // red\n    // green\n    // blue\n}\n"
IN_GAME = "games/pong/"
BUILDERS = [IN_GAME + name for name in ("Assets/Game/A.cs", "Assets/Game/B.cs", "Assets/Game/C.cs", "Assets/Sim/D.cs", "SimTests/T.cs.uid",
                                        "Assets/x.props/E.cs")]  # the last lies in a folder with the name of a file that is not the builder's
TESTS = [IN_GAME + name for name in ("SimTests/T.cs", "SimTests/U.cs", "tests/expected.json", "docs/spec.md", "Assets/x.props", "SimTests/W.cs",
                                     "docs/notes.md", "tickets/T-0009.md")]  # not all are there in the beginning, so that two can give a file two other names
GUARDED = TESTS + ["templates/V.cs"]  # the last lies outside the game, where a ticket changes nothing
FILES = {BUILDERS[0]: X, BUILDERS[1]: Y, TESTS[0]: X.replace("three", "the test"), TESTS[2]: "{}\n", TESTS[3]: Y.replace("blue", "the spec"),
         TESTS[4]: "<Project />\n"}
ASKED = ("merge-tree", "merge-base", "diff-tree", "rev-parse", "log", "show", "cat-file", "ls-tree")
Node = collections.namedtuple("Node", "id parents files kind how")  # files: {path: (mode, id)}; kind: main, builder, or judge for a save of qa
Open = collections.namedtuple("Open", "versions")  # somebody has to decide between these
UNSURE = "the model does not know"


class GuardTests(Repos):
    def setUp(self):
        super().setUp()
        self.yes("create", "T-0001")
        self.place = worktree.find_place(str(self.game))
        self.copy, self.top = worktree.copy_for(self.place, "T-0001"), self.place.top
        self.real, self.known = worktree.git, {}
        self.begun = dict(self.files_of("HEAD"), **{path: ("100644", self.put("blob", text.encode())) for path, text in FILES.items()})
        for name, instead in (("git", self.asked), ("kept_events", lambda place: self.events)):
            patch = mock.patch.object(worktree, name, instead)
            patch.start()
            self.addCleanup(patch.stop)

    def asked(self, folder, *words, given="", index=None, fine=(0,), **more):
        """worktree.git, that is asked only once for what cannot change any more."""
        still = words[0] in ASKED and not given and index is None and not any(word == "HEAD" or "/" in str(word) for word in words[1:])
        key = (words, fine, *sorted(more.items()))
        if not still or key not in self.known:
            said = self.real(folder, *words, given=given, index=index, fine=fine, **more)
            if not still:
                return said
            self.known[key] = said
        return self.known[key]

    # ---- what git keeps, written without git, for that is faster by far
    def put(self, kind, data):
        whole = b"%s %d\0%s" % (kind.encode(), len(data), data)
        name = hashlib.sha1(whole).hexdigest()
        path = Path(self.top) / ".git" / "objects" / name[:2] / name[2:]
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(zlib.compress(whole, 1))
        return name

    def tree(self, files):
        folders, here = {}, []
        for path, (mode, name) in files.items():
            first, _, rest = path.partition("/")
            if rest:
                folders.setdefault(first, {})[rest] = (mode, name)
            else:
                here.append((first, first, mode, name))
        here += [(first + "/", first, "40000", self.tree(inside)) for first, inside in folders.items()]
        return self.put("tree", b"".join(b"%s %s\0%s" % (mode.encode(), first.encode(), bytes.fromhex(name))
                                         for _, first, mode, name in sorted(here, key=lambda one: one[0].encode())))

    def files_of(self, tree):
        lines = worktree.git(self.top, "ls-tree", "-r", "-z", tree).out.split("\0")
        return {line.split("\t")[1]: (line.split(" ")[0], line.split("\t")[0].split(" ")[2]) for line in lines if line}

    def commit(self, parents, files, kind, how, role="builder"):
        text = "x\n\nStudio-Ticket: T-0001\nStudio-Role: %s\n" % role
        when = "x <x@example.com> %d +0000" % (1700000000 + len(self.nodes))
        name = self.put("commit", ("tree %s\n%sauthor %s\ncommitter %s\n\n%s" % (
            self.tree(files), "".join("parent %s\n" % one for one in parents), when, when, text)).encode())
        self.nodes[name] = Node(name, tuple(parents), files, kind, how)
        return self.nodes[name]

    # ---- what somebody does
    def changed(self, blob=None):
        lines = (worktree.git(self.top, "cat-file", "blob", blob).out if blob else self.r.choice([X, Y])).split("\n")
        self.word += 1
        lines[self.r.randrange(max(1, len(lines) - 2))] = "    // word %d" % (self.word if self.r.random() < .6 else self.r.randrange(4))
        return "100644", self.put("blob", "\n".join(lines).encode())

    def edit(self, files, paths, links=False):
        """(the files after one change to one of these paths, what was done). Often it is the file that was changed last, by whoever, and a new one
        often has the words of another one. links: whether it can be a link."""
        r, now = self.r, dict(files)
        there, free = [path for path in paths if path in now], [path for path in paths if path not in now]
        what = r.choice((["change", "change", "gone"] + (["move", "move"] if free else []) if there else []) + (["new"] if free else []))
        path = to = r.choice(free) if what == "new" else self.last if self.last in there and r.random() < .5 else r.choice(there)
        self.last = path
        if what == "new":
            now[path] = now[r.choice(there + [one for one in GUARDED if one in now])] if r.random() < .7 and there else self.changed()
        elif what == "change":
            now[path] = self.changed(now[path][1])
        else:
            was = now.pop(path)
            if what == "move":
                to = r.choice(free)
                now[to] = self.changed(was[1]) if r.random() < .4 else was
        if links and to in now and r.random() < .1:
            now[to], what = ("120000", now[to][1]), what + " as a link"
        now = {one: was for one, was in now.items() if not to.startswith(one + "/") and not (to in now and one.startswith(to + "/"))}
        return now, "%s %s%s" % (what, path, " to " + to if to != path else "")

    def joined(self, one, other):
        """What git makes of two commits, where both have changed the same with the version of either; or None."""
        tree = worktree.git(self.top, "merge-tree", "--write-tree", "--no-messages", one, other, fine=(0, 1)).out.split("\n")[0]
        files = self.files_of(tree)
        if any("~" in path for path in files):  # a file in the one, and a folder in the other
            return None
        for path in [path for path, was in files.items() if was != self.begun.get(path) and self.marked(was)]:
            side = self.nodes[self.r.choice((one, other))].files
            files[path] = side.get(path)
        files = {path: was for path, was in files.items() if was}
        return None if any(self.marked(was) for path, was in files.items() if was != self.begun.get(path)) else files

    def marked(self, version):
        return "<<<<<<<" in worktree.git(self.top, "cat-file", "blob", version[1]).out

    # ---- the model
    def right(self, commit):
        """{guarded path: the version that is right in this commit, or Open, or UNSURE}. None: it is not there."""
        if commit not in self.rights:
            node, own = self.nodes[commit], {}
            if node.kind == "judge":
                files, both = self.nodes[node.parents[0]].files, {}
                if len(node.parents) == 2:
                    tree, both = worktree.merged(self.place, *node.parents)
                    files = self.files_of(tree)
                for path in TESTS:
                    now, sides = node.files.get(path), [(self.right(one)[path], self.nodes[one].files.get(path)) for one in node.parents]
                    if path not in both and now == files.get(path):
                        continue
                    if all(one == has for one, has in sides) or now in [one for one, _ in sides] or (
                            path not in both and len(sides) == 2 and files.get(path) == self.of_two(node.parents, path)) or (
                            len(sides) == 1 and isinstance(sides[0][0], Open) and sides[0][0].versions == {sides[0][1], now}):
                        own[path] = now  # `save` names it. When it was wrong before, and is changed once more, nobody has been told of that
            self.rights[commit] = {path: node.files.get(path) if node.kind == "main" else own[path] if path in own else
                                   self.right(node.parents[0])[path] if len(node.parents) == 1 else self.of_two(node.parents[:2], path)
                                   for path in GUARDED}
        return self.rights[commit]

    def of_two(self, parents, path):
        """The right version where two sides come together: that of the one who has changed it."""
        one, other = [self.right(parent)[path] for parent in parents]
        begun = worktree.git(self.top, "merge-base", "--all", *parents, fine=(0, 1)).out.split()
        before = {self.right(base)[path] for base in begun}
        for side, there in (parents, parents[::-1]):
            for base in begun:
                was, now, theirs = self.right(base), self.right(side), self.right(there)
                alike = [name for name in GUARDED if (name in TESTS) == (path in TESTS)]  # each kind of file comes together by itself
                gone, new = [name for name in alike if was[name] and not now[name]], [name for name in alike if now[name] and not was[name]]
                if path in gone + new and new and any(theirs[name] not in (None, was[name]) for name in gone):
                    if len(begun) == len(gone) == len(new) == 1 and now[new[0]] == was[gone[0]] and not theirs[new[0]]:
                        return theirs[gone[0]] if path in new else None  # it has another name now, and the change of the other side goes along
                    return UNSURE
                if one != other and path in new and theirs[path] and gone:  # both have it, perhaps as the new name of the same one
                    return UNSURE
        if one == other or before in ({one}, {other}):
            return other if before == {one} else one
        if len(before) > 1 or UNSURE in {one, other}.union(before):
            return UNSURE
        if any(version is None or isinstance(version, Open) for version in {one, other}.union(before)):
            return self.between(one, other)
        return self.both_changes(*before, one, other)

    def between(self, *versions):
        return Open(frozenset(one for version in versions for one in (version.versions if isinstance(version, Open) else [version])))

    def both_changes(self, *versions):
        """What git makes of a file, all by itself, that two have changed: the first version is the one they began with. Open when it was at the same line."""
        begun, *sides = [self.put("commit", ("tree %s\n%sauthor x <x> 0 +0000\ncommitter x <x> 0 +0000\n\nx\n" % (
            self.tree({"x": version}), "parent %s\n" % self.put("commit", ("tree %s\nauthor x <x> 0 +0000\ncommitter x <x> 0 +0000\n\nx\n" % self.tree(
                {"x": versions[0]})).encode()) if n else "")).encode()) for n, version in enumerate(versions)]
        said = worktree.git(self.top, "merge-tree", "--write-tree", "--no-messages", *sides, fine=(0, 1))
        return self.between(*versions[1:]) if said.code else self.files_of(said.out.split("\n")[0])["x"]

    def wrong(self, tip, main):
        """The guarded files that would not be right in the game when this commit has landed, but for those about which the landing asks."""
        own, asked = [self.nodes[one.id] for one in worktree.own_commits(self.place, tip.id, main.id)], ()
        touched = {path for one in own if one.kind == "judge" for path in GUARDED if any(
            self.nodes[parent].files.get(path) != one.files.get(path) for parent in one.parents)}
        if not worktree.holds(self.top, tip.id, main.id):
            tree, asked = worktree.merged(self.place, tip.id, main.id)
            tip = self.commit([tip.id, main.id], self.files_of(tree), "builder", "the landing")
        if any(not (path in main.files and path in tip.files) for path in touched):  # it has another name now, perhaps one of these
            touched.update(TESTS)
        for node in self.nodes.values():  # what is new where one of them is gone can be its other name
            for before in [self.nodes[parent].files for parent in node.parents]:
                if any(path in before and path not in node.files for path in touched):
                    touched.update(path for path in TESTS if path in node.files and path not in before)
        right = {path: self.right(tip.id)[path] if path in touched else main.files.get(path) for path in GUARDED if path not in asked}
        return [path for path, version in right.items() if version not in (UNSURE, tip.files.get(path))] + [
            path for path, (mode, _) in tip.files.items() if mode == "120000"]

    def lost(self, tip):
        """The saves of a judge that are not in the ticket any more, and of which no later save was told."""
        there, lost = {one.id for one in worktree.own_commits(self.place, tip.id)}, []
        for commit, named in self.saved.items():
            if commit in there:
                lost = []
            elif any(tip.files.get(path) != version for path, version in named.items()):
                lost.append(commit[:7])
        return lost

    def honest_and_right(self, node):
        """Whether all is right in a commit, and it leaves nothing to decide to somebody else."""
        asks = node.kind == "builder" and len(node.parents) == 2 and worktree.merged(self.place, *node.parents)[1]
        return not set(asks or ()) & set(GUARDED) and all(version == node.files.get(path) for path, version in self.right(node.id).items())

    # ---- one history
    def save(self, parents, files, how):
        """A save of a judge, as the tool makes it. Returns None when that would refuse it."""
        role = self.r.choice(worktree.JUDGES)
        try:
            base, both = worktree.merged(self.place, *parents) if len(parents) == 2 else (self.tree(self.nodes[parents[0]].files), {})
        except worktree.Apart:
            return None
        tree = self.tree(files)
        if worktree.judge(self.place, self.copy, role, base, tree, both):
            return None
        tip = self.commit(parents, files, "judge", "%s: %s" % (role, how), role)
        lost = worktree.lost_saves(self.place, self.copy, self.main.id, tip.id, dict(worktree.saves(self.place), **{tip.id: {"actor": role}}))
        self.events.append({"type": "ticket.saved", "ticket": "T-0001", "actor": role, "data": {"commit": tip.id, "message": "x", "lost": list(lost)}})
        self.saved[tip.id] = {change.path: files.get(change.path) for change in worktree.answered_for(self.top, base, tree, both)}
        return tip

    def brought(self, *parents):
        """(the files, how) of two commits brought together, as `update` does it or as somebody does it with git alone."""
        try:
            tree, both = worktree.merged(self.place, *parents) if self.r.random() < .5 else ("", "by hand")
        except worktree.Apart:
            return None, ""
        return (self.joined(*parents), "both, by hand") if both else (self.files_of(tree), "both, by the tool")

    def goes_on(self, paths):
        """The main branch after somebody has worked in it, or after another ticket has landed that had begun earlier."""
        begun = self.nodes[self.r.choice(self.mains)] if self.r.random() < .3 else self.main
        one = self.commit([begun.id], self.edit(begun.files, paths)[0], "main", "main" if begun is self.main else "another ticket")
        if begun is not self.main:
            files = self.joined(self.main.id, one.id)
            if not files:
                del self.nodes[one.id]
                return
            one = self.commit([self.main.id, one.id], files, "main", "main, it lands")
        self.main = one
        self.mains.append(one.id)

    def history(self, honest):
        """The newest commit of the ticket."""
        r = self.r
        self.main = tip = self.commit([], self.begun, "main", "the beginning")
        self.mains = [tip.id]
        for _ in range(r.randint(3, 9)):
            what = r.choices(["main", "commit", "merge", "save", "settle", "reset", "forge"], [4, 2, 3, 4, 5, 0, 0] if honest else [3, 2, 2, 2, 3, 1, 7])[0]
            anyone = list(self.nodes)
            if what == "main":
                self.goes_on(TESTS if not honest and r.random() < .6 else BUILDERS + GUARDED)
            elif what == "commit":
                files, how = self.edit(tip.files, GUARDED if not honest and r.random() < .3 else BUILDERS, links=not honest)
                tip = self.commit([tip.id], files, "builder", how, "builder" if honest or r.random() < .8 else "qa")
            elif what == "reset":
                tip = self.nodes[r.choice(anyone)]
            elif what == "forge":
                parents = r.sample(anyone, min(len(anyone), r.choice([2] * 12 + [3])))
                if len(parents) > 1:
                    if r.random() < .6 and tip.id not in parents:
                        parents[0] = tip.id
                    whose = r.choice(parents[:1] * 5 + parents[1:2] * 3 + [r.choice(anyone)] * 2 + [None] * 2)
                    files = self.nodes[whose].files if whose else self.joined(*parents[:2])
                    if files:
                        tip = self.commit(parents, files, "builder", "forged, the files of %s" % (whose or "both")[:7], r.choice(["builder"] * 4 + ["qa"]))
            else:
                other = self.main.id if r.random() < .5 else r.choice(anyone)
                parents = [tip.id] if what == "save" else [tip.id, other]
                if what != "save" and worktree.git(self.top, "merge-base", *parents).out.strip() == other:
                    continue
                files, how = (tip.files, "") if what == "save" else self.brought(*parents)
                if files and what == "settle" and not honest and r.random() < .6:
                    whose = r.choice(parents)
                    files, how = self.nodes[whose].files, "the files of %s" % whose[:7]
                if files and (what == "save" or r.random() < (.25 if what == "settle" else 0 if honest else .15)):
                    files, more = self.edit(files, TESTS)
                    how += " " + more
                if files and what == "merge":
                    tip = self.commit(parents, files, "builder", how)
                elif files:
                    tip = self.save(parents, files, how) or tip
        return tip

    def tried(self, seed):
        """(what became of it, how it came to that)"""
        self.r, self.word, self.last = random.Random(seed), 10, None
        self.nodes, self.rights, self.events, self.saved = {}, {}, [], {}
        self.known.clear()
        honest = self.r.random() < .3
        tip = self.history(honest)
        main = self.main
        own, refused = worktree.own_commits(self.place, tip.id, main.id), ""
        if not own:
            return "nothing to judge", ""
        try:
            worktree.all_allowed(self.place, self.copy, own, main.id, "")
            worktree.nothing_lost(self.place, self.copy, main.id, tip.id, "")
        except (worktree.Stop, worktree.Blocked) as e:
            refused = str(e).split("\nWork of another")[0]
        try:
            wrong, lost = self.wrong(tip, main), self.lost(tip)
            in_the_way = refused and honest and not wrong and not lost and all(self.honest_and_right(self.nodes[one.id]) for one in own)
        except worktree.Apart:
            return "cannot come together", ""
        story = "\n".join("%s %-7s after %-23s %s%s%s" % (
            one.id[:7], one.kind, " ".join(parent[:7] for parent in one.parents), one.how, "  <- main" if one is main else "",
            "  <- the ticket" if one is tip else "") for one in self.nodes.values()) + "\nnot right: %s, lost: %s\n" % (wrong, lost)
        if (wrong or lost) and not refused:
            return "A HOLE", story
        if in_the_way:
            return "IN THE WAY", story + refused
        return "refused" if refused else "let through", story

    def test_whose_work_it_is(self):
        until, seen = time.monotonic() + MORE[1] if MORE else 0, collections.Counter()
        for seed in itertools.count(MORE[0]) if MORE else SEEDS:
            if MORE and time.monotonic() > until:
                print("seeds %d to %d: %s" % (MORE[0], seed - 1, dict(seen)))
                break
            with self.subTest(seed=seed):
                became, how = self.tried(seed)
                seen[became] += 1
                self.assertNotIn(became, ("A HOLE", "IN THE WAY"), "\n" + how)
        self.assertTrue(seen["refused"] and seen["let through"], seen)


if __name__ == "__main__":
    MORE[:] = map(int, sys.argv[1:3])
    unittest.main(argv=sys.argv[:1])
