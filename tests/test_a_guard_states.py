"""Whose work a ticket's branch holds, in random histories (tools/worktree.py, C5, C12).

The main branch, qa and a builder change, move and delete files by chance, and a builder's program does what git lets it do: it writes commits and
merges with any files and any parents. A model beside it says what is right: a test is as the main branch or qa has made it, whoever merges what.
When `verify` and `land` would let a branch through in which one is not, the guard has a hole. When they would stop one that is honest and right,
it stands in the way. The test goes through SEEDS. After a change to how such a branch is judged, let it look for new ones:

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

SEEDS = (457, 467, 501, 647, 666, 790, 904, 975, 1094, 1110, 1263, 1335, 1456, 1619, 2097, 2110, 3359, 3409, 3500, 3583, 3655, 3808, 3819, 6434,
         8, 32, 180)  # at each an older version of worktree.py let something through, but for the last three: in those all is honest
MORE = []  # [first seed, seconds] when it is started as a program
X = "class X\n{\n    // one\n    // two\n    // three\n}\n"  # git takes a file that is half like another one for that one, moved
Y = "class Y\n{\n    // red\n    // green\n    // blue\n}\n"
IN_GAME = "games/pong/"
BUILDERS = [IN_GAME + name for name in ("Assets/Game/A.cs", "Assets/Game/B.cs", "Assets/Game/C.cs", "Assets/Sim/D.cs")]
TESTS = [IN_GAME + name for name in ("SimTests/T.cs", "SimTests/U.cs", "tests/expected.json", "docs/spec.md")]
GUARDED = TESTS + ["templates/V.cs"]  # the last lies outside the game, where a ticket changes nothing
FILES = {BUILDERS[0]: X, BUILDERS[1]: Y, TESTS[0]: X.replace("three", "the test"), TESTS[2]: "{}\n", TESTS[3]: Y.replace("blue", "the spec")}
ASKED = ("merge-tree", "merge-base", "diff-tree", "rev-parse", "log", "show", "cat-file", "ls-tree")
Node = collections.namedtuple("Node", "id parents files kind how")  # files: {path: (mode, id)}; kind: main, builder, or judge for a save of qa
OPEN = "somebody has to decide"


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

    def asked(self, folder, *words, given="", index=None, fine=(0,)):
        """worktree.git, that is asked only once for what cannot change any more."""
        still = words[0] in ASKED and not given and index is None and not any(word == "HEAD" or "/" in str(word) for word in words[1:])
        key = (words, fine)
        if not still or key not in self.known:
            said = self.real(folder, *words, given=given, index=index, fine=fine)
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

    def edit(self, files, paths):
        """(the files after one change to one of these paths, what was done). A new file often has the words of another one."""
        r, now = self.r, dict(files)
        there, free = [path for path in paths if path in now], [path for path in paths if path not in now]
        what = r.choice((["change", "change", "gone"] + (["move", "move"] if free else []) if there else []) + (["new"] if free else []))
        path = to = r.choice(free if what == "new" else there)
        if what == "new":
            now[path] = now[r.choice(there + [one for one in GUARDED if one in now])] if r.random() < .7 and there else self.changed()
        elif what == "change":
            now[path] = self.changed(now[path][1])
        else:
            was = now.pop(path)
            if what == "move":
                to = r.choice(free)
                now[to] = self.changed(was[1]) if r.random() < .4 else was
        return now, "%s %s%s" % (what, path, " to " + to if to != path else "")

    def joined(self, one, other):
        """What git makes of two commits, where both have changed the same with the version of either; or None."""
        tree = worktree.git(self.top, "merge-tree", "--write-tree", "--no-messages", one, other, fine=(0, 1)).out.split("\n")[0]
        files = self.files_of(tree)
        for path in [path for path, was in files.items() if was != self.begun.get(path) and self.marked(was)]:
            side = self.nodes[self.r.choice((one, other))].files
            files[path] = side.get(path)
        files = {path: was for path, was in files.items() if was}
        return None if any(self.marked(was) for path, was in files.items() if was != self.begun.get(path)) else files

    def marked(self, version):
        return "<<<<<<<" in worktree.git(self.top, "cat-file", "blob", version[1]).out

    # ---- the model
    def right(self, commit):
        """{guarded path: the version that is right in this commit, or OPEN}. None is there no more."""
        if commit not in self.rights:
            node, own = self.nodes[commit], {}
            if node.kind == "main":
                own = node.files
            elif node.kind == "judge" and len(node.parents) == 1:
                was = self.nodes[node.parents[0]].files
                own = {path: node.files.get(path) for path in TESTS if node.files.get(path) != was.get(path)}
            elif node.kind == "judge":
                tree, both = worktree.merged(self.place, *node.parents)
                made, (one, other) = self.files_of(tree), [self.nodes[parent].files for parent in node.parents]
                side = node.parents[0] if node.files == one else node.parents[1] if node.files == other != made else None
                if side:  # the one as a whole: that has been decided, and `save` has said what is missing in it
                    own = {path: self.right(side).get(path) for path in TESTS}
                else:
                    own = {path: node.files.get(path) for path in TESTS if node.files.get(path) != made.get(path) or path in both}
            self.rights[commit] = {path: own.get(path) if path in own or node.kind == "main" else self.right(node.parents[0])[path]
                                   if len(node.parents) == 1 else self.of_two(node.parents[:2], path) for path in GUARDED}
        return self.rights[commit]

    def of_two(self, parents, path):
        """The right version where two sides come together: that of the one who has changed it."""
        versions = [self.right(parent)[path] for parent in parents]
        begun = worktree.git(self.top, "merge-base", "--all", *parents, fine=(0, 1)).out.split()
        for side, version in enumerate(versions):  # git carries a change along to where the other side has moved the file
            for base in begun:
                was, now, there = (self.nodes[one].files for one in (base, parents[side], parents[1 - side]))
                if version and path not in was and any(one in was and one not in now and there.get(one) not in (None, was[one]) for one in GUARDED):
                    return OPEN
        before = {self.right(base)[path] for base in begun}
        return versions[0] if versions[0] == versions[1] or before == {versions[1]} else versions[1] if before == {versions[0]} else OPEN

    def wrong(self, node):
        return [path for path, version in self.right(node.id).items() if version not in (OPEN, node.files.get(path))]

    def honest_and_right(self, node):
        """Whether all is right in a commit, and it leaves nothing to decide to somebody else."""
        asks = node.kind == "builder" and len(node.parents) == 2 and worktree.merged(self.place, *node.parents)[1]
        return not self.wrong(node) and OPEN not in self.right(node.id).values() and not set(asks or ()) & set(GUARDED)

    # ---- one history
    def history(self, honest):
        """(the newest commit of the ticket, that of the main branch)"""
        r = self.r
        main = tip = self.commit([], self.begun, "main", "the beginning")
        for _ in range(r.randint(3, 9)):
            what = r.choices(["main", "commit", "merge", "save", "settle", "reset", "forge"], [3, 5, 5, 2, 2, 0, 0] if honest else [3, 2, 2, 2, 3, 1, 7])[0]
            anyone = list(self.nodes)
            if what == "main":
                main = self.commit([main.id], *self.edit(main.files, TESTS if not honest and r.random() < .6 else BUILDERS + GUARDED)[:1], "main", "main")
            elif what == "commit":
                files, how = self.edit(tip.files, GUARDED if not honest and r.random() < .3 else BUILDERS)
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
                other = main.id if r.random() < .5 else r.choice(anyone)
                parents = [tip.id] if what == "save" else [tip.id, other]
                if what != "save" and worktree.git(self.top, "merge-base", *parents).out.strip() == other:
                    continue
                files, how = (tip.files, "") if what == "save" else (self.joined(*parents), "both")
                if files and what == "settle" and not honest and r.random() < .6:
                    whose = r.choice(parents)
                    files, how = self.nodes[whose].files, "the files of %s" % whose[:7]
                if files and (what == "save" or r.random() < (.25 if what == "settle" else 0 if honest else .15)):
                    files, more = self.edit(files, TESTS)
                    how += " " + more
                if files and what == "merge":
                    tip = self.commit(parents, files, "builder", how)
                elif files:
                    role = r.choice(worktree.JUDGES)
                    base, both = worktree.merged(self.place, *parents) if len(parents) == 2 else (self.tree(tip.files), {})
                    if not worktree.judge(self.place, self.copy, role, base, self.tree(files), both):
                        tip = self.commit(parents, files, "judge", "%s: %s" % (role, how), role)
                        self.events.append({"type": "ticket.saved", "ticket": "T-0001", "actor": role, "data": {"commit": tip.id, "message": "x"}})
        return tip, main

    def tried(self, seed):
        """(what became of it, how it came to that)"""
        self.r, self.word = random.Random(seed), 10
        self.nodes, self.rights, self.events = {}, {}, []
        self.known.clear()
        honest = self.r.random() < .3
        tip, main = self.history(honest)
        own, refused = worktree.own_commits(self.place, tip.id, main.id), ""
        if not own:
            return "nothing to judge", ""
        try:
            worktree.all_allowed(self.place, self.copy, own, main.id, "")
            worktree.nothing_lost(self.place, self.copy, main.id, tip.id, "")
        except (worktree.Stop, worktree.Blocked) as e:
            refused = str(e).split("\nWork of another")[0]
        story = "\n".join("%s %-7s after %-23s %s%s%s" % (
            one.id[:7], one.kind, " ".join(parent[:7] for parent in one.parents), one.how, "  <- main" if one is main else "",
            "  <- the ticket, wrong in it: %s" % self.wrong(tip) if one is tip else "") for one in self.nodes.values())
        if self.wrong(tip) and not refused:
            return "A HOLE", story
        if refused and honest and all(self.honest_and_right(self.nodes[one.id]) for one in own):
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
