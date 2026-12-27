#!/usr/bin/env python3
"""Run every test, several at the same time.

  python tests/side_by_side.py [--jobs 4] [--only TEXT] [--part 1/2]

`python -m unittest discover -s tests` runs the same tests one after the other. Here each class of
tests is a program of its own, and so is every single test of the classes that start Godot, dotnet or
git again and again (ONE_BY_ONE), because those take most of the time. What fails is shown when it has
failed, and every minute it says what is at work. At the end it says how many ran, which failed, and
which were left out for what reason. Exit 0 only when every test could be loaded and none failed. On
GitHub what failed also stands on the page of the run.
Python stdlib only.
"""
import argparse
import ast
import collections
import concurrent.futures
import os
import re
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "tools"))
import factory_common  # noqa: E402
import godot_run  # noqa: E402

ONE_BY_ONE = ("CheckRunTests", "GodotRunTests", "RealDotnetTests",
              "LandTests", "BothTests", "UnsavedTests", "PastTheGuardTests", "MoreWaysTests", "HonestTests")
LIMIT = 1200  # seconds for one program; on GitHub's Windows machine MainFolderTests may need a third of it
LIST = """import unittest
def walk(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite): yield from walk(test)
        else: yield test.id()
print("\\n".join(walk(unittest.defaultTestLoader.discover("."))))"""
NOT_LOADED = "unittest.loader._FailedTest"


def run(cmd, limit):
    """(exit code, what it said). The exit code is None when the time limit ended it, with everything that it had started."""
    ran = godot_run.run(cmd, TESTS, limit)
    return ran.code, "\n".join([ran.out.rstrip(), ran.err.rstrip()] + ["ended by the time limit"] * (ran.code is None))


def annotate(kind, title, text):
    """A box on the page of a run on GitHub. It shows ten of a kind for each step."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("::%s title=%s::%s" % (kind, title, text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")), flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run every test, several at the same time.")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2, help="how many programs at once")
    ap.add_argument("--only", default="", help="only tests whose name contains this")
    ap.add_argument("--part", default="1/1", help="1/2: every second program of tests, and 2/2 the others, for two computers that share the work")
    args = ap.parse_args(argv)
    for name in [name for name in os.environ if name.startswith("STUDIO_")]:
        del os.environ[name]
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    godot = factory_common.godot_bin()
    if godot:  # a studio that a test makes elsewhere has no .studio/godot.txt that would name it
        os.environ["GODOT_BIN"] = godot
    began = time.monotonic()
    code, said = run([sys.executable, "-c", LIST], 300)
    ids = [line.strip() for line in said.split("\n") if re.fullmatch(r"\w+(\.\w+)+", line.strip())]
    if code != 0 or not ids:
        print("The tests cannot be listed:\n" + said)
        return 1
    failed = [i for i in ids if i.startswith(NOT_LOADED)]
    for test in failed:
        why = run([sys.executable, "-m", "unittest", test.rsplit(".", 1)[1]], 300)[1][-3000:]
        print("=== CANNOT BE LOADED: %s\n%s" % (test, why))
        annotate("error", test, why)
    groups = collections.OrderedDict()
    for test in ids:
        if args.only in test and test not in failed:
            of = test.rsplit(".", 1)[0]
            groups.setdefault(test if of.rsplit(".", 1)[-1] in ONE_BY_ONE else of, []).append(test)
    this, of = map(int, args.part.split("/"))
    order = sorted(groups, key=lambda name: name.split(".")[1] not in ONE_BY_ONE)[this - 1::of]  # the long ones first
    ran, left_out, slowest, at_work, told = 0, collections.Counter(), [], [], began

    def one(name):
        at_work.append(name)
        started = time.monotonic()
        result = run([sys.executable, "-m", "unittest", "-v", *groups[name]], LIMIT)
        at_work.remove(name)
        return (name, *result, time.monotonic() - started)

    with concurrent.futures.ThreadPoolExecutor(max(1, args.jobs)) as pool:
        waiting = {pool.submit(one, name) for name in order}
        while waiting:
            ended, waiting = concurrent.futures.wait(waiting, 60, concurrent.futures.FIRST_COMPLETED)
            for name, code, said, seconds in (each.result() for each in ended):
                count = re.search(r"^Ran (\d+) tests? in", said, re.M)
                ran += int(count.group(1)) if count else 0
                left_out.update(ast.literal_eval(m.group(1)) for m in re.finditer(r" \.\.\. skipped ('.*'|\".*\")$", said, re.M))
                slowest.append((seconds, name))
                if code != 0:
                    failed.append(name)
                    tail = "\n".join(said.rstrip().split("\n")[-60:])
                    print("=== FAILED: %s (%s, %.0f s)\n%s" % (name, "time limit" if code is None else "exit %d" % code, seconds, tail), flush=True)
                    if len(failed) < 10:
                        annotate("error", name, tail[-3000:])
            if waiting and time.monotonic() - told >= 60:
                told = time.monotonic()
                print("after %.0f s: %d tests ran, %d programs of tests still to end; at work: %s" % (
                    told - began, ran, len(waiting), ", ".join(at_work)), flush=True)
    text = "%d tests ran in %.0f seconds, %d left out, %d programs of tests failed" % (ran, time.monotonic() - began, sum(left_out.values()), len(failed))
    lines = [text] + ["left out %d: %s" % (n, why) for why, n in left_out.most_common()]
    lines += ["failed: " + name for name in failed]
    lines.append("slowest: " + ", ".join("%s %.0f s" % (name, s) for s, name in sorted(slowest, reverse=True)[:5]))
    print("\n".join(lines))
    annotate("error" if failed else "notice", "All tests", "\n".join(lines))
    return 1 if failed or not ran else 0


if __name__ == "__main__":
    sys.exit(main())
