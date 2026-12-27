"""A fetch in random states of the files (tools/carry.py, C12).

A table of cases holds only what somebody thought of. Here two computers change, rename, replace and delete files by chance. At home some of it is
committed, some is ready for a commit and some is not, and then home fetches. When that ends well every word of both sides is in a file, and
when it stops everything is as it was. The test goes through SEEDS. After a change to how files are written, let it look for new ones:

  python tests/test_a_carry_states.py <first seed> <seconds>
"""
import collections
import itertools
import os
import random
import re
import sys
import time
import unittest

from test_a_carry import Carrying
from test_a_worktree import remove_tree, write

SEEDS = (1, 7, 8, 27, 32, 37, 39, 53, 58, 62, 66, 67, 73, 91, 100, 106, 119, 121, 128, 1021, 1022)  # an older version of carry.py failed at each
MORE = []  # [first seed, seconds] when it is started as a program
NAMES = ("f0.md", "f1.md", "f 2.md", "sub/f3.md", "sub/f4 ä.md", "sub/deep/f5.md", "f6.md")
KINDS = ["change"] * 6 + ["log", "folder", "delete", "rename", "file to folder"] * 2 + ["new", "mode", "folder to file"]
FOLDERS = (("sub", "sub2"), ("sub/deep", "deep"), ("sub2", "sub"), ("new", "sub3"))
LOG = "log/events.jsonl"


def words(texts, side):
    return collections.Counter(word for text in texts for word in re.findall(r"%s\d+x" % side, text.decode("utf-8")))


class StatesTests(Carrying):
    def setUp(self):
        super().setUp()
        write(self.root, {"docs/" + name: "".join("%s %d\n" % (name[-4] * 5, n) for n in range(14)) for name in NAMES})
        write(self.root, {LOG: '{"n": "one"}\n{"n": "two"}\n'})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "The files")
        self.git("push", "-q", "origin", "HEAD:main")
        self.base, self.other = self.git("rev-parse", "HEAD"), self.tmp / "other"
        self.git("clone", "-q", self.hub.as_uri(), self.other)

    def one(self, r, top, kind, word, met):
        """Do one thing to the files in `top`, half of the time to one of `met`. Returns the paths that it is about, or None when that is not
        possible there."""
        docs = top / "docs"
        files = sorted(path for path in docs.rglob("*.md") if path.is_file())
        if r.random() < .5:
            files = [path for path in files if path.relative_to(top).as_posix() in met] or files
        old = new = r.choice(files) if files else None
        if kind == "log":
            old = new = top / LOG
            new.write_bytes(new.read_bytes() + b'{"n": "%s"}\n' % word)
        elif kind == "new":
            old = new = docs / (r.choice(["n%d.md", "sub/n%d.md", "new/n %d.md"]) % r.randrange(3))
            if new.exists() or new.parent.is_file() or new.parent.parent.is_file():
                return None
            new.parent.mkdir(parents=True, exist_ok=True)
            new.write_bytes(word + b"\n")
        elif kind in ("folder", "rename"):
            old, new = (docs / name for name in r.choice(FOLDERS)) if kind == "folder" else (old, docs / r.choice(["r0.md", "r 1.md", "sub/r2.md", "ü/r3.md"]))
            if not old or not old.exists() or new.exists() or new.parent.is_file():
                return None
            new.parent.mkdir(parents=True, exist_ok=True)
            old.rename(new)
        elif kind == "folder to file":
            old = new = docs / r.choice(["sub", "sub/deep", "new"])
            if not new.is_dir():
                return None
            remove_tree(new)
            new.write_bytes(word + b"\n")
        elif not old or kind == "mode" and os.name == "nt":
            return None
        elif kind == "change":
            lines = new.read_bytes().splitlines(True)
            at = r.randrange(len(lines) + 1)
            lines[at:at + r.choice([0, 0, 1])] = [word + b"\n"]
            new.write_bytes(b"".join(lines))
        elif kind == "mode":
            new.chmod(new.stat().st_mode ^ 0o111)
        else:
            old.unlink()
            if kind == "file to folder":
                new.mkdir()
                (new / "in.md").write_bytes(word + b"\n")
        return [path.relative_to(top).as_posix() for path in dict.fromkeys((old, new))]

    def some(self, r, top, side, most, ready=1.0, met=()):
        """Do up to `most` things there, each with a word that is nowhere else. ready: how often it is made ready for a commit. met: what the
        other computer has touched."""
        done = []
        for _ in range(r.randint(1, most)):
            kind = r.choice(KINDS)
            paths, now = self.one(r, top, kind, b"%s%dx" % (side, r.randrange(10 ** 9)), met), r.random() < ready
            if paths:
                done.append((kind, *paths))
                if now:
                    self.git("add", "-A", "--", "docs", *[LOG] if kind == "log" else [], at=top)
        return done

    def state(self):
        """What must not have changed after a stop."""
        files = {path.relative_to(self.root).as_posix(): path.read_bytes() for path in sorted(self.root.rglob("*"))
                 if path.is_file() and path.relative_to(self.root).parts[0] in ("docs", "log")}
        return files, self.git("status", "--porcelain"), self.git("write-tree"), self.git("rev-parse", "HEAD")

    def tried(self, seed):
        """(what is wrong after a fetch in this state, how it came to it)"""
        r = random.Random(seed)
        for top in (self.root, self.other):
            self.git("reset", "-q", "--hard", self.base, at=top)
            self.git("clean", "-q", "-f", "-d", at=top)
            self.git("stash", "clear", at=top)
        story, wrong = {"on GitHub": self.some(r, self.other, b"T", 4)}, []
        self.git("commit", "-q", "--allow-empty", "-m", "There", at=self.other)
        self.git("push", "-q", "--force", "origin", "HEAD:main", at=self.other)
        met = {path for _, *paths in story["on GitHub"] for path in paths}
        if r.random() < .35:
            story["here, committed"] = self.some(r, self.root, b"C", 2, met=met)
            self.git("commit", "-q", "--allow-empty", "-m", "Here")
        story["here"] = self.some(r, self.root, b"H", 4, ready=.35, met=met)
        before, unknown = self.state(), self.git("-c", "core.quotePath=false", "ls-files", "-o", "--exclude-standard").splitlines()
        code, said = self.carry("fetch")
        after = self.state()
        if code:
            wrong += ["it stopped, and %s is not as before" % name for name, one, two in zip(("a file", "the status", "the index", "HEAD"), before, after) if one != two]
        else:
            theirs = [path.read_bytes() for path in self.other.rglob("*") if path.is_file() and ".git" not in path.relative_to(self.other).parts]
            for side, had in (("H", before[0].values()), ("C", before[0].values()), ("T", theirs)):
                wrong += ["%s is in no file any more" % word for word in words(had, side) - words(after[0].values(), side)]
            wrong += ["%s has changed, and git does not know it" % name for name in unknown if after[0].get(name) != before[0][name]]
        wrong += ["something is in git's stash"] * bool(self.git("stash", "list"))
        return wrong, "\n".join("%s: %s" % one for one in story.items()) + "\n" + said

    def test_no_word_is_lost(self):
        until = time.monotonic() + MORE[1] if MORE else 0
        for tried, seed in enumerate(itertools.count(MORE[0]) if MORE else SEEDS):
            if MORE and time.monotonic() > until:
                print("%d states, from seed %d to %d" % (tried, MORE[0], seed - 1))
                break
            with self.subTest(seed=seed):
                wrong, how = self.tried(seed)
                self.assertEqual(wrong, [], how)


if __name__ == "__main__":
    MORE[:] = map(int, sys.argv[1:3])
    unittest.main(argv=sys.argv[:1])
